"""Milestone 7: the scheduler (Celery beat) and Google Calendar for doctors.

Calendar rules (CLAUDE.md): the doctor's own calendar only, title "Session", no patient
details. So: no client name, email or phone, no attendees (Google would email them), no
session type, no description beyond a generic line. Least-privilege scope.
"""

from __future__ import annotations

import datetime
import json
import logging
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, book, pay, slot_day
from .conftest import login

pytestmark = pytest.mark.django_db

REFRESH_TOKEN = "1//refresh-token-secret-value"
SCOPE = "https://www.googleapis.com/auth/calendar.events"


class FakeGoogle:
    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.deleted: list[str] = []
        self.revoked: list[str] = []
        self.exchanged: list[str] = []
        self.fail_next: str | None = None
        self.refresh_revoked = False
        self._n = 0

    def _maybe_fail(self, name: str) -> None:
        from apps.calendar_sync.google import GoogleError

        if self.fail_next == name:
            self.fail_next = None
            raise GoogleError("simulated outage")

    def exchange_code(self, code: str) -> dict[str, Any]:
        self._maybe_fail("exchange_code")
        self.exchanged.append(code)
        return {"refresh_token": REFRESH_TOKEN, "access_token": "access", "expires_in": 3600}

    def access_token(self, refresh_token: str) -> str:
        from apps.calendar_sync.google import GoogleAuthRevoked

        assert refresh_token == REFRESH_TOKEN
        if self.refresh_revoked:
            raise GoogleAuthRevoked("invalid_grant")
        return "access"

    def insert_event(self, access_token: str, calendar_id: str, body: dict[str, Any]) -> str:
        self._maybe_fail("insert_event")
        self._n += 1
        event_id = f"evt{self._n:04d}"
        self.events[event_id] = {"calendar_id": calendar_id, **body}
        return event_id

    def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None:
        self._maybe_fail("delete_event")
        self.deleted.append(event_id)
        self.events.pop(event_id, None)

    def revoke(self, token: str) -> None:
        self.revoked.append(token)


@pytest.fixture
def google(monkeypatch: Any, settings: Any) -> FakeGoogle:
    settings.GOOGLE_OAUTH_CLIENT_ID = "client-id.apps.googleusercontent.com"
    settings.GOOGLE_OAUTH_CLIENT_SECRET = "client-secret"  # noqa: S105 - test value
    settings.GOOGLE_OAUTH_REDIRECT_URI = "https://mindcare.test/api/v1/doctor/calendar/callback/"
    fake = FakeGoogle()
    monkeypatch.setattr("apps.calendar_sync.google.get_google", lambda: fake)
    return fake


@pytest.fixture
def doctor(bookable_doctor: Any) -> Any:
    return bookable_doctor()


@pytest.fixture
def doctor_api(doctor: Any) -> APIClient:
    return login(APIClient(), doctor.user)


@pytest.fixture
def client_api(as_role: Any) -> APIClient:
    client, _ = as_role(Role.CLIENT, full_name="Asha Kumari", display_name="Asha")
    return client


def connect(doctor_api: APIClient) -> None:
    res = doctor_api.post("/api/v1/doctor/calendar/connect/")
    state = parse_qs(urlparse(res.json()["auth_url"]).query)["state"][0]
    done = doctor_api.get(f"/api/v1/doctor/calendar/callback/?code=auth-code&state={state}")
    assert done.status_code == 302, done.content


def paid_booking(
    client_api: APIClient, doctor: Any, gateway: Any, capture: Any, hour: int = 10
) -> str:
    with capture(execute=True):
        res = book(client_api, doctor, at(slot_day(), hour))
        assert pay(client_api, gateway, res).status_code == 200
    return res.json()["booking"]["id"]


# --- Scheduler -------------------------------------------------------------------------------


def test_beat_schedule_runs_every_job() -> None:
    from django.conf import settings

    schedule = {
        v["task"]: v["schedule"]
        for v in settings.CELERY_BEAT_SCHEDULE.values()
        if v["task"] != "apps.payouts.tasks.build_weekly_statements"  # crontab, own test
    }
    assert schedule == {
        "apps.bookings.tasks.expire_holds": 5 * 60,
        "apps.bookings.tasks.complete_sessions": 10 * 60,
        "apps.bookings.tasks.retry_settlements": 15 * 60,
        "apps.calendar_sync.tasks.retry_unsynced": 15 * 60,
        "apps.notifications.tasks.queue_reminders": 5 * 60,
        "apps.notifications.tasks.retry_notifications": 10 * 60,
        "apps.privacy.tasks.purge_expired_clinical_records": 24 * 60 * 60,
        "apps.privacy.tasks.purge_expired_exports": 60 * 60,
    }


def test_tasks_run_the_booking_jobs(
    client_api: APIClient, doctor: Any, gateway: Any, clock: Any
) -> None:
    from apps.bookings import tasks

    booking_id = book(client_api, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    clock(at(slot_day() - datetime.timedelta(days=6), 9))
    assert tasks.expire_holds.delay().get() == 1
    assert Booking.objects.get(pk=booking_id).status == BookingStatus.EXPIRED
    assert tasks.retry_settlements.delay().get() == 0
    assert tasks.complete_sessions.delay().get() == 0


# --- Connecting a calendar --------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,url",
    [
        ("get", "/api/v1/doctor/calendar/"),
        ("post", "/api/v1/doctor/calendar/connect/"),
        ("get", "/api/v1/doctor/calendar/callback/?code=x&state=y"),
        ("post", "/api/v1/doctor/calendar/disconnect/"),
    ],
)
def test_calendar_endpoints_are_doctor_only(
    api: APIClient, as_role: Any, method: str, url: str, google: FakeGoogle
) -> None:
    assert getattr(api, method)(url).status_code == 403
    for role in ("client", "admin"):
        assert getattr(as_role(role)[0], method)(url).status_code == 403
    assert getattr(as_role("doctor", verified=False)[0], method)(url).status_code == 403


def test_connect_asks_for_the_narrowest_scope(doctor_api: APIClient, google: FakeGoogle) -> None:
    res = doctor_api.post("/api/v1/doctor/calendar/connect/")
    url = urlparse(res.json()["auth_url"])
    q = parse_qs(url.query)
    assert url.netloc == "accounts.google.com"
    assert q["scope"] == [SCOPE]
    assert q["access_type"] == ["offline"] and q["prompt"] == ["consent"]
    assert q["redirect_uri"] == ["https://mindcare.test/api/v1/doctor/calendar/callback/"]
    assert len(q["state"][0]) >= 32


def test_callback_rejects_a_forged_state(doctor_api: APIClient, google: FakeGoogle) -> None:
    doctor_api.post("/api/v1/doctor/calendar/connect/")
    res = doctor_api.get("/api/v1/doctor/calendar/callback/?code=x&state=forged")
    assert res.status_code == 400
    assert google.exchanged == []
    assert doctor_api.get("/api/v1/doctor/calendar/").json()["connected"] is False


def test_state_from_another_doctor_is_rejected(
    doctor_api: APIClient, bookable_doctor: Any, google: FakeGoogle
) -> None:
    res = doctor_api.post("/api/v1/doctor/calendar/connect/")
    state = parse_qs(urlparse(res.json()["auth_url"]).query)["state"][0]
    other = login(APIClient(), bookable_doctor().user)
    other.post("/api/v1/doctor/calendar/connect/")
    assert other.get(f"/api/v1/doctor/calendar/callback/?code=x&state={state}").status_code == 400


def test_connecting_stores_the_token_encrypted_and_never_shows_it(
    doctor_api: APIClient, google: FakeGoogle, caplog: Any
) -> None:
    caplog.set_level(logging.DEBUG)
    connect(doctor_api)
    status = doctor_api.get("/api/v1/doctor/calendar/").json()
    assert status["connected"] is True and status["needs_reconnect"] is False
    assert REFRESH_TOKEN not in json.dumps(status)
    with connection.cursor() as cur:
        cur.execute("SELECT refresh_token FROM calendar_sync_calendarconnection")
        [(stored,)] = cur.fetchall()
    assert REFRESH_TOKEN not in stored
    assert AuditLog.objects.filter(action="calendar.connect").exists()
    assert REFRESH_TOKEN not in json.dumps(list(AuditLog.objects.values("metadata")))
    assert REFRESH_TOKEN not in caplog.text


def test_callback_redirects_back_to_the_calendar_page(
    doctor_api: APIClient, google: FakeGoogle
) -> None:
    res = doctor_api.post("/api/v1/doctor/calendar/connect/")
    state = parse_qs(urlparse(res.json()["auth_url"]).query)["state"][0]
    done = doctor_api.get(f"/api/v1/doctor/calendar/callback/?code=c&state={state}")
    assert done["Location"] == "/doctor/calendar?connected=1"
    # The state is single-use.
    again = doctor_api.get(f"/api/v1/doctor/calendar/callback/?code=c&state={state}")
    assert again.status_code == 400


def test_doctor_declining_on_google_is_handled(doctor_api: APIClient, google: FakeGoogle) -> None:
    res = doctor_api.post("/api/v1/doctor/calendar/connect/")
    state = parse_qs(urlparse(res.json()["auth_url"]).query)["state"][0]
    done = doctor_api.get(f"/api/v1/doctor/calendar/callback/?error=access_denied&state={state}")
    assert done.status_code == 302 and done["Location"] == "/doctor/calendar?connected=0"


# --- Events --------------------------------------------------------------------------------------


def test_confirmed_booking_puts_a_bare_session_in_the_doctors_calendar(
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    connect(doctor_api)
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    booking = Booking.objects.get(pk=booking_id)
    [(event_id, event)] = google.events.items()
    assert booking.google_event_id == event_id
    assert event["calendar_id"] == "primary"
    assert event["summary"] == "Session"
    assert event["start"] == {
        "dateTime": booking.start_at.astimezone(datetime.UTC).isoformat(),
        "timeZone": "Asia/Kolkata",
    }
    assert "attendees" not in event  # Google would email them
    assert event["visibility"] == "private"
    text = json.dumps(event)
    client = booking.client
    for private in (client.full_name, "Asha", client.email, client.phone, "video", str(client.id)):
        assert private not in text


def test_no_calendar_no_event(
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    assert google.events == {}
    assert Booking.objects.get(pk=booking_id).status == BookingStatus.CONFIRMED


@pytest.mark.parametrize("who", ["client", "doctor"])
def test_cancelling_removes_the_event(
    who: str,
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    connect(doctor_api)
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    with django_capture_on_commit_callbacks(execute=True):
        if who == "client":
            client_api.post(f"/api/v1/client/bookings/{booking_id}/cancel/")
        else:
            doctor_api.post(
                f"/api/v1/doctor/bookings/{booking_id}/cancel/",
                {"reason_code": "unwell"},
                format="json",
            )
    assert google.events == {} and len(google.deleted) == 1
    assert Booking.objects.get(pk=booking_id).google_event_id == ""


def test_completed_sessions_stay_in_the_calendar(
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    clock: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    connect(doctor_api)
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    clock(at(slot_day(), 11))
    with django_capture_on_commit_callbacks(execute=True):
        doctor_api.post(f"/api/v1/doctor/bookings/{booking_id}/complete/")
    assert len(google.events) == 1 and google.deleted == []


def test_google_outage_never_blocks_a_booking_and_is_retried(
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    from apps.calendar_sync import tasks

    connect(doctor_api)
    google.fail_next = "insert_event"
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    booking = Booking.objects.get(pk=booking_id)
    assert booking.status == BookingStatus.CONFIRMED and booking.google_event_id == ""
    assert tasks.retry_unsynced.delay().get() == 1
    assert Booking.objects.get(pk=booking_id).google_event_id != ""


def test_revoked_access_is_shown_and_does_not_break_bookings(
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    connect(doctor_api)
    google.refresh_revoked = True  # the doctor removed MindCare in their Google account
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    assert Booking.objects.get(pk=booking_id).status == BookingStatus.CONFIRMED
    assert doctor_api.get("/api/v1/doctor/calendar/").json()["needs_reconnect"] is True


def test_disconnect_removes_upcoming_events_and_revokes(
    doctor_api: APIClient,
    client_api: APIClient,
    doctor: Any,
    gateway: Any,
    google: FakeGoogle,
    django_capture_on_commit_callbacks: Any,
) -> None:
    connect(doctor_api)
    booking_id = paid_booking(client_api, doctor, gateway, django_capture_on_commit_callbacks)
    res = doctor_api.post("/api/v1/doctor/calendar/disconnect/")
    assert res.status_code == 200
    assert google.events == {} and google.revoked == [REFRESH_TOKEN]
    assert Booking.objects.get(pk=booking_id).google_event_id == ""
    assert doctor_api.get("/api/v1/doctor/calendar/").json()["connected"] is False
    assert AuditLog.objects.filter(action="calendar.disconnect").exists()
