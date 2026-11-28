"""Email and SMS notifications (PRD §3 reminders; decisions of 2026-11-28).

Rules under test:
- The right people hear about each event, once per channel, even if asked twice.
- No message carries a client's name, a note, or anything about their condition
  (CLAUDE.md rule 1). Messages give a time and a link.
- Failures are retried, then given up, and never log an address.
- SMS stays off until MSG91 is configured with DLT-approved templates.
"""

from __future__ import annotations

import datetime
import io
import json
import logging
from typing import Any

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.bookings.models import Booking
from apps.catalog.models import Language
from apps.clients.models import LanguageAlert
from apps.clients.receivers import match_language_alerts
from apps.notifications import channels, services
from apps.notifications.models import Channel, Kind, Notification, Status

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, book, pay, slot_day
from .conftest import login

pytestmark = pytest.mark.django_db

CLIENT_NAME = "Asha Verma"
CLIENT_SHOWN = "Ashu"


@pytest.fixture
def client_pair(as_role: Any) -> tuple[Any, Any]:
    return as_role(Role.CLIENT, full_name=CLIENT_NAME, display_name=CLIENT_SHOWN)


@pytest.fixture
def doctor(bookable_doctor: Any) -> Any:
    return bookable_doctor(full_name="Dr. Kavya Rao")


@pytest.fixture
def login_doctor(doctor: Any) -> Any:
    return login(APIClient(), doctor.user)


@pytest.fixture
def confirmed(
    client_pair: tuple[Any, Any], doctor: Any, gateway: Any, django_capture_on_commit_callbacks: Any
) -> Booking:
    api, _ = client_pair
    with django_capture_on_commit_callbacks(execute=True):
        res = book(api, doctor, at(slot_day(), 10))
        assert pay(api, gateway, res).status_code == 200
    return Booking.objects.get(pk=res.json()["booking"]["id"])


def recipients() -> list[str]:
    return sorted(m.to[0] for m in mail.outbox)


def assert_private(message: Any) -> None:
    text = f"{message.subject}\n{message.body}"
    assert CLIENT_NAME not in text and CLIENT_SHOWN not in text
    assert "112" in text and "14416" in text  # the crisis line is always there


# --- Who hears about what ---------------------------------------------------------------


def test_paying_tells_client_and_doctor_without_naming_the_client(
    confirmed: Booking, client_pair: tuple[Any, Any], doctor: Any
) -> None:
    _, client = client_pair
    assert recipients() == sorted([client.email, doctor.user.email])
    for m in mail.outbox:
        assert_private(m)
        assert "India time" in m.body
    to_client = next(m for m in mail.outbox if m.to == [client.email])
    assert f"https://mindcare.test/client/bookings/{confirmed.pk}" in to_client.body
    to_doctor = next(m for m in mail.outbox if m.to == [doctor.user.email])
    assert "https://mindcare.test/doctor/sessions" in to_doctor.body
    assert str(confirmed.pk) not in to_doctor.body


def test_doctor_cancelling_tells_the_client_only(
    confirmed: Booking,
    client_pair: tuple[Any, Any],
    login_doctor: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    _, client = client_pair
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        res = login_doctor.post(
            f"/api/v1/doctor/bookings/{confirmed.pk}/cancel/",
            {"reason_code": "unwell"},
            format="json",
        )
    assert res.status_code == 200, res.content
    assert recipients() == [client.email]
    assert "full refund" in mail.outbox[0].body
    assert_private(mail.outbox[0])


def test_client_cancelling_tells_the_doctor_only(
    confirmed: Booking,
    client_pair: tuple[Any, Any],
    doctor: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    api, _ = client_pair
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        assert api.post(f"/api/v1/client/bookings/{confirmed.pk}/cancel/").status_code == 200
    assert recipients() == [doctor.user.email]
    assert_private(mail.outbox[0])


def test_cancelling_an_unpaid_hold_tells_nobody(
    client_pair: tuple[Any, Any],
    doctor: Any,
    gateway: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    api, _ = client_pair
    with django_capture_on_commit_callbacks(execute=True):
        res = book(api, doctor, at(slot_day(), 11))
        api.post(f"/api/v1/client/bookings/{res.json()['booking']['id']}/cancel/")
    assert mail.outbox == [] and not Notification.objects.exists()


def test_the_same_event_is_never_sent_twice(
    confirmed: Booking, django_capture_on_commit_callbacks: Any
) -> None:
    before = len(mail.outbox)
    with django_capture_on_commit_callbacks(execute=True):
        services.notify_booking(confirmed, Kind.BOOKING_CONFIRMED)
    assert len(mail.outbox) == before
    for n in Notification.objects.all():
        assert services.deliver(n.pk) == Status.SENT  # already sent: a no-op
    assert len(mail.outbox) == before


# --- Reminders --------------------------------------------------------------------------


def _move(booking: Booking, start_in: datetime.timedelta, created_ago: datetime.timedelta) -> None:
    now = timezone.now()
    Booking.objects.filter(pk=booking.pk).update(
        start_at=now + start_in,
        end_at=now + start_in + datetime.timedelta(minutes=50),
        created_at=now - created_ago,
    )


def test_day_before_and_hour_before_reminders(
    confirmed: Booking, django_capture_on_commit_callbacks: Any
) -> None:
    mail.outbox.clear()
    _move(confirmed, datetime.timedelta(hours=20), created_ago=datetime.timedelta(days=5))
    with django_capture_on_commit_callbacks(execute=True):
        services.queue_reminders()
        services.queue_reminders()  # the beat runs every 5 minutes: still one each
    assert len(mail.outbox) == 2 and all("tomorrow" in m.subject for m in mail.outbox)

    mail.outbox.clear()
    _move(confirmed, datetime.timedelta(minutes=50), created_ago=datetime.timedelta(days=5))
    with django_capture_on_commit_callbacks(execute=True):
        services.queue_reminders()
    assert len(mail.outbox) == 2 and all(
        "soon" in m.subject or "hour" in m.subject for m in mail.outbox
    )
    for m in mail.outbox:
        assert_private(m)


def test_no_day_before_reminder_for_a_late_booking(
    confirmed: Booking, django_capture_on_commit_callbacks: Any
) -> None:
    mail.outbox.clear()
    _move(confirmed, datetime.timedelta(hours=20), created_ago=datetime.timedelta(hours=1))
    with django_capture_on_commit_callbacks(execute=True):
        services.queue_reminders()
    assert mail.outbox == []  # the confirmation has only just gone out


def test_a_queued_reminder_for_a_cancelled_session_is_dropped(
    confirmed: Booking, client_pair: tuple[Any, Any]
) -> None:
    _, client = client_pair
    n = Notification.objects.create(
        user=client, kind=Kind.REMINDER_1H, channel=Channel.EMAIL, ref=str(confirmed.pk)
    )
    Booking.objects.filter(pk=confirmed.pk).update(status="cancelled_doctor")
    mail.outbox.clear()
    assert services.deliver(n.pk) == Status.SKIPPED
    assert mail.outbox == []


# --- Failures ---------------------------------------------------------------------------


def test_failures_are_retried_then_given_up_without_logging_the_address(
    confirmed: Booking, client_pair: tuple[Any, Any], monkeypatch: Any, caplog: Any
) -> None:
    _, client = client_pair
    n = Notification.objects.create(
        user=client, kind=Kind.REMINDER_24H, channel=Channel.EMAIL, ref=str(confirmed.pk)
    )

    def broken(to: str, message: Any) -> None:
        raise OSError(f"550 mailbox {to} unavailable")

    monkeypatch.setattr(channels, "send_email", broken)
    caplog.set_level(logging.WARNING)
    for attempt in range(1, services.MAX_ATTEMPTS + 1):
        status = services.deliver(n.pk)
        n.refresh_from_db()
        assert n.attempts == attempt and n.last_error == "OSError"
        assert status == (Status.FAILED if attempt == services.MAX_ATTEMPTS else Status.PENDING)
    assert client.email not in caplog.text
    assert services.deliver(n.pk) == Status.FAILED  # stays given up


def test_erased_accounts_are_not_contacted(
    confirmed: Booking, client_pair: tuple[Any, Any]
) -> None:
    _, client = client_pair
    n = Notification.objects.create(
        user=client, kind=Kind.REMINDER_1H, channel=Channel.EMAIL, ref=str(confirmed.pk)
    )
    type(client).objects.filter(pk=client.pk).update(deleted_at=timezone.now())
    mail.outbox.clear()
    assert services.deliver(n.pk) == Status.SKIPPED and mail.outbox == []


def test_email_off_means_nothing_is_queued(
    settings: Any, confirmed: Booking, django_capture_on_commit_callbacks: Any
) -> None:
    settings.NOTIFY_EMAIL_ENABLED = False
    Notification.objects.all().delete()
    with django_capture_on_commit_callbacks(execute=True):
        services.notify_booking(confirmed, Kind.REMINDER_1H)
    assert not Notification.objects.exists()


# --- SMS --------------------------------------------------------------------------------


def test_sms_is_off_until_msg91_and_a_template_are_configured(confirmed: Booking) -> None:
    assert not Notification.objects.filter(channel=Channel.SMS).exists()


def test_sms_uses_the_dlt_template_with_time_and_link_only(
    settings: Any,
    confirmed: Booking,
    client_pair: tuple[Any, Any],
    monkeypatch: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    _, client = client_pair
    settings.NOTIFY_SMS_ENABLED = True
    settings.MSG91_AUTH_KEY = "test-auth-key-not-real"
    settings.MSG91_TEMPLATES = {**settings.MSG91_TEMPLATES, "cancelled_by_doctor": "tmpl-cxl"}
    sent: list[dict[str, Any]] = []

    class Response(io.BytesIO):
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *exc: object) -> None:
            pass

    def fake_urlopen(req: Any, timeout: float) -> Response:
        sent.append(
            {"url": req.full_url, "headers": dict(req.header_items()), "body": json.loads(req.data)}
        )
        return Response(b'{"type": "success", "message": "ok"}')

    monkeypatch.setattr(channels.urllib.request, "urlopen", fake_urlopen)
    with django_capture_on_commit_callbacks(execute=True):
        services.notify_booking(confirmed, Kind.CANCELLED_BY_DOCTOR)
        services.notify_booking(confirmed, Kind.REMINDER_1H)  # no template: email only
    assert len(sent) == 1
    req = sent[0]
    assert req["url"] == "https://control.msg91.com/api/v5/flow"
    assert req["headers"]["Authkey"] == "test-auth-key-not-real"
    assert req["body"]["template_id"] == "tmpl-cxl"
    (recipient,) = req["body"]["recipients"]
    assert recipient["mobiles"] == client.phone.lstrip("+") and len(recipient["mobiles"]) == 12
    assert set(recipient) == {"mobiles", "VAR1", "VAR2"}
    assert CLIENT_NAME not in json.dumps(req["body"])
    assert Notification.objects.get(channel=Channel.SMS).status == Status.SENT


# --- Language alerts --------------------------------------------------------------------


def test_client_hears_when_a_doctor_in_their_language_is_approved(
    client_pair: tuple[Any, Any], bookable_doctor: Any, django_capture_on_commit_callbacks: Any
) -> None:
    _, client = client_pair
    tamil = Language.objects.get(code="ta")
    LanguageAlert.objects.create(client=client, language=tamil)
    doc = bookable_doctor()
    doc.languages.add(tamil)
    with django_capture_on_commit_callbacks(execute=True):
        match_language_alerts(sender=None, profile=doc)
    assert recipients() == [client.email]
    assert "Tamil" in mail.outbox[0].body and "/client/search" in mail.outbox[0].body
    assert LanguageAlert.objects.get(client=client).matched_at is not None
