from __future__ import annotations

import datetime
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.doctors.models import VerificationStatus
from apps.scheduling import services
from apps.scheduling.models import AvailabilityException, AvailabilityRule

pytestmark = pytest.mark.django_db
IST = ZoneInfo("Asia/Kolkata")
RULES = "/api/v1/doctor/availability/rules/"
EXCEPTIONS = "/api/v1/doctor/availability/exceptions/"


def next_monday(weeks_ahead: int = 2) -> datetime.date:
    today = timezone.localdate()
    return today + datetime.timedelta(days=(7 - today.weekday()) % 7 + 7 * weeks_ahead)


def at(day: datetime.date, hh: int, mm: int = 0) -> datetime.datetime:
    return datetime.datetime.combine(day, datetime.time(hh, mm), tzinfo=IST)


@pytest.fixture
def doc(as_role: Any) -> tuple[Any, Any]:
    client, user = as_role(Role.DOCTOR)
    profile = user.doctor_profile
    profile.verification_status = VerificationStatus.APPROVED
    profile.fee_video_paise = 59900
    profile.save()
    return client, profile


def rule(
    profile: Any, weekday: int = 0, start: str = "10:00", end: str = "12:00", **kw: Any
) -> Any:
    return AvailabilityRule.objects.create(
        doctor=profile,
        weekday=weekday,
        start_time=datetime.time.fromisoformat(start),
        end_time=datetime.time.fromisoformat(end),
        **kw,
    )


# --- Slot computation ---------------------------------------------------------


def test_slots_follow_weekly_rule_with_break(doc: Any) -> None:
    _, profile = doc
    rule(profile)
    monday = next_monday()
    slots = services.slots(profile, "video", monday, 1)
    # 50-minute sessions on a 60-minute grid: 10:00 and 11:00 (ends 11:50).
    assert slots == [at(monday, 10), at(monday, 11)]


def test_session_type_must_be_offered(doc: Any) -> None:
    _, profile = doc
    rule(profile, offers_video=False, offers_chat=True)
    monday = next_monday()
    assert services.slots(profile, "video", monday, 1) == []
    assert len(services.slots(profile, "chat", monday, 1)) == 2


def test_whole_day_block_and_partial_block(doc: Any) -> None:
    _, profile = doc
    rule(profile)
    monday = next_monday()
    AvailabilityException.objects.create(doctor=profile, date=monday, kind="blocked")
    assert services.slots(profile, "video", monday, 1) == []

    AvailabilityException.objects.all().delete()
    AvailabilityException.objects.create(
        doctor=profile,
        date=monday,
        kind="blocked",
        start_time=datetime.time(10, 30),
        end_time=datetime.time(10, 45),
    )
    assert services.slots(profile, "video", monday, 1) == [at(monday, 11)]


def test_extra_window_adds_slots(doc: Any) -> None:
    _, profile = doc
    tuesday = next_monday() + datetime.timedelta(days=1)
    AvailabilityException.objects.create(
        doctor=profile,
        date=tuesday,
        kind="extra",
        start_time=datetime.time(18, 0),
        end_time=datetime.time(19, 0),
    )
    assert services.slots(profile, "video", tuesday, 1) == [at(tuesday, 18)]


def test_effective_dates_respected(doc: Any) -> None:
    _, profile = doc
    monday = next_monday()
    rule(profile, effective_from=monday + datetime.timedelta(days=1))
    assert services.slots(profile, "video", monday, 1) == []
    assert len(services.slots(profile, "video", monday, 8)) == 2


def test_lead_time_hides_slots_starting_within_an_hour(doc: Any, monkeypatch: Any) -> None:
    _, profile = doc
    monday = next_monday()
    rule(profile)
    monkeypatch.setattr(services, "_now", lambda: at(monday, 9, 30))
    assert services.slots(profile, "video", monday, 1) == [at(monday, 11)]


def test_window_is_capped(doc: Any) -> None:
    _, profile = doc
    assert services.MAX_DAYS == 28
    rule(profile)
    slots = services.slots(profile, "video", next_monday(), 365)
    assert len(slots) <= 2 * 4


# --- Doctor endpoints ----------------------------------------------------------


def test_doctor_creates_lists_and_deletes_rules(doc: Any) -> None:
    client, _ = doc
    res = client.post(
        RULES, {"weekday": 2, "start_time": "09:00", "end_time": "13:00"}, format="json"
    )
    assert res.status_code == 201, res.content
    assert len(client.get(RULES).json()) == 1
    rid = res.json()["id"]
    assert client.patch(f"{RULES}{rid}/", {"end_time": "12:00"}, format="json").status_code == 200
    assert client.delete(f"{RULES}{rid}/").status_code == 204


@pytest.mark.parametrize(
    "payload",
    [
        {"weekday": 0, "start_time": "12:00", "end_time": "10:00"},
        {
            "weekday": 0,
            "start_time": "10:00",
            "end_time": "12:00",
            "offers_video": False,
            "offers_chat": False,
        },
        {"weekday": 9, "start_time": "10:00", "end_time": "12:00"},
        {"weekday": 0, "start_time": "11:00", "end_time": "13:00"},  # overlaps existing
    ],
)
def test_invalid_rules_rejected(doc: Any, payload: dict[str, Any]) -> None:
    client, profile = doc
    rule(profile)
    assert client.post(RULES, payload, format="json").status_code == 400


def test_doctor_cannot_touch_another_doctors_rules(doc: Any, as_role: Any) -> None:
    _, profile = doc
    r = rule(profile)
    other, _ = as_role(Role.DOCTOR)
    assert other.get(RULES).json() == []
    assert other.patch(f"{RULES}{r.id}/", {"end_time": "11:00"}, format="json").status_code == 404
    assert other.delete(f"{RULES}{r.id}/").status_code == 404
    assert AvailabilityRule.objects.filter(pk=r.pk).exists()


def test_exceptions_crud_and_validation(doc: Any) -> None:
    client, _ = doc
    day = next_monday().isoformat()
    assert (
        client.post(EXCEPTIONS, {"date": day, "kind": "blocked"}, format="json").status_code == 201
    )
    # Extra windows need times.
    assert client.post(EXCEPTIONS, {"date": day, "kind": "extra"}, format="json").status_code == 400
    past = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
    assert (
        client.post(EXCEPTIONS, {"date": past, "kind": "blocked"}, format="json").status_code == 400
    )
    eid = client.get(EXCEPTIONS).json()[0]["id"]
    assert client.delete(f"{EXCEPTIONS}{eid}/").status_code == 204
