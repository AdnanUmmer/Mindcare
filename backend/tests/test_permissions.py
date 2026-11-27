"""Permission matrix: every protected endpoint against every kind of caller.

"Allowed" means the request got past authentication and role checks: any
status except 401/403. "Denied" means exactly 403.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role

pytestmark = pytest.mark.django_db

R = uuid.uuid4()  # a random id: allowed callers get 404, denied callers 403

CLIENT, DOCTOR, ADMIN = Role.CLIENT, Role.DOCTOR, Role.ADMIN
ANY = {CLIENT, DOCTOR, ADMIN}

ENDPOINTS: list[tuple[str, str, set[str]]] = [
    ("get", "/api/v1/catalog/languages/", ANY),
    ("get", "/api/v1/catalog/specialties/", ANY),
    ("get", "/api/v1/doctor/profile/", {DOCTOR}),
    ("patch", "/api/v1/doctor/profile/", {DOCTOR}),
    ("post", "/api/v1/doctor/profile/submit/", {DOCTOR}),
    ("get", "/api/v1/doctor/documents/", {DOCTOR}),
    ("post", "/api/v1/doctor/documents/", {DOCTOR}),
    ("delete", f"/api/v1/doctor/documents/{R}/", {DOCTOR}),
    ("get", "/api/v1/admin/doctors/", {ADMIN}),
    ("get", f"/api/v1/admin/doctors/{R}/", {ADMIN}),
    ("get", f"/api/v1/admin/doctors/{R}/documents/{R}/file/", {ADMIN}),
    ("post", f"/api/v1/admin/doctors/{R}/approve/", {ADMIN}),
    ("post", f"/api/v1/admin/doctors/{R}/reject/", {ADMIN}),
    ("post", f"/api/v1/admin/doctors/{R}/request-reupload/", {ADMIN}),
    ("post", f"/api/v1/admin/doctors/{R}/suspend/", {ADMIN}),
    ("post", f"/api/v1/admin/doctors/{R}/reinstate/", {ADMIN}),
]


def call(client: APIClient, method: str, url: str) -> Any:
    return getattr(client, method)(url, {}, format="json") if method != "get" else client.get(url)


@pytest.mark.parametrize("method,url,allowed", ENDPOINTS)
def test_anonymous_is_denied(api: APIClient, method: str, url: str, allowed: set[str]) -> None:
    assert call(api, method, url).status_code == 403


@pytest.mark.parametrize("method,url,allowed", ENDPOINTS)
@pytest.mark.parametrize("role", [CLIENT, DOCTOR, ADMIN])
def test_role_matrix(as_role: Any, role: str, method: str, url: str, allowed: set[str]) -> None:
    client, _ = as_role(role)
    status = call(client, method, url).status_code
    if role in allowed:
        assert status not in (401, 403), f"{role} should reach {method.upper()} {url}"
    else:
        assert status == 403, f"{role} must not reach {method.upper()} {url}"


@pytest.mark.parametrize("method,url,allowed", ENDPOINTS)
@pytest.mark.parametrize("role", [DOCTOR, ADMIN])
def test_password_without_mfa_is_denied(
    as_role: Any, role: str, method: str, url: str, allowed: set[str]
) -> None:
    """Doctors and admins who passed the password step but not MFA get nothing."""
    client, _ = as_role(role, verified=False)
    assert call(client, method, url).status_code == 403


@pytest.mark.parametrize("role", [DOCTOR, ADMIN])
def test_doctor_and_admin_without_any_device_are_denied(as_role: Any, role: str) -> None:
    client, _ = as_role(role, mfa=False)
    url = "/api/v1/doctor/profile/" if role == DOCTOR else "/api/v1/admin/doctors/"
    assert client.get(url).status_code == 403


def test_client_with_optional_mfa_must_verify(as_role: Any) -> None:
    client, _ = as_role(CLIENT, mfa=True, verified=False)
    assert client.get("/api/v1/catalog/languages/").status_code == 403


def test_client_without_mfa_is_allowed(as_role: Any) -> None:
    client, _ = as_role(CLIENT)
    assert client.get("/api/v1/catalog/languages/").status_code == 200


def test_inactive_user_is_denied(as_role: Any) -> None:
    client, user = as_role(DOCTOR)
    user.is_active = False
    user.save()
    assert client.get("/api/v1/doctor/profile/").status_code == 403


@pytest.mark.parametrize(
    "method,url",
    [("get", "/api/v1/auth/me/"), ("post", "/api/v1/auth/logout/")],
)
def test_pending_mfa_endpoints_need_login(api: APIClient, method: str, url: str) -> None:
    assert call(api, method, url).status_code == 403


def test_django_admin_site_is_not_exposed(api: APIClient) -> None:
    assert api.get("/admin/").status_code == 404
