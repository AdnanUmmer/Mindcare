from __future__ import annotations

import base64
from typing import Any
from urllib.parse import quote, urlencode

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django_otp import login as otp_login
from django_otp import match_token
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.doctors.models import DoctorProfile
from core.permissions import IsAuthenticatedPendingMFA

from .account_views import send_verification_email
from .models import ConsentRecord, Role, User
from .serializers import (
    PRIVACY_VERSION,
    TERMS_VERSION,
    ClientRegisterSerializer,
    DoctorRegisterSerializer,
    LoginSerializer,
    MeSerializer,
    TokenSerializer,
)

BACKEND = "apps.accounts.backends.IdentifierBackend"
BACKUP_CODE_COUNT = 10


def _mfa_state(user: User) -> dict[str, bool]:
    return {
        "mfa_required": user.requires_mfa,
        "mfa_enrolled": user.has_confirmed_mfa,
        "mfa_verified": bool(getattr(user, "is_verified", lambda: False)()),
    }


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Sets the CSRF cookie. The frontend calls this before any POST."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response(status=status.HTTP_204_NO_CONTENT)


@method_decorator(csrf_protect, name="dispatch")
class _RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "register"
    serializer_class: Any = None
    role: str = ""

    def post(self, request: Request) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            user = User.objects.create_user(
                email=data["email"],
                phone=data["phone"],
                password=data["password"],
                role=self.role,
                full_name=data["full_name"],
                display_name=data.get("display_name", ""),
                date_of_birth=data.get("date_of_birth"),
                sex=data.get("sex", ""),
            )
            ConsentRecord.objects.bulk_create(
                [
                    ConsentRecord(user=user, consent_type="terms", policy_version=TERMS_VERSION),
                    ConsentRecord(
                        user=user, consent_type="privacy", policy_version=PRIVACY_VERSION
                    ),
                ]
            )
            self.after_create(user, data)
            audit(
                "account.register",
                request=request,
                actor=user,
                target=user,
                metadata={"role": self.role},
            )
            send_verification_email(user)  # goes out once this transaction commits
        login(request._request, user, backend=BACKEND)
        return Response(MeSerializer(user).data, status=status.HTTP_201_CREATED)

    def after_create(self, user: User, data: dict[str, Any]) -> None:
        pass


class ClientRegisterView(_RegisterView):
    serializer_class = ClientRegisterSerializer
    role = Role.CLIENT


class DoctorRegisterView(_RegisterView):
    serializer_class = DoctorRegisterSerializer
    role = Role.DOCTOR

    def after_create(self, user: User, data: dict[str, Any]) -> None:
        DoctorProfile.objects.create(user=user, practitioner_type=data["practitioner_type"])


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request._request,
            username=serializer.validated_data["identifier"],
            password=serializer.validated_data["password"],
        )
        if getattr(request._request, "axes_locked_out", False):
            return Response(
                {"detail": "Too many attempts. Please wait 30 minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if user is None:
            return Response(
                {"detail": "Those details don't match an account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request._request, user, backend=BACKEND)
        audit("auth.login", request=request, actor=user, target=user)
        # A fresh password login is never MFA-verified yet.
        return Response({**_mfa_state(user), "mfa_verified": False})


class LogoutView(APIView):
    permission_classes = [IsAuthenticatedPendingMFA]

    def post(self, request: Request) -> Response:
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticatedPendingMFA]

    def get(self, request: Request) -> Response:
        return Response(MeSerializer(request.user).data)


class TotpSetupView(APIView):
    """Start TOTP enrolment. Returns an otpauth:// URL for the authenticator app.

    A password-only session can enrol only when there is no confirmed device yet.
    Otherwise someone with a stolen password could swap in their own authenticator.
    """

    permission_classes = [IsAuthenticatedPendingMFA]

    def post(self, request: Request) -> Response:
        user = request.user
        if user.has_confirmed_mfa and not user.is_verified():
            return Response(
                {"detail": "Verify with your current authenticator first."},
                status=status.HTTP_403_FORBIDDEN,
            )
        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        device = TOTPDevice.objects.create(user=user, name="authenticator", confirmed=False)
        secret = base64.b32encode(device.bin_key).decode().rstrip("=")
        label = quote(f"MindCare ({user.role})")
        params = urlencode(
            {"secret": secret, "issuer": "MindCare", "digits": device.digits, "period": device.step}
        )
        return Response(
            {"otpauth_url": f"otpauth://totp/{label}?{params}", "secret": secret},
            status=status.HTTP_201_CREATED,
        )


class TotpConfirmView(APIView):
    permission_classes = [IsAuthenticatedPendingMFA]
    throttle_scope = "mfa"

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        device = TOTPDevice.objects.filter(user=user, confirmed=False).first()
        if device is None or not device.verify_token(serializer.validated_data["token"]):
            return Response({"detail": "That code didn't work."}, status=400)
        with transaction.atomic():
            # Only one authenticator at a time: the new one replaces the old.
            TOTPDevice.objects.filter(user=user, confirmed=True).delete()
            device.confirmed = True
            device.save()
            StaticDevice.objects.filter(user=user).delete()
            backup = StaticDevice.objects.create(user=user, name="backup", confirmed=True)
            codes = [StaticToken.random_token() for _ in range(BACKUP_CODE_COUNT)]
            backup.token_set.bulk_create([StaticToken(device=backup, token=c) for c in codes])
            audit("mfa.enrol", request=request, target=user, metadata={"mfa_method": "totp"})
        otp_login(request._request, device)
        return Response({"backup_codes": codes, **_mfa_state(user)})


class MfaVerifyView(APIView):
    permission_classes = [IsAuthenticatedPendingMFA]
    throttle_scope = "mfa"

    def post(self, request: Request) -> Response:
        serializer = TokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = match_token(request.user, serializer.validated_data["token"])
        if device is None:
            return Response({"detail": "That code didn't work."}, status=400)
        otp_login(request._request, device)
        method = "backup_code" if isinstance(device, StaticDevice) else "totp"
        audit("mfa.verify", request=request, target=request.user, metadata={"mfa_method": method})
        return Response(_mfa_state(request.user))
