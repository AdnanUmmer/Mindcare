"""Milestone 8b: DPDP data requests (PRD §9) and retention.

Decisions of 2026-11-28:
- clients and doctors can ask for access, correction or erasure;
- access exports are built automatically and only the requester can download them; they
  include doctors' notes about a client (no admin ever sees the export);
- erasure anonymises the account now; clinical records are kept, cut off from the
  person, and crypto-shredded when the retention period ends.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.bookings.models import BookingStatus
from apps.clinical.models import CareKey, ChatMessage, ClinicalNote
from apps.privacy.models import DataRequest
from core import storage

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, slot_day
from .conftest import PASSWORD, login
from .test_reviews import finished_booking

pytestmark = pytest.mark.django_db

NOTE = "Client reports improved sleep"
CHAT = "Thank you, this helped a lot"


@pytest.fixture
def world(make_user: Any, bookable_doctor: Any, clock: Any) -> dict[str, Any]:
    from apps.clinical import services as clinical

    client_user = make_user(Role.CLIENT, full_name="Asha Kumari", email="asha@example.test")
    doctor = bookable_doctor(full_name="Dr Meera Nair")
    booking = finished_booking(client_user, doctor, status=BookingStatus.CONFIRMED)
    clock(at(slot_day(), 10, 10))
    clinical.send_message(client_user, booking, CHAT)
    clinical.add_note(doctor.user, booking, NOTE)
    clock(at(slot_day(), 12))
    return {
        "client_user": client_user,
        "client": login(APIClient(), client_user),
        "doctor": doctor,
        "doctor_api": login(APIClient(), doctor.user),
        "booking": booking,
    }


def ask(api: APIClient, kind: str, **extra: Any) -> Any:
    return api.post("/api/v1/me/data-requests/", {"kind": kind, **extra}, format="json")


# --- Permissions -----------------------------------------------------------------------------


def test_role_matrix(api: APIClient, as_role: Any) -> None:
    for method, url in [
        ("get", "/api/v1/me/data-requests/"),
        ("post", "/api/v1/me/data-requests/"),
        ("get", "/api/v1/me/data-requests/00000000-0000-0000-0000-000000000000/export/"),
    ]:
        assert getattr(api, method)(url, {}, format="json").status_code == 403
        assert getattr(as_role(Role.ADMIN)[0], method)(url, {}, format="json").status_code == 403
        for role in (Role.CLIENT, Role.DOCTOR):
            assert getattr(as_role(role)[0], method)(url, {}, format="json").status_code != 403
    for method, url in [
        ("get", "/api/v1/admin/data-requests/"),
        ("post", "/api/v1/admin/data-requests/00000000-0000-0000-0000-000000000000/complete/"),
        ("post", "/api/v1/admin/data-requests/00000000-0000-0000-0000-000000000000/reject/"),
        ("post", "/api/v1/admin/data-requests/00000000-0000-0000-0000-000000000000/correct/"),
    ]:
        assert getattr(api, method)(url, {}, format="json").status_code == 403
        for role in (Role.CLIENT, Role.DOCTOR):
            assert getattr(as_role(role)[0], method)(url, {}, format="json").status_code == 403
        assert getattr(as_role(Role.ADMIN)[0], method)(url, {}, format="json").status_code != 403


# --- Access ------------------------------------------------------------------------------------


def test_client_export_has_their_data_including_notes(world: dict[str, Any]) -> None:
    res = ask(world["client"], "access")
    assert res.status_code == 201, res.content
    req = world["client"].get("/api/v1/me/data-requests/").json()[0]
    assert req["status"] == "completed" and req["export_available"] is True
    export = world["client"].get(f"/api/v1/me/data-requests/{req['id']}/export/")
    assert export.status_code == 200
    assert export["Content-Disposition"].startswith("attachment;")
    data = json.loads(export.content)
    assert data["account"]["email"] == "asha@example.test"
    assert data["account"]["full_name"] == "Asha Kumari"
    assert [b["id"] for b in data["bookings"]] == [str(world["booking"].id)]
    assert data["bookings"][0]["doctor"] == "Dr Meera Nair"
    assert [m["body"] for m in data["chat_messages"]] == [CHAT]
    assert [n["body"] for n in data["clinical_notes"]] == [NOTE]
    assert data["clinical_notes"][0]["doctor"] == "Dr Meera Nair"
    assert {c["consent_type"] for c in data["consents"]} == set()  # make_user adds none


def test_export_is_encrypted_at_rest_and_only_for_the_requester(
    world: dict[str, Any], as_role: Any
) -> None:
    ask(world["client"], "access")
    req = DataRequest.objects.get()
    raw = storage._path(req.export_name).read_bytes()
    assert b"asha@example.test" not in raw and NOTE.encode() not in raw
    url = f"/api/v1/me/data-requests/{req.id}/export/"
    assert as_role(Role.CLIENT)[0].get(url).status_code == 404
    assert world["doctor_api"].get(url).status_code == 404
    assert as_role(Role.ADMIN)[0].get(url).status_code == 403
    admin_list = as_role(Role.ADMIN)[0].get("/api/v1/admin/data-requests/").content.decode()
    assert NOTE not in admin_list and CHAT not in admin_list


def test_export_expires(world: dict[str, Any], clock: Any) -> None:
    ask(world["client"], "access")
    req = DataRequest.objects.get()
    clock(at(slot_day(), 12) + datetime.timedelta(days=8))
    assert world["client"].get(f"/api/v1/me/data-requests/{req.id}/export/").status_code == 410


def test_doctor_export_leaves_out_other_peoples_data(world: dict[str, Any]) -> None:
    ask(world["doctor_api"], "access")
    req = DataRequest.objects.get()
    data = json.loads(world["doctor_api"].get(f"/api/v1/me/data-requests/{req.id}/export/").content)
    assert data["account"]["full_name"] == "Dr Meera Nair"
    assert data["doctor_profile"]["qualification"] == "M.Phil"
    text = json.dumps(data)
    for other in ("Asha", "asha@example.test", NOTE, CHAT):
        assert other not in text
    assert len(data["bookings"]) == 1 and "client" not in data["bookings"][0]


def test_access_requests_are_audited_without_content(world: dict[str, Any]) -> None:
    ask(world["client"], "access")
    req = DataRequest.objects.get()
    world["client"].get(f"/api/v1/me/data-requests/{req.id}/export/")
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {
        "data_request.create",
        "data_request.export_ready",
        "data_request.export_download",
    } <= actions
    dump = json.dumps(list(AuditLog.objects.values("metadata")))
    assert NOTE not in dump and "asha@example.test" not in dump


# --- Correction --------------------------------------------------------------------------------


def test_correction_goes_to_an_admin_who_applies_it(world: dict[str, Any], as_role: Any) -> None:
    res = ask(world["client"], "correction", details="My email is now asha.k@example.test")
    assert res.status_code == 201
    admin, _ = as_role(Role.ADMIN)
    [item] = admin.get("/api/v1/admin/data-requests/?status=pending").json()
    assert item["kind"] == "correction" and "asha.k@example.test" in item["details"]
    res = admin.post(
        f"/api/v1/admin/data-requests/{item['id']}/correct/",
        {"email": "asha.k@example.test"},
        format="json",
    )
    assert res.status_code == 200, res.content
    user = User.objects.get(pk=world["client_user"].pk)
    assert user.email == "asha.k@example.test"
    assert User.objects.get_by_identifier("asha.k@example.test") == user
    assert DataRequest.objects.get().status == "completed"
    log = AuditLog.objects.get(action="data_request.correct")
    assert log.metadata["fields_changed"] == ["email"]
    assert "asha" not in json.dumps(log.metadata)


def test_correction_needs_details(world: dict[str, Any]) -> None:
    assert ask(world["client"], "correction").status_code == 400


def test_admin_can_reject_with_a_note(world: dict[str, Any], as_role: Any) -> None:
    ask(world["client"], "correction", details="Change my DOB")
    admin, _ = as_role(Role.ADMIN)
    req = DataRequest.objects.get()
    assert (
        admin.post(f"/api/v1/admin/data-requests/{req.id}/reject/", {}, format="json").status_code
        == 400
    )
    res = admin.post(
        f"/api/v1/admin/data-requests/{req.id}/reject/",
        {"note": "Please send proof of date of birth"},
        format="json",
    )
    assert res.status_code == 200
    mine = world["client"].get("/api/v1/me/data-requests/").json()[0]
    assert (
        mine["status"] == "rejected"
        and mine["response_note"] == "Please send proof of date of birth"
    )


# --- Erasure -----------------------------------------------------------------------------------


def test_erasure_needs_the_password(world: dict[str, Any]) -> None:
    assert ask(world["client"], "erasure", password="wrong").status_code == 400
    assert User.objects.get(pk=world["client_user"].pk).is_active


def test_erasure_is_blocked_by_upcoming_sessions(world: dict[str, Any]) -> None:
    upcoming = finished_booking(
        world["client_user"], world["doctor"], hour=12, status=BookingStatus.CONFIRMED
    )
    upcoming.start_at += datetime.timedelta(days=2)
    upcoming.end_at += datetime.timedelta(days=2)
    upcoming.save()
    res = ask(world["client"], "erasure", password=PASSWORD)
    assert res.status_code == 409 and "upcoming" in res.json()["detail"]


def test_erasure_anonymises_now_and_keeps_clinical_records(
    world: dict[str, Any], make_user: Any
) -> None:
    from apps.reviews.models import Review

    booking = world["booking"]
    booking.status = BookingStatus.COMPLETED
    booking.save()
    world["client"].post(
        f"/api/v1/client/bookings/{booking.id}/review/",
        {"rating": 5, "text": "Dr Meera helped me with my anxiety"},
        format="json",
    )
    res = ask(world["client"], "erasure", password=PASSWORD)
    assert res.status_code == 201, res.content

    user = User.objects.get(pk=world["client_user"].pk)
    assert not user.is_active and user.deleted_at is not None
    assert user.full_name == "Deleted user" and user.email == "" and user.phone == ""
    assert user.date_of_birth is None and not user.has_usable_password()
    # Their email and phone are free to sign up again.
    assert User.objects.get_by_identifier("asha@example.test") is None
    make_user(Role.CLIENT, email="asha@example.test")
    # Logged out everywhere.
    assert world["client"].get("/api/v1/client/bookings/").status_code == 403
    # The review keeps its rating but loses its words.
    r = Review.objects.get(booking=booking)
    assert r.rating == 5 and r.text == ""
    # Clinical records stay (legal retention), readable by the doctor, unlinked from identity.
    assert ClinicalNote.objects.count() == 1 and ChatMessage.objects.count() == 1
    notes = world["doctor_api"].get(f"/api/v1/doctor/bookings/{booking.id}/notes/").json()
    assert notes[0]["body"] == NOTE
    log = AuditLog.objects.get(action="data_request.erasure")
    assert "asha" not in json.dumps(log.metadata)


def test_retention_purge_crypto_shreds_clinical_records(world: dict[str, Any], clock: Any) -> None:
    from apps.privacy import tasks

    ask(world["client"], "erasure", password=PASSWORD)
    days = settings.CLINICAL_RETENTION_DAYS
    clock(at(slot_day(), 12) + datetime.timedelta(days=days - 1))
    assert tasks.purge_expired_clinical_records.delay().get() == 0
    assert ClinicalNote.objects.count() == 1
    clock(at(slot_day(), 12) + datetime.timedelta(days=days + 1))
    assert tasks.purge_expired_clinical_records.delay().get() == 1
    assert ClinicalNote.objects.count() == 0 and ChatMessage.objects.count() == 0
    assert CareKey.objects.get().wrapped_dek == ""
    assert AuditLog.objects.filter(action="clinical.purge").exists()


def test_active_clients_are_never_purged(world: dict[str, Any], clock: Any) -> None:
    from apps.privacy import tasks

    clock(at(slot_day(), 12) + datetime.timedelta(days=settings.CLINICAL_RETENTION_DAYS * 2))
    assert tasks.purge_expired_clinical_records.delay().get() == 0
    assert ClinicalNote.objects.count() == 1


def test_doctor_erasure_removes_them_from_search(world: dict[str, Any], as_role: Any) -> None:
    res = ask(world["doctor_api"], "erasure", password=PASSWORD)
    assert res.status_code == 201, res.content
    searcher, _ = as_role(Role.CLIENT)
    found = searcher.post("/api/v1/doctors/search/", {"languages": ["en"]}, format="json").json()
    assert found["results"] == []
    assert searcher.get(f"/api/v1/doctors/{world['doctor'].id}/").status_code == 404


def test_purge_job_is_scheduled_daily() -> None:
    tasks = {v["task"]: v["schedule"] for v in settings.CELERY_BEAT_SCHEDULE.values()}
    assert tasks["apps.privacy.tasks.purge_expired_clinical_records"] == 24 * 60 * 60
