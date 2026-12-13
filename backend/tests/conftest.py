from __future__ import annotations

import datetime
import itertools
from collections.abc import Callable
from typing import Any

import pytest
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.doctors.models import DoctorProfile, PractitionerType

PASSWORD = "correct horse battery staple"
_counter = itertools.count(1)

# Smallest valid files for upload tests.
PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32


@pytest.fixture(autouse=True)
def _private_media(tmp_path: Any, settings: Any) -> None:
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"


@pytest.fixture
def api() -> APIClient:
    return APIClient()


def totp_token(device: TOTPDevice) -> str:
    totp = TOTP(device.bin_key, device.step, device.t0, device.digits, device.drift)
    return f"{totp.token():0{device.digits}d}"


@pytest.fixture
def make_user(db: Any) -> Callable[..., User]:
    def _make(role: str = Role.CLIENT, *, mfa: bool | None = None, **extra: Any) -> User:
        n = next(_counter)
        user = User.objects.create_user(
            email=extra.pop("email", f"user{n}@example.test"),
            phone=extra.pop("phone", f"+9198{n:08d}"),
            password=extra.pop("password", PASSWORD),
            role=role,
            full_name=extra.pop("full_name", f"Test Person {n}"),
            display_name=extra.pop("display_name", ""),
            date_of_birth=extra.pop("date_of_birth", datetime.date(1990, 1, 1)),
            sex=extra.pop("sex", "female"),
        )
        if role == Role.DOCTOR:
            DoctorProfile.objects.create(
                user=user,
                practitioner_type=extra.pop("practitioner_type", PractitionerType.PSYCHOLOGIST),
            )
        if mfa if mfa is not None else role in (Role.DOCTOR, Role.ADMIN):
            TOTPDevice.objects.create(user=user, name="default", confirmed=True)
        return user

    return _make


def login(client: APIClient, user: User, *, verified: bool = True) -> APIClient:
    """Log in directly. With verified=True, also mark MFA as passed for this session."""
    client.force_login(user, backend="apps.accounts.backends.IdentifierBackend")
    if verified:
        device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if device is not None:
            session = client.session
            session["otp_device_id"] = device.persistent_id
            session.save()
    return client


@pytest.fixture
def as_role(make_user: Callable[..., User]) -> Callable[..., tuple[APIClient, User]]:
    def _as(role: str, *, verified: bool = True, **extra: Any) -> tuple[APIClient, User]:
        user = make_user(role, **extra)
        return login(APIClient(), user, verified=verified), user

    return _as


@pytest.fixture
def make_doctor(make_user: Callable[..., User]) -> Callable[..., DoctorProfile]:
    """An approved (by default) doctor with fees, languages and Monday 10:00-12:00 hours."""
    from apps.catalog.models import Language, Specialty
    from apps.doctors.models import VerificationStatus
    from apps.scheduling.models import AvailabilityRule

    def _make(
        *,
        languages: tuple[str, ...] = ("en",),
        gender: str = "female",
        fee_video: int | None = 59900,
        fee_chat: int | None = None,
        specialties: tuple[str, ...] = (),
        status: str = VerificationStatus.APPROVED,
        weekday: int | None = 0,
    ) -> DoctorProfile:
        user = make_user(Role.DOCTOR)
        p = user.doctor_profile
        p.gender = gender
        p.fee_video_paise = fee_video
        p.fee_chat_paise = fee_chat
        p.qualification = "M.Phil"
        p.verification_status = status
        p.save()
        p.languages.set(Language.objects.filter(code__in=languages))
        p.specialties.set(Specialty.objects.filter(slug__in=specialties))
        if weekday is not None:
            AvailabilityRule.objects.create(
                doctor=p,
                weekday=weekday,
                start_time=datetime.time(10),
                end_time=datetime.time(12),
                offers_chat=True,
            )
        return p

    return _make
