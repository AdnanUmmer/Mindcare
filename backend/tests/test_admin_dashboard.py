"""Milestone 4: admin settings, catalog, doctor management, client accounts, audit log."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.catalog.models import CancellationRule, Language, PlatformSettings
from apps.doctors.models import VerificationStatus

from .test_permissions import ADMIN, CLIENT, DOCTOR, call

pytestmark = pytest.mark.django_db
R = uuid.uuid4()

ENDPOINTS: list[tuple[str, str]] = [
    ("get", "/api/v1/admin/settings/"),
    ("post", "/api/v1/admin/settings/"),
    ("get", "/api/v1/admin/cancellation-rules/"),
    ("post", "/api/v1/admin/cancellation-rules/"),
    ("get", "/api/v1/admin/languages/"),
    ("post", "/api/v1/admin/languages/"),
    ("patch", "/api/v1/admin/languages/xx/"),
    ("get", "/api/v1/admin/specialties/"),
    ("post", "/api/v1/admin/specialties/"),
    ("patch", "/api/v1/admin/specialties/xx/"),
    ("patch", f"/api/v1/admin/doctors/{R}/practice/"),
    ("post", "/api/v1/admin/clients/search/"),
    ("get", f"/api/v1/admin/clients/{R}/"),
    ("get", "/api/v1/admin/audit-log/"),
]


@pytest.mark.parametrize("method,url", ENDPOINTS)
@pytest.mark.parametrize("role", [None, CLIENT, DOCTOR, ADMIN])
def test_admin_only(api: Any, as_role: Any, role: str | None, method: str, url: str) -> None:
    client = as_role(role)[0] if role else api
    status = call(client, method, url).status_code
    if role == ADMIN:
        assert status not in (401, 403)
    else:
        assert status == 403


@pytest.mark.parametrize("method,url", ENDPOINTS)
def test_admin_without_mfa_is_denied(as_role: Any, method: str, url: str) -> None:
    client, _ = as_role(ADMIN, verified=False)
    assert call(client, method, url).status_code == 403


@pytest.fixture
def admin(as_role: Any) -> Any:
    return as_role(ADMIN)[0]


# --- Platform settings -------------------------------------------------------------


def test_settings_update_creates_new_version(admin: Any) -> None:
    v1 = PlatformSettings.current()
    res = admin.post(
        "/api/v1/admin/settings/",
        {"commission_bps": 1200, "video_fee_floor_paise": 49900},
        format="json",
    )
    assert res.status_code == 201, res.content
    current = PlatformSettings.current()
    assert current.version == v1.version + 1
    assert current.commission_bps == 1200 and current.video_fee_floor_paise == 49900
    assert current.chat_fee_ceiling_paise == v1.chat_fee_ceiling_paise  # carried over
    v1.refresh_from_db()
    assert v1.commission_bps == 1500  # history untouched
    log = AuditLog.objects.get(action="settings.update")
    assert log.metadata == {
        "setting": "platform",
        "version": current.version,
        "fields_changed": ["commission_bps", "video_fee_floor_paise"],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"video_fee_floor_paise": 300000},  # floor above ceiling
        {"video_fee_default_paise": 10000},  # default below floor
        {"commission_bps": 10001},
        {"lead_time_minutes": -5},
    ],
)
def test_invalid_settings_rejected(admin: Any, payload: dict[str, Any]) -> None:
    before = PlatformSettings.objects.count()
    assert admin.post("/api/v1/admin/settings/", payload, format="json").status_code == 400
    assert PlatformSettings.objects.count() == before


def test_session_length_is_not_editable(admin: Any) -> None:
    admin.post("/api/v1/admin/settings/", {"session_minutes": 30}, format="json")
    assert PlatformSettings.current().session_minutes == 50


def test_settings_change_reports_doctors_outside_new_limits(admin: Any, make_user: Any) -> None:
    doc = make_user(Role.DOCTOR).doctor_profile
    doc.fee_video_paise = 45000
    doc.save()
    res = admin.post("/api/v1/admin/settings/", {"video_fee_floor_paise": 49900}, format="json")
    assert res.json()["doctors_outside_limits"] == 1


def test_doctor_fees_validated_against_new_limits(admin: Any, as_role: Any) -> None:
    admin.post("/api/v1/admin/settings/", {"video_fee_ceiling_paise": 100000}, format="json")
    doctor, _ = as_role(DOCTOR)
    assert (
        doctor.patch("/api/v1/doctor/profile/", {"fee_video_paise": 150000}, format="json")
    ).status_code == 400


# --- Cancellation rules ---------------------------------------------------------------


def test_cancellation_rule_versioning(admin: Any) -> None:
    v1 = CancellationRule.current()
    res = admin.post("/api/v1/admin/cancellation-rules/", {"partial_fee_bps": 4000}, format="json")
    assert res.status_code == 201, res.content
    assert CancellationRule.current().partial_fee_bps == 4000
    assert CancellationRule.current().version == v1.version + 1
    assert AuditLog.objects.filter(
        action="settings.update", metadata__setting="cancellation"
    ).exists()


@pytest.mark.parametrize(
    "payload",
    [{"partial_from_hours": 48}, {"late_fee_bps": 12000}, {"no_show_fee_bps": -1}],
)
def test_invalid_cancellation_rule_rejected(admin: Any, payload: dict[str, Any]) -> None:
    res = admin.post("/api/v1/admin/cancellation-rules/", payload, format="json")
    assert res.status_code == 400


# --- Languages and specialties ----------------------------------------------------------


def test_admin_adds_and_deactivates_language(admin: Any, as_role: Any) -> None:
    res = admin.post("/api/v1/admin/languages/", {"code": "te", "name": "Telugu"}, format="json")
    assert res.status_code == 201
    assert (
        admin.post(
            "/api/v1/admin/languages/", {"code": "te", "name": "X"}, format="json"
        ).status_code
        == 400
    )
    client, _ = as_role(CLIENT)
    codes = [lang["code"] for lang in client.get("/api/v1/catalog/languages/").json()]
    assert "te" in codes
    assert (
        admin.patch("/api/v1/admin/languages/te/", {"is_active": False}, format="json").status_code
        == 200
    )
    codes = [lang["code"] for lang in client.get("/api/v1/catalog/languages/").json()]
    assert "te" not in codes
    # Inactive languages still show in the admin list.
    assert any(lang["code"] == "te" for lang in admin.get("/api/v1/admin/languages/").json())
    assert AuditLog.objects.filter(action="catalog.language.update").exists()


def test_admin_manages_specialties(admin: Any) -> None:
    res = admin.post(
        "/api/v1/admin/specialties/", {"slug": "anxiety", "name": "Anxiety"}, format="json"
    )
    assert res.status_code == 201
    assert (
        admin.patch(
            "/api/v1/admin/specialties/anxiety/", {"name": "Anxiety and stress"}, format="json"
        ).status_code
        == 200
    )
    assert (
        admin.patch("/api/v1/admin/specialties/nope/", {"name": "x"}, format="json").status_code
        == 404
    )


# --- Doctor management ---------------------------------------------------------------------


def test_admin_edits_doctor_fees_commission_languages(admin: Any, make_user: Any) -> None:
    doc = make_user(Role.DOCTOR).doctor_profile
    url = f"/api/v1/admin/doctors/{doc.id}/practice/"
    assert admin.patch(url, {"fee_video_paise": 5000}, format="json").status_code == 400
    assert admin.patch(url, {"commission_bps_override": 20000}, format="json").status_code == 400
    res = admin.patch(
        url,
        {"fee_video_paise": 69900, "commission_bps_override": 1000, "languages": ["hi", "en"]},
        format="json",
    )
    assert res.status_code == 200, res.content
    doc.refresh_from_db()
    assert doc.fee_video_paise == 69900 and doc.commission_bps_override == 1000
    assert set(doc.languages.values_list("code", flat=True)) == {"hi", "en"}
    log = AuditLog.objects.get(action="doctor.admin_update")
    assert log.metadata["fields_changed"] == [
        "commission_bps_override",
        "fee_video_paise",
        "languages",
    ]


def test_admin_cannot_change_doctor_credentials_or_status_via_practice(
    admin: Any, make_user: Any
) -> None:
    doc = make_user(Role.DOCTOR).doctor_profile
    admin.patch(
        f"/api/v1/admin/doctors/{doc.id}/practice/",
        {"registration_number": "X1", "verification_status": "approved"},
        format="json",
    )
    doc.refresh_from_db()
    assert doc.registration_number == "" and doc.verification_status == VerificationStatus.DRAFT


# --- Client accounts --------------------------------------------------------------------


@pytest.mark.parametrize("query", ["asha@example.test", "ASHA@example.test", "9876501234"])
def test_admin_finds_client_by_email_or_phone(admin: Any, make_user: Any, query: str) -> None:
    c = make_user(Role.CLIENT, email="asha@example.test", phone="9876501234")
    res = admin.post("/api/v1/admin/clients/search/", {"query": query}, format="json")
    assert res.status_code == 200
    assert [r["id"] for r in res.json()["results"]] == [str(c.id)]


def test_client_search_never_returns_doctors_or_admins(admin: Any, make_user: Any) -> None:
    make_user(Role.DOCTOR, email="doc@example.test")
    res = admin.post("/api/v1/admin/clients/search/", {"query": "doc@example.test"}, format="json")
    assert res.json()["results"] == []


def test_client_search_is_audited_without_the_query(admin: Any, make_user: Any) -> None:
    make_user(Role.CLIENT, email="asha@example.test")
    admin.post("/api/v1/admin/clients/search/", {"query": "asha@example.test"}, format="json")
    log = AuditLog.objects.get(action="client_account.search")
    assert "asha" not in str(log.metadata) and log.metadata == {"count": 1}


def test_client_account_view_is_allow_listed_and_audited(admin: Any, make_user: Any) -> None:
    c = make_user(Role.CLIENT)
    res = admin.get(f"/api/v1/admin/clients/{c.id}/")
    assert res.status_code == 200
    assert set(res.json()) == {
        "id",
        "full_name",
        "display_name",
        "email",
        "phone",
        "is_active",
        "created_at",
        "consents",
        "bookings",
    }
    assert AuditLog.objects.filter(action="client_account.view", target_id=str(c.id)).exists()


def test_admin_client_view_rejects_non_clients(admin: Any, make_user: Any) -> None:
    doc = make_user(Role.DOCTOR)
    assert admin.get(f"/api/v1/admin/clients/{doc.id}/").status_code == 404


# --- Audit log viewer --------------------------------------------------------------------


def test_audit_log_viewer_filters_and_contains_no_personal_data(admin: Any, make_user: Any) -> None:
    c = make_user(Role.CLIENT, email="private@example.test", full_name="Very Private")
    admin.get(f"/api/v1/admin/clients/{c.id}/")
    res = admin.get("/api/v1/admin/audit-log/?action=client_account.view")
    assert res.status_code == 200
    items = res.json()["results"]
    assert len(items) == 1 and items[0]["target_id"] == str(c.id)
    full = admin.get("/api/v1/admin/audit-log/").content.decode()
    assert "private@example.test" not in full and "Very Private" not in full


def test_audit_log_paginates_by_seq(admin: Any, make_user: Any) -> None:
    from apps.audit.services import audit

    for _ in range(5):
        audit("test.event")
    page = admin.get("/api/v1/admin/audit-log/?limit=2").json()
    assert len(page["results"]) == 2
    older = admin.get(f"/api/v1/admin/audit-log/?limit=2&before_seq={page['next_before_seq']}")
    assert all(i["seq"] < page["results"][-1]["seq"] + 1 for i in older.json()["results"])


def test_inactive_language_list_unchanged_for_doctors(as_role: Any) -> None:
    Language.objects.filter(code="ur").update(is_active=False)
    doctor, _ = as_role(DOCTOR)
    codes = [lang["code"] for lang in doctor.get("/api/v1/catalog/languages/").json()]
    assert "ur" not in codes
