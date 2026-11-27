from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.catalog.models import Language
from apps.doctors.models import (
    DoctorDocument,
    DoctorProfile,
    DoctorVerificationEvent,
    VerificationStatus,
)

from .conftest import JPEG_BYTES, PDF_BYTES, PNG_BYTES

pytestmark = pytest.mark.django_db

PROFILE = "/api/v1/doctor/profile/"
SUBMIT = "/api/v1/doctor/profile/submit/"
DOCS = "/api/v1/doctor/documents/"


def upload(
    client: APIClient, doc_type: str, content: bytes = PDF_BYTES, name: str = "f.pdf"
) -> Any:
    return client.post(
        DOCS,
        {"doc_type": doc_type, "file": SimpleUploadedFile(name, content)},
        format="multipart",
    )


def complete_profile(client: APIClient, **overrides: Any) -> None:
    data = {
        "gender": "female",
        "qualification": "M.Phil Clinical Psychology",
        "bio": "I work with anxiety and stress.",
        "registration_number": "A12345",
        "registration_body": "rci",
        "languages": ["en", "ml"],
        "fee_video_paise": 79900,
        "fee_chat_paise": None,
    }
    data.update(overrides)
    res = client.patch(PROFILE, data, format="json")
    assert res.status_code == 200, res.content
    for doc_type in ("degree", "registration_certificate", "government_id"):
        assert upload(client, doc_type).status_code == 201
    assert upload(client, "photo", PNG_BYTES, "p.png").status_code == 201


@pytest.fixture
def doctor(as_role: Any) -> tuple[APIClient, Any]:
    return as_role(Role.DOCTOR)


@pytest.fixture
def admin(as_role: Any) -> APIClient:
    client, _ = as_role(Role.ADMIN)
    return client


@pytest.fixture
def submitted(doctor: tuple[APIClient, Any]) -> tuple[APIClient, DoctorProfile]:
    client, user = doctor
    complete_profile(client)
    assert client.post(SUBMIT).status_code == 200
    return client, DoctorProfile.objects.get(user=user)


# --- Doctor's own profile -----------------------------------------------------


def test_doctor_sees_own_profile(doctor: tuple[APIClient, Any]) -> None:
    client, user = doctor
    body = client.get(PROFILE).json()
    assert body["id"] == str(user.doctor_profile.id)
    assert body["verification_status"] == "draft"


def test_fee_outside_floor_or_ceiling_rejected(doctor: tuple[APIClient, Any]) -> None:
    client, _ = doctor
    assert client.patch(PROFILE, {"fee_video_paise": 1000}, format="json").status_code == 400
    assert client.patch(PROFILE, {"fee_video_paise": 999999}, format="json").status_code == 400
    assert client.patch(PROFILE, {"fee_chat_paise": 39900}, format="json").status_code == 200


def test_inactive_language_rejected(doctor: tuple[APIClient, Any]) -> None:
    client, _ = doctor
    Language.objects.filter(code="ur").update(is_active=False)
    assert client.patch(PROFILE, {"languages": ["ur"]}, format="json").status_code == 400


def test_doctor_cannot_set_own_status_or_commission(doctor: tuple[APIClient, Any]) -> None:
    client, user = doctor
    client.patch(
        PROFILE,
        {"verification_status": "approved", "commission_bps_override": 0},
        format="json",
    )
    profile = DoctorProfile.objects.get(user=user)
    assert profile.verification_status == VerificationStatus.DRAFT
    assert profile.commission_bps_override is None


# --- Documents ----------------------------------------------------------------


def test_upload_is_encrypted_at_rest(doctor: tuple[APIClient, Any], settings: Any) -> None:
    client, _ = doctor
    assert upload(client, "degree").status_code == 201
    doc = DoctorDocument.objects.get()
    raw = (settings.PRIVATE_MEDIA_ROOT / f"{doc.storage_name}.bin").read_bytes()
    assert PDF_BYTES not in raw
    assert doc.content_type == "application/pdf"


def test_upload_rejects_disguised_or_oversized_files(
    doctor: tuple[APIClient, Any], settings: Any
) -> None:
    client, _ = doctor
    assert upload(client, "degree", b"MZ\x90\x00 not a pdf", "evil.pdf").status_code == 400
    assert upload(client, "photo", PDF_BYTES, "p.png").status_code == 400  # photo must be image
    settings.DOCUMENT_MAX_BYTES = 10
    assert upload(client, "degree").status_code == 400


def test_reupload_supersedes_previous_document(doctor: tuple[APIClient, Any]) -> None:
    client, _ = doctor
    upload(client, "degree")
    upload(client, "degree", JPEG_BYTES, "d.jpg")
    assert DoctorDocument.objects.filter(doc_type="degree", is_current=True).count() == 1
    assert len(client.get(DOCS).json()) == 1


def test_doctor_cannot_delete_another_doctors_document(as_role: Any) -> None:
    a, _ = as_role(Role.DOCTOR)
    b, _ = as_role(Role.DOCTOR)
    upload(a, "degree")
    doc = DoctorDocument.objects.get()
    assert b.delete(f"{DOCS}{doc.id}/").status_code == 404
    assert b.get(DOCS).json() == []
    assert DoctorDocument.objects.filter(pk=doc.pk, is_current=True).exists()


def test_doctor_documents_response_has_no_storage_path(doctor: tuple[APIClient, Any]) -> None:
    client, _ = doctor
    upload(client, "degree")
    item = client.get(DOCS).json()[0]
    assert "storage_name" not in item


# --- Submission -----------------------------------------------------------------


def test_submit_lists_missing_items(doctor: tuple[APIClient, Any]) -> None:
    client, _ = doctor
    res = client.post(SUBMIT)
    assert res.status_code == 400
    missing = res.json()["missing"]
    for item in ("qualification", "registration_number", "languages", "fee", "degree", "photo"):
        assert item in missing


def test_counsellor_can_submit_without_registration(as_role: Any) -> None:
    client, _ = as_role(Role.DOCTOR, practitioner_type="counsellor")
    client.patch(
        PROFILE,
        {
            "qualification": "MA Counselling Psychology",
            "languages": ["hi"],
            "fee_chat_paise": 39900,
        },
        format="json",
    )
    for doc_type in ("degree", "government_id"):
        upload(client, doc_type)
    upload(client, "photo", PNG_BYTES, "p.png")
    res = client.post(SUBMIT)
    assert res.status_code == 200, res.content


def test_psychiatrist_must_use_medical_council(as_role: Any) -> None:
    client, _ = as_role(Role.DOCTOR, practitioner_type="psychiatrist")
    assert client.patch(PROFILE, {"registration_body": "rci"}, format="json").status_code == 400
    assert (
        client.patch(PROFILE, {"registration_body": "state_council"}, format="json").status_code
        == 400
    ), "state council needs a state"
    assert (
        client.patch(
            PROFILE,
            {"registration_body": "state_council", "registration_state": "Kerala"},
            format="json",
        ).status_code
        == 200
    )


def test_submitted_profile_is_locked(submitted: tuple[APIClient, DoctorProfile]) -> None:
    client, profile = submitted
    assert profile.verification_status == VerificationStatus.SUBMITTED
    assert client.patch(PROFILE, {"bio": "changed"}, format="json").status_code == 409
    assert upload(client, "degree").status_code == 409


# --- Admin verification queue -----------------------------------------------------


def test_admin_queue_lists_submitted_without_contact_details(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    _, profile = submitted
    res = admin.get("/api/v1/admin/doctors/?status=submitted")
    assert res.status_code == 200
    items = res.json()
    assert [i["id"] for i in items] == [str(profile.id)]
    text = res.content.decode()
    assert profile.user.email not in text and profile.user.phone not in text
    assert "email" not in items[0] and "phone" not in items[0]


def test_admin_detail_has_documents_and_register_link(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    _, profile = submitted
    body = admin.get(f"/api/v1/admin/doctors/{profile.id}/").json()
    assert body["register_lookup_url"].startswith("https://")
    assert {d["doc_type"] for d in body["documents"]} == {
        "degree",
        "registration_certificate",
        "government_id",
        "photo",
    }
    assert AuditLog.objects.filter(action="doctor_profile.view", target_id=str(profile.id)).exists()


def test_admin_downloads_decrypted_document_and_it_is_audited(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    _, profile = submitted
    doc = profile.documents.get(doc_type="degree")
    res = admin.get(f"/api/v1/admin/doctors/{profile.id}/documents/{doc.id}/file/")
    assert res.status_code == 200
    assert b"".join(res.streaming_content if res.streaming else [res.content]) == PDF_BYTES
    assert res["Cache-Control"].startswith("no-store")
    assert "attachment" in res["Content-Disposition"]
    assert AuditLog.objects.filter(action="doctor_document.view", target_id=str(doc.id)).exists()


def test_admin_cannot_fetch_document_through_wrong_doctor(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient, as_role: Any
) -> None:
    _, profile = submitted
    _, other = as_role(Role.DOCTOR)
    doc = profile.documents.get(doc_type="degree")
    url = f"/api/v1/admin/doctors/{other.doctor_profile.id}/documents/{doc.id}/file/"
    assert admin.get(url).status_code == 404


def test_approve(submitted: tuple[APIClient, DoctorProfile], admin: APIClient) -> None:
    client, profile = submitted
    res = admin.post(f"/api/v1/admin/doctors/{profile.id}/approve/", {}, format="json")
    assert res.status_code == 200
    profile.refresh_from_db()
    assert profile.verification_status == VerificationStatus.APPROVED
    assert profile.verified_by is not None and profile.verified_at is not None
    event = DoctorVerificationEvent.objects.get(action="approve")
    assert (event.from_status, event.to_status) == ("submitted", "approved")
    log = AuditLog.objects.get(action="doctor.approve")
    assert log.metadata == {"from_status": "submitted", "to_status": "approved"}


@pytest.mark.parametrize("action", ["reject", "request-reupload"])
def test_reject_and_reupload_need_reason(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient, action: str
) -> None:
    _, profile = submitted
    url = f"/api/v1/admin/doctors/{profile.id}/{action}/"
    assert admin.post(url, {}, format="json").status_code == 400
    assert admin.post(url, {"reason": "Degree scan unreadable"}, format="json").status_code == 200


def test_reupload_flow_lets_doctor_fix_and_resubmit(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    client, profile = submitted
    admin.post(
        f"/api/v1/admin/doctors/{profile.id}/request-reupload/",
        {"reason": "Degree scan unreadable"},
        format="json",
    )
    body = client.get(PROFILE).json()
    assert body["verification_status"] == "reupload_requested"
    assert body["events"][0]["reason"] == "Degree scan unreadable"
    assert upload(client, "degree").status_code == 201
    assert client.post(SUBMIT).status_code == 200


def test_rejected_is_final(submitted: tuple[APIClient, DoctorProfile], admin: APIClient) -> None:
    client, profile = submitted
    admin.post(f"/api/v1/admin/doctors/{profile.id}/reject/", {"reason": "No"}, format="json")
    assert client.post(SUBMIT).status_code == 409
    assert admin.post(f"/api/v1/admin/doctors/{profile.id}/approve/").status_code == 409


def test_cannot_approve_a_draft(doctor: tuple[APIClient, Any], admin: APIClient) -> None:
    _, user = doctor
    res = admin.post(f"/api/v1/admin/doctors/{user.doctor_profile.id}/approve/")
    assert res.status_code == 409


def test_suspend_and_reinstate(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    client, profile = submitted
    base = f"/api/v1/admin/doctors/{profile.id}"
    admin.post(f"{base}/approve/")
    assert admin.post(f"{base}/suspend/", {}, format="json").status_code == 400
    assert (
        admin.post(f"{base}/suspend/", {"reason": "Complaint review"}, format="json").status_code
        == 200
    )
    profile.refresh_from_db()
    assert profile.verification_status == VerificationStatus.SUSPENDED
    # A suspended doctor can't edit their profile.
    assert client.patch(PROFILE, {"bio": "x"}, format="json").status_code == 409
    assert admin.post(f"{base}/reinstate/").status_code == 200
    profile.refresh_from_db()
    assert profile.verification_status == VerificationStatus.APPROVED


def test_approved_doctor_can_edit_bio_and_fees_but_not_credentials(
    submitted: tuple[APIClient, DoctorProfile], admin: APIClient
) -> None:
    client, profile = submitted
    admin.post(f"/api/v1/admin/doctors/{profile.id}/approve/")
    assert client.patch(PROFILE, {"bio": "Updated bio"}, format="json").status_code == 200
    assert client.patch(PROFILE, {"fee_video_paise": 99900}, format="json").status_code == 200
    res = client.patch(PROFILE, {"registration_number": "Z999"}, format="json")
    assert res.status_code == 400
    profile.refresh_from_db()
    assert profile.registration_number == "A12345"
