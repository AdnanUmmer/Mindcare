"""Milestone 8a: reviews (PRD §3 "reviews and ratings visible to all clients").

Decisions of 2026-11-28: shown as "Verified client" with no name; admins can hide a review
(never edit it) with a reason. Defaults: one review per completed session, within 30 days
of the session ending, and no editing after posting.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import CancellationRule, PlatformSettings

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, slot_day
from .conftest import login

pytestmark = pytest.mark.django_db


def finished_booking(
    client_user: Any, doctor: Any, *, hour: int = 10, status: str = BookingStatus.COMPLETED
) -> Booking:
    start = at(slot_day(), hour)
    return Booking.objects.create(
        client=client_user,
        doctor=doctor,
        session_type="video",
        start_at=start,
        end_at=start + datetime.timedelta(minutes=50),
        status=status,
        fee_paise=60000,
        commission_bps=1500,
        charge_paise=60000 if status == BookingStatus.COMPLETED else None,
        platform_settings=PlatformSettings.current(),
        cancellation_rule=CancellationRule.current(),
    )


@pytest.fixture
def setup(make_user: Any, bookable_doctor: Any, clock: Any) -> dict[str, Any]:
    client_user = make_user(Role.CLIENT, full_name="Asha Kumari", display_name="Asha")
    doctor = bookable_doctor()
    booking = finished_booking(client_user, doctor)
    clock(at(slot_day(), 12))  # the session has ended
    return {
        "client_user": client_user,
        "client": login(APIClient(), client_user),
        "doctor": doctor,
        "booking": booking,
    }


def review(s: dict[str, Any], rating: int = 5, text: str = "Very helpful and kind.") -> Any:
    return s["client"].post(
        f"/api/v1/client/bookings/{s['booking'].id}/review/",
        {"rating": rating, "text": text},
        format="json",
    )


@pytest.mark.parametrize(
    "method,url,allowed",
    [
        ("post", "/api/v1/client/bookings/{b}/review/", {"client"}),
        # /api/v1/doctors/{d}/reviews/ is public: see test_public_directory.py
        ("get", "/api/v1/doctor/reviews/", {"doctor"}),
        ("get", "/api/v1/admin/reviews/", {"admin"}),
        ("post", "/api/v1/admin/reviews/{b}/hide/", {"admin"}),
        ("post", "/api/v1/admin/reviews/{b}/unhide/", {"admin"}),
    ],
)
def test_role_matrix(
    api: APIClient, as_role: Any, setup: dict[str, Any], method: str, url: str, allowed: set[str]
) -> None:
    url = url.format(b=setup["booking"].id, d=setup["doctor"].id)
    assert getattr(api, method)(url, {}, format="json").status_code == 403
    for role in ("client", "doctor", "admin"):
        status = getattr(as_role(role)[0], method)(url, {}, format="json").status_code
        if role in allowed:
            assert status not in (401, 403), (role, url)
        else:
            assert status == 403, (role, url)


def test_client_reviews_a_completed_session(setup: dict[str, Any]) -> None:
    res = review(setup)
    assert res.status_code == 201, res.content
    assert AuditLog.objects.filter(action="review.create").exists()
    detail = setup["client"].get(f"/api/v1/client/bookings/{setup['booking'].id}/").json()
    assert detail["review"]["rating"] == 5 and detail["can_review"] is False


def test_only_one_review_and_no_editing(setup: dict[str, Any]) -> None:
    assert review(setup).status_code == 201
    assert review(setup, rating=1, text="changed my mind").status_code == 409


@pytest.mark.parametrize(
    "status",
    [BookingStatus.CONFIRMED, BookingStatus.CANCELLED_CLIENT, BookingStatus.NO_SHOW_CLIENT],
)
def test_only_completed_sessions_can_be_reviewed(setup: dict[str, Any], status: str) -> None:
    other = finished_booking(setup["client_user"], setup["doctor"], hour=11, status=status)
    res = setup["client"].post(
        f"/api/v1/client/bookings/{other.id}/review/", {"rating": 4}, format="json"
    )
    assert res.status_code == 409


def test_review_window_is_30_days(setup: dict[str, Any], clock: Any) -> None:
    clock(setup["booking"].end_at + datetime.timedelta(days=31))
    assert review(setup).status_code == 409


def test_cannot_review_someone_elses_session(setup: dict[str, Any], as_role: Any) -> None:
    stranger, _ = as_role(Role.CLIENT)
    res = stranger.post(
        f"/api/v1/client/bookings/{setup['booking'].id}/review/", {"rating": 1}, format="json"
    )
    assert res.status_code == 404


@pytest.mark.parametrize(
    "payload", [{"rating": 0}, {"rating": 6}, {"rating": 3, "text": "x" * 1001}]
)
def test_review_validation(setup: dict[str, Any], payload: dict[str, Any]) -> None:
    res = setup["client"].post(
        f"/api/v1/client/bookings/{setup['booking'].id}/review/", payload, format="json"
    )
    assert res.status_code == 400


def test_public_reviews_are_anonymous(setup: dict[str, Any], as_role: Any) -> None:
    review(setup, rating=4)
    other_client, _ = as_role(Role.CLIENT)
    res = other_client.get(f"/api/v1/doctors/{setup['doctor'].id}/reviews/")
    [item] = res.json()["results"]
    assert item["author"] == "Verified client"
    assert item["rating"] == 4 and item["text"] == "Very helpful and kind."
    text = json.dumps(res.json())
    c = setup["client_user"]
    for private in (c.full_name, "Asha", c.email, c.phone, str(c.id), str(setup["booking"].id)):
        assert private not in text
    profile = other_client.get(f"/api/v1/doctors/{setup['doctor'].id}/").json()
    assert profile["review_count"] == 1 and profile["rating_average"] == 4.0


def test_admin_hides_with_a_reason_and_it_disappears_everywhere(
    setup: dict[str, Any], as_role: Any
) -> None:
    review(setup, rating=1, text="Dr X's other patient Ravi told me...")
    admin, _ = as_role(Role.ADMIN)
    url = f"/api/v1/admin/reviews/{setup['booking'].id}/hide/"
    assert admin.post(url, {}, format="json").status_code == 400  # reason required
    res = admin.post(url, {"reason": "Names another client"}, format="json")
    assert res.status_code == 200
    viewer, _ = as_role(Role.CLIENT)
    assert viewer.get(f"/api/v1/doctors/{setup['doctor'].id}/reviews/").json()["results"] == []
    profile = viewer.get(f"/api/v1/doctors/{setup['doctor'].id}/").json()
    assert profile["review_count"] == 0 and profile["rating_average"] is None
    doctor_api = login(APIClient(), setup["doctor"].user)
    assert doctor_api.get("/api/v1/doctor/reviews/").json() == []
    mine = setup["client"].get(f"/api/v1/client/bookings/{setup['booking'].id}/").json()
    assert mine["review"]["hidden"] is True
    log = AuditLog.objects.get(action="review.hide")
    assert "Ravi" not in json.dumps(log.metadata) and "Names" not in json.dumps(log.metadata)
    # Hiding is reversible; the text was never changed.
    admin.post(f"/api/v1/admin/reviews/{setup['booking'].id}/unhide/", {}, format="json")
    [item] = viewer.get(f"/api/v1/doctors/{setup['doctor'].id}/reviews/").json()["results"]
    assert item["text"] == "Dr X's other patient Ravi told me..."


def test_doctor_sees_own_reviews_without_client_identity(setup: dict[str, Any]) -> None:
    review(setup)
    [item] = login(APIClient(), setup["doctor"].user).get("/api/v1/doctor/reviews/").json()
    assert item["author"] == "Verified client"
    assert "booking" not in json.dumps(item) and str(setup["booking"].id) not in json.dumps(item)
