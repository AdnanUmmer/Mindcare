"""Account self-service: forgot/reset password, change password, email verification,
and editing your own name (decision of 2026-11-29).

Rules:
- Forgot-password always answers the same way, so it can't reveal who has an account.
- Reset links are single-use (Django's token is tied to the password hash) and expire
  after PASSWORD_RESET_TIMEOUT. A reset never signs you in and never skips MFA.
- Emails carry a link only: no name, nothing about health (CLAUDE.md rule 1). Addresses,
  tokens and links are never logged or audited.
"""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from core.permissions import IsClient, IsVerified

from .models import Sex, User
from .serializers import MeSerializer, validate_adult_dob

logger = logging.getLogger(__name__)

EMAIL_VERIFY_SALT = "mindcare.email-verify"
EMAIL_VERIFY_MAX_AGE = 3 * 24 * 3600
CRISIS_LINE = (
    "If you're in crisis, call 112, or Tele-MANAS on 14416 (free, 24/7). "
    "MindCare is not an emergency service."
)


def _link(path: str) -> str:
    return f"{settings.SITE_URL.rstrip('/')}{path}"


def _send(user: User, subject: str, body: str) -> None:
    """Send an account email after the transaction commits. Never raises, never logs
    the address or the link."""
    from apps.notifications.channels import email_enabled

    if not email_enabled():
        logger.warning("Account email %r not sent: email is not configured", subject)
        return
    to = user.email

    def _go() -> None:
        try:
            EmailMessage(
                subject=subject,
                body=f"{body}\n\n{CRISIS_LINE}\n",
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[to],
            ).send(fail_silently=False)
        except Exception as exc:  # noqa: BLE001 - email trouble must not break the request
            logger.warning("Account email %r failed: %s", subject, type(exc).__name__)

    transaction.on_commit(_go)


def _usable(user: User | None) -> bool:
    return bool(user and user.is_active and not user.deleted_at)


# --- Email verification -------------------------------------------------------------


def verification_token(user: User) -> str:
    # Tied to the current email: changing the email makes old links useless.
    return signing.dumps({"u": str(user.pk), "e": user.email_bidx}, salt=EMAIL_VERIFY_SALT)


def send_verification_email(user: User) -> None:
    link = _link(f"/verify-email?token={verification_token(user)}")
    _send(
        user,
        "Confirm your email for MindCare",
        "Please confirm this is your email address, so we can send you booking "
        f"confirmations and reminders:\n\n{link}\n\nThe link works for 3 days. If you "
        "didn't create a MindCare account, you can ignore this email.",
    )


class SendEmailVerificationView(APIView):
    permission_classes = [IsVerified]
    throttle_scope = "email_verify"

    def post(self, request: Request) -> Response:
        user = request.user
        if user.email_verified_at:
            return Response({"detail": "Your email is already confirmed."})
        send_verification_email(user)
        audit("account.email_verify_send", request=request, target=user)
        return Response({"detail": "We've sent a link to your email."})


class _TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=500)


@method_decorator(csrf_protect, name="dispatch")
class VerifyEmailView(APIView):
    """Opened from the emailed link, possibly on a device that isn't signed in."""

    permission_classes = [AllowAny]
    throttle_scope = "email_verify"

    def post(self, request: Request) -> Response:
        s = _TokenSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        bad = Response(
            {"detail": "This link has expired or isn't valid. Send a new one from Account."},
            status=status.HTTP_400_BAD_REQUEST,
        )
        try:
            data = signing.loads(
                s.validated_data["token"], salt=EMAIL_VERIFY_SALT, max_age=EMAIL_VERIFY_MAX_AGE
            )
        except signing.BadSignature:
            return bad
        user = User.objects.filter(pk=data.get("u")).first()
        if not _usable(user) or user.email_bidx != data.get("e"):  # type: ignore[union-attr]
            return bad
        if not user.email_verified_at:  # type: ignore[union-attr]
            user.email_verified_at = timezone.now()  # type: ignore[union-attr]
            user.save(update_fields=["email_verified_at", "updated_at"])  # type: ignore[union-attr]
            audit("account.email_verified", request=request, actor=user, target=user)
        return Response({"detail": "Thank you. Your email is confirmed."})


# --- Forgot / reset password ------------------------------------------------------------


class _ForgotSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)


@method_decorator(csrf_protect, name="dispatch")
class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request: Request) -> Response:
        s = _ForgotSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.get_by_identifier(s.validated_data["identifier"])
        if _usable(user):
            uid = urlsafe_base64_encode(force_bytes(user.pk))  # type: ignore[union-attr]
            token = default_token_generator.make_token(user)  # type: ignore[arg-type]
            link = _link(f"/reset-password?uid={uid}&token={token}")
            minutes = settings.PASSWORD_RESET_TIMEOUT // 60
            _send(
                user,  # type: ignore[arg-type]
                "Reset your MindCare password",
                "Someone (hopefully you) asked to reset the password for your MindCare "
                f"account. Choose a new password here:\n\n{link}\n\nThe link works once, "
                f"for {minutes} minutes. If you didn't ask, ignore this email: your "
                "password stays the same.",
            )
            audit("account.password_reset_request", request=request, target=user)
        # Same answer either way, so this can't be used to find out who has an account.
        return Response(
            {
                "detail": "If that matches an account, we've emailed a link to reset the "
                "password. Check your inbox and spam folder."
            }
        )


class _ResetSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=128, trim_whitespace=False)


@method_decorator(csrf_protect, name="dispatch")
class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request: Request) -> Response:
        s = _ResetSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        bad = Response(
            {"detail": "This reset link has expired or was already used. Ask for a new one."},
            status=status.HTTP_400_BAD_REQUEST,
        )
        try:
            pk = force_str(urlsafe_base64_decode(s.validated_data["uid"]))
            user = User.objects.filter(pk=pk).first()
        except (ValueError, TypeError, OverflowError, DjangoValidationError):
            user = None
        if not _usable(user) or not default_token_generator.check_token(
            user, s.validated_data["token"]
        ):
            return bad
        password = s.validated_data["new_password"]
        try:
            validate_password(password, user=user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=400)
        user.set_password(password)  # type: ignore[union-attr]
        user.save(update_fields=["password", "updated_at"])  # type: ignore[union-attr]
        audit("account.password_reset", request=request, actor=user, target=user)
        _send(
            user,  # type: ignore[arg-type]
            "Your MindCare password was changed",
            "Your MindCare password was just reset. If this wasn't you, reset it again "
            f"straight away and contact us:\n\n{_link('/forgot-password')}",
        )
        # Not signed in: the person logs in with the new password (and MFA, if they use it).
        return Response({"detail": "Your password is changed. You can log in now."})


# --- Signed-in account changes ----------------------------------------------------------


class _ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=128, trim_whitespace=False)
    new_password = serializers.CharField(max_length=128, trim_whitespace=False)


class ChangePasswordView(APIView):
    permission_classes = [IsVerified]
    throttle_scope = "password_reset"

    def post(self, request: Request) -> Response:
        s = _ChangePasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(s.validated_data["current_password"]):
            return Response({"current_password": ["That isn't your current password."]}, status=400)
        try:
            validate_password(s.validated_data["new_password"], user=user)
        except DjangoValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=400)
        user.set_password(s.validated_data["new_password"])
        user.save(update_fields=["password", "updated_at"])
        # Stay signed in here; every other device is signed out by the new password.
        update_session_auth_hash(request._request, user)
        audit("account.password_change", request=request, target=user)
        _send(
            user,
            "Your MindCare password was changed",
            "Your MindCare password was just changed. If this wasn't you, reset it straight "
            f"away and contact us:\n\n{_link('/forgot-password')}",
        )
        return Response({"detail": "Your password is changed."})


class _AccountSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    display_name = serializers.CharField(max_length=60, required=False, allow_blank=True)
    # Age and sex go on prescriptions; only the client themself sees or changes them.
    date_of_birth = serializers.DateField(required=False)
    sex = serializers.ChoiceField(choices=Sex.choices, required=False)

    def validate_date_of_birth(self, value: Any) -> Any:
        return validate_adult_dob(value)

    def validate_full_name(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Please enter your name.")
        return value.strip()


class AccountView(APIView):
    """Clients edit their name and the name doctors see. Doctors' names are verified
    credentials and change through support; contact details change through support too,
    because they need re-verifying."""

    permission_classes = [IsClient]

    def patch(self, request: Request) -> Response:
        s = _AccountSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        user = request.user
        data = dict(s.validated_data)
        if "display_name" in data:
            data["display_name"] = data["display_name"].strip()
            if not data["display_name"]:
                # Same rule as sign-up (decision of 2026-11-28): blank means the full name.
                data["display_name"] = data.get("full_name") or user.full_name
        changed: list[str] = []
        for field, value in data.items():
            if getattr(user, field) != value:
                setattr(user, field, value)
                changed.append(field)
        if changed:
            user.save(update_fields=[*changed, "updated_at"])
            audit(
                "account.update", request=request, target=user, metadata={"fields_changed": changed}
            )
        return Response(MeSerializer(user).data)
