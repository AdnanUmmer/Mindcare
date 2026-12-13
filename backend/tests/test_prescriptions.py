"""Prescriptions (decision of 2026-12-13).

Only someone with the legal right to prescribe can: a verified, active psychiatrist with a
medical registration, a registration certificate and a signature on file, who is this
session's doctor, during or shortly after a session that took place, for a client whose
age and sex are recorded. Controlled medicines are refused, List A needs video, List B
needs a follow-up. Admins can never read prescriptions; clients read their own.
"""

from __future__ import annotations

import base64
import datetime
import json
from typing import Any

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import BlockedMedicine, CancellationRule, PlatformSettings
from apps.clinical.models import Prescription
from apps.doctors import services as doctor_services
from apps.doctors.models import DoctorProfile, VerificationStatus

from .conftest import PDF_BYTES, login

pytestmark = pytest.mark.django_db

# A real 1x1 PNG, so the PDF can embed the signature.
SIGNATURE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)
PATIENT = "Asha Verma"


def rx(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "diagnosis": "Generalised anxiety disorder",
        "medicines": [
            {
                "name": "Escitalopram",
                "strength": "10 mg",
                "dose": "1 tablet",
                "frequency": "once daily after breakfast",
                "duration": "4 weeks",
                "instructions": "",
                "category": "A",
            }
        ],
        "advice": "Sleep hygiene; review in 4 weeks.",
        "follow_up": "4 weeks",
        "confirm_generic_and_not_controlled": True,
    }
    body.update(overrides)
    return body


def make_prescriber(
    make_user: Any,
    *,
    practitioner_type: str = "psychiatrist",
    body: str = "nmc",
    number: str = "NMC-12345",
    signature: bool = True,
    certificate: bool = True,
    status: str = VerificationStatus.APPROVED,
) -> DoctorProfile:
    user = make_user(Role.DOCTOR, practitioner_type=practitioner_type, full_name="Dr. Kavya Iyer")
    p = user.doctor_profile
    p.qualification = "MD Psychiatry"
    p.registration_body = body
    p.registration_number = number
    p.fee_video_paise = 99900
    p.fee_chat_paise = 59900
    p.save()
    if certificate:
        doctor_services.store_document(p, "registration_certificate", PDF_BYTES)
    if signature and practitioner_type == "psychiatrist":
        doctor_services.store_document(p, "signature", SIGNATURE_PNG)
    DoctorProfile.objects.filter(pk=p.pk).update(verification_status=status)
    p.refresh_from_db()
    return p


def make_booking(
    client: User,
    doctor: DoctorProfile,
    *,
    start_in: datetime.timedelta = -datetime.timedelta(minutes=30),
    status: str = BookingStatus.CONFIRMED,
    session_type: str = "video",
) -> Booking:
    start = timezone.now() + start_in
    return Booking.objects.create(
        client=client,
        doctor=doctor,
        session_type=session_type,
        start_at=start,
        end_at=start + datetime.timedelta(minutes=50),
        status=status,
        fee_paise=99900,
        commission_bps=1500,
        charge_paise=99900 if status == BookingStatus.COMPLETED else None,
        platform_settings=PlatformSettings.current(),
        cancellation_rule=CancellationRule.current(),
    )


@pytest.fixture
def world(make_user: Any) -> dict[str, Any]:
    doctor = make_prescriber(make_user)
    client = make_user(
        Role.CLIENT, full_name=PATIENT, sex="female", date_of_birth=datetime.date(1995, 6, 1)
    )
    booking = make_booking(client, doctor)
    return {
        "doctor": doctor,
        "doctor_api": login(APIClient(), doctor.user),
        "client": client,
        "client_api": login(APIClient(), client),
        "booking": booking,
        "url": f"/api/v1/doctor/bookings/{booking.id}/prescriptions/",
    }


# --- The happy path ------------------------------------------------------------------------


def test_eligible_psychiatrist_prescribes_and_it_is_encrypted(world: dict[str, Any]) -> None:
    state = world["doctor_api"].get(world["url"]).json()
    assert state["eligible"] is True and state["problems"] == []
    res = world["doctor_api"].post(world["url"], rx(), format="json")
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["patient"] == {"name": PATIENT, "age": body["patient"]["age"], "sex": "female"}
    assert 30 <= body["patient"]["age"] <= 32
    assert body["prescriber"]["registration_number"] == "NMC-12345"
    assert body["consult_kind"] == "first"
    # Nothing clinical or identifying is stored in the clear.
    with connection.cursor() as cur:
        cur.execute("SELECT body FROM clinical_prescription")
        (stored,) = cur.fetchone()
    for secret in (PATIENT, "Escitalopram", "anxiety"):
        assert secret not in stored
    # The audit trail has IDs and a count, never content.
    log = AuditLog.objects.get(action="prescription.create")
    assert log.metadata == {"count": 1}
    assert "Escitalopram" not in json.dumps(log.metadata)


def test_client_reads_and_downloads_their_prescription(world: dict[str, Any]) -> None:
    created = world["doctor_api"].post(world["url"], rx(), format="json").json()
    mine = world["client_api"].get(f"/api/v1/client/bookings/{world['booking'].id}/prescriptions/")
    assert mine.status_code == 200 and [p["id"] for p in mine.json()] == [created["id"]]
    for api in (world["client_api"], world["doctor_api"]):
        pdf = api.get(f"/api/v1/prescriptions/{created['id']}/pdf/")
        assert pdf.status_code == 200
        assert pdf["Content-Type"] == "application/pdf"
        assert pdf["Cache-Control"] == "no-store"
        assert pdf.content.startswith(b"%PDF")
        assert PATIENT not in pdf["Content-Disposition"]


# --- Who may prescribe ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs, problem",
    [
        ({"practitioner_type": "psychologist", "body": "rci"}, "Only psychiatrists"),
        ({"practitioner_type": "counsellor", "body": "", "number": ""}, "Only psychiatrists"),
        ({"body": "rci"}, "National Medical Commission"),
        ({"number": ""}, "National Medical Commission"),
        ({"signature": False}, "signature"),
        ({"certificate": False}, "registration certificate"),
        ({"status": VerificationStatus.SUSPENDED}, "verified and active"),
        ({"status": VerificationStatus.SUBMITTED}, "verified and active"),
    ],
)
def test_only_a_fully_qualified_psychiatrist_may_prescribe(
    make_user: Any, kwargs: dict[str, Any], problem: str
) -> None:
    doctor = make_prescriber(make_user, **kwargs)
    client = make_user(Role.CLIENT)
    booking = make_booking(client, doctor)
    api = login(APIClient(), doctor.user)
    url = f"/api/v1/doctor/bookings/{booking.id}/prescriptions/"
    state = api.get(url).json()
    assert state["eligible"] is False
    assert any(problem in p for p in state["problems"]), state["problems"]
    res = api.post(url, rx(), format="json")
    assert res.status_code == 400
    assert not Prescription.objects.exists()


def test_another_doctor_cannot_see_or_prescribe(world: dict[str, Any], make_user: Any) -> None:
    other = make_prescriber(make_user)
    api = login(APIClient(), other.user)
    assert api.get(world["url"]).status_code == 404
    assert api.post(world["url"], rx(), format="json").status_code == 404


def test_admin_can_never_read_or_write(world: dict[str, Any], as_role: Any) -> None:
    created = world["doctor_api"].post(world["url"], rx(), format="json").json()
    admin, _ = as_role(Role.ADMIN)
    assert admin.get(world["url"]).status_code == 403
    assert admin.get(f"/api/v1/prescriptions/{created['id']}/pdf/").status_code == 403
    booking_page = admin.get(f"/api/v1/admin/bookings/{world['booking'].id}/").content
    assert b"Escitalopram" not in booking_page


def test_clients_only_see_their_own(world: dict[str, Any], as_role: Any) -> None:
    created = world["doctor_api"].post(world["url"], rx(), format="json").json()
    stranger, _ = as_role(Role.CLIENT)
    assert (
        stranger.get(f"/api/v1/client/bookings/{world['booking'].id}/prescriptions/").status_code
        == 404
    )
    assert stranger.get(f"/api/v1/prescriptions/{created['id']}/pdf/").status_code == 404
    # A client can't write one.
    assert world["client_api"].post(world["url"], rx(), format="json").status_code == 403


@pytest.mark.parametrize(
    "start_in, status, problem",
    [
        (datetime.timedelta(hours=2), BookingStatus.CONFIRMED, "once the session has started"),
        (-datetime.timedelta(hours=80), BookingStatus.COMPLETED, "up to 72 hours"),
        (-datetime.timedelta(minutes=30), BookingStatus.CANCELLED_DOCTOR, "took place"),
        (-datetime.timedelta(minutes=30), BookingStatus.NO_SHOW_CLIENT, "took place"),
    ],
)
def test_only_during_or_just_after_a_real_session(
    make_user: Any, start_in: datetime.timedelta, status: str, problem: str
) -> None:
    doctor = make_prescriber(make_user)
    booking = make_booking(make_user(Role.CLIENT), doctor, start_in=start_in, status=status)
    api = login(APIClient(), doctor.user)
    res = api.post(f"/api/v1/doctor/bookings/{booking.id}/prescriptions/", rx(), format="json")
    assert res.status_code == 400 and problem in res.json()["detail"]


def test_client_must_have_age_and_sex_on_record(make_user: Any) -> None:
    doctor = make_prescriber(make_user)
    client = make_user(Role.CLIENT, sex="")
    booking = make_booking(client, doctor)
    api = login(APIClient(), doctor.user)
    state = api.get(f"/api/v1/doctor/bookings/{booking.id}/prescriptions/").json()
    assert any("date of birth and sex" in p for p in state["problems"])


# --- What may be prescribed -------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Alprazolam", "tab. ALPRAZOLAM 0.25mg", "clonazepam"])
def test_controlled_medicines_are_refused(world: dict[str, Any], name: str) -> None:
    medicine = {**rx()["medicines"][0], "name": name, "category": "O"}
    res = world["doctor_api"].post(world["url"], rx(medicines=[medicine]), format="json")
    assert (
        res.status_code == 400 and "can't be prescribed by teleconsultation" in res.json()["detail"]
    )


def test_admin_can_extend_the_blocked_list(world: dict[str, Any], as_role: Any) -> None:
    admin, _ = as_role(Role.ADMIN)
    res = admin.post(
        "/api/v1/admin/blocked-medicines/",
        {"name": " Zolpidem ", "reason": "Policy"},
        format="json",
    )
    assert res.status_code == 201 and res.json()["name"] == "zolpidem"
    medicine = {**rx()["medicines"][0], "name": "Zolpidem", "category": "O"}
    assert (
        world["doctor_api"].post(world["url"], rx(medicines=[medicine]), format="json").status_code
        == 400
    )
    assert world["doctor_api"].get("/api/v1/admin/blocked-medicines/").status_code == 403
    item = BlockedMedicine.objects.get(name="zolpidem")
    assert admin.delete(f"/api/v1/admin/blocked-medicines/{item.id}/").status_code == 204
    assert AuditLog.objects.filter(action="catalog.blocked_medicine.delete").exists()


def test_list_a_needs_video(make_user: Any) -> None:
    doctor = make_prescriber(make_user)
    booking = make_booking(make_user(Role.CLIENT), doctor, session_type="chat")
    api = login(APIClient(), doctor.user)
    url = f"/api/v1/doctor/bookings/{booking.id}/prescriptions/"
    res = api.post(url, rx(), format="json")
    assert res.status_code == 400 and "video" in res.json()["detail"]
    over_the_counter = {**rx()["medicines"][0], "name": "Paracetamol", "category": "O"}
    assert api.post(url, rx(medicines=[over_the_counter]), format="json").status_code == 201


def test_list_b_only_in_a_follow_up(world: dict[str, Any]) -> None:
    add_on = {**rx()["medicines"][0], "name": "Propranolol", "category": "B"}
    first = world["doctor_api"].post(world["url"], rx(medicines=[add_on]), format="json")
    assert first.status_code == 400 and "follow-up" in first.json()["detail"]
    # After a completed earlier session, the same medicine is allowed.
    make_booking(
        world["client"],
        world["doctor"],
        start_in=-datetime.timedelta(days=30),
        status=BookingStatus.COMPLETED,
    )
    again = world["doctor_api"].post(world["url"], rx(medicines=[add_on]), format="json")
    assert again.status_code == 201 and again.json()["consult_kind"] == "follow_up"


def test_doctor_must_confirm_generic_names_and_no_controlled_drugs(world: dict[str, Any]) -> None:
    res = world["doctor_api"].post(
        world["url"], rx(confirm_generic_and_not_controlled=False), format="json"
    )
    assert res.status_code == 400 and "generic name" in res.json()["detail"]


# --- Corrections, export, signatures, booking ---------------------------------------------------


def test_corrections_replace_once_and_never_edit(world: dict[str, Any]) -> None:
    first = world["doctor_api"].post(world["url"], rx(), format="json").json()
    fixed = world["doctor_api"].post(
        world["url"], rx(supersedes=first["id"], diagnosis="Panic disorder"), format="json"
    )
    assert fixed.status_code == 201 and fixed.json()["supersedes"] == first["id"]
    listed = {p["id"]: p for p in world["doctor_api"].get(world["url"]).json()["results"]}
    assert listed[first["id"]]["superseded"] is True
    twice = world["doctor_api"].post(world["url"], rx(supersedes=first["id"]), format="json")
    assert twice.status_code == 400
    assert Prescription.objects.count() == 2


def test_client_data_copy_includes_prescriptions(world: dict[str, Any]) -> None:
    from apps.clinical.services import export_for_client

    world["doctor_api"].post(world["url"], rx(), format="json")
    exported = export_for_client(world["client"])["prescriptions"]
    assert [m["name"] for m in exported[0]["medicines"]] == ["Escitalopram"]


def test_only_psychiatrists_can_upload_a_signature(make_user: Any) -> None:
    psychologist = make_user(Role.DOCTOR, practitioner_type="psychologist")
    with pytest.raises(doctor_services.UploadError):
        doctor_services.store_document(psychologist.doctor_profile, "signature", SIGNATURE_PNG)
    # An approved psychiatrist can add or replace one (it isn't a verified credential).
    doctor = make_prescriber(make_user, signature=False)
    doctor_services.store_document(doctor, "signature", SIGNATURE_PNG)
    assert doctor.documents.filter(doc_type="signature", is_current=True).exists()


def test_booking_needs_age_and_sex(make_user: Any) -> None:
    from apps.bookings import services as bookings

    client = make_user(Role.CLIENT, sex="")
    with pytest.raises(bookings.BookingError, match="date of birth and sex"):
        bookings.create_booking(
            client=client,
            doctor_id=make_prescriber(make_user).pk,
            session_type="video",
            start_at=timezone.now() + datetime.timedelta(days=8),
        )


def test_sign_up_requires_sex_and_account_can_change_it(api: APIClient) -> None:
    from .test_auth import client_payload

    payload = client_payload()
    payload.pop("sex", None)
    assert api.post("/api/v1/auth/register/client/", payload, format="json").status_code == 400
    ok = api.post("/api/v1/auth/register/client/", {**payload, "sex": "male"}, format="json")
    assert ok.status_code == 201 and ok.json()["sex"] == "male"
    res = api.patch("/api/v1/auth/account/", {"sex": "other"}, format="json")
    assert res.status_code == 200 and res.json()["sex"] == "other"
    young = timezone.localdate().replace(year=timezone.localdate().year - 15)
    res = api.patch("/api/v1/auth/account/", {"date_of_birth": young.isoformat()}, format="json")
    assert res.status_code == 400
