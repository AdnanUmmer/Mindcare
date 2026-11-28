"""Shared fixtures for the bookings and payments tests."""

from __future__ import annotations

import datetime
import hashlib
import hmac
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import Language
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.scheduling import services as scheduling
from apps.scheduling.models import AvailabilityRule

from .fake_gateway import FakeRazorpay

IST = ZoneInfo("Asia/Kolkata")
KEY_ID = "rzp_test_KEYID000000000"
KEY_SECRET = "test-key-secret-not-real"  # noqa: S105 - test-only value
WEBHOOK_SECRET = "test-webhook-secret-not-real"  # noqa: S105 - test-only value
LINKED_ACCOUNT = "acc_TESTLINKED0001"

VIDEO_FEE = 60000  # ₹600
CHAT_FEE = 40000  # ₹400


@pytest.fixture(autouse=True)
def razorpay_settings(settings: Any) -> None:
    settings.RAZORPAY_KEY_ID = KEY_ID
    settings.RAZORPAY_KEY_SECRET = KEY_SECRET
    settings.RAZORPAY_WEBHOOK_SECRET = WEBHOOK_SECRET


@pytest.fixture
def gateway(monkeypatch: Any) -> FakeRazorpay:
    fake = FakeRazorpay()
    monkeypatch.setattr("apps.payments.gateway.get_gateway", lambda: fake)
    return fake


def checkout_signature(order_id: str, payment_id: str, secret: str = KEY_SECRET) -> str:
    return hmac.new(
        secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()


def webhook_signature(body: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def slot_day() -> datetime.date:
    """A Monday at least a week away, so every slot is well past the lead time."""
    today = timezone.localdate()
    return today + datetime.timedelta(days=(7 - today.weekday()) % 7 + 7)


def at(day: datetime.date, hour: int, minute: int = 0) -> datetime.datetime:
    return datetime.datetime.combine(day, datetime.time(hour, minute), tzinfo=IST)


@pytest.fixture
def clock(monkeypatch: Any) -> Callable[[datetime.datetime], None]:
    """Set "now" for scheduling, bookings and payments (they all read scheduling._now)."""

    def _set(when: datetime.datetime) -> None:
        monkeypatch.setattr(scheduling, "_now", lambda: when)

    return _set


@pytest.fixture
def bookable_doctor(make_user: Any) -> Callable[..., DoctorProfile]:
    def _make(*, linked_account: str | None = LINKED_ACCOUNT, **extra: Any) -> DoctorProfile:
        user = make_user(Role.DOCTOR, **extra)
        p = user.doctor_profile
        p.verification_status = VerificationStatus.APPROVED
        p.qualification = "M.Phil"
        p.fee_video_paise = VIDEO_FEE
        p.fee_chat_paise = CHAT_FEE
        p.razorpay_account_id = linked_account or ""
        p.save()
        p.languages.set(Language.objects.filter(code="en"))
        for weekday in range(7):
            AvailabilityRule.objects.create(
                doctor=p,
                weekday=weekday,
                start_time=datetime.time(10),
                end_time=datetime.time(13),
                offers_video=True,
                offers_chat=True,
            )
        return p

    return _make


def book(client: Any, doctor: DoctorProfile, start: datetime.datetime, kind: str = "video") -> Any:
    return client.post(
        "/api/v1/client/bookings/",
        {"doctor": str(doctor.id), "session_type": kind, "start_at": start.isoformat()},
        format="json",
    )


def pay(client: Any, gateway: FakeRazorpay, res: Any, *, status: str = "captured") -> Any:
    """Book-and-pay helper: pay the order from a booking response via the verify endpoint."""
    body = res.json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, body["checkout"]["amount"], status=status)
    return client.post(
        f"/api/v1/client/bookings/{body['booking']['id']}/pay/",
        {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": checkout_signature(order_id, payment_id),
        },
        format="json",
    )
