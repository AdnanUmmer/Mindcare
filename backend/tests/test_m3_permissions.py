"""Milestone 3 permission matrix: availability, client profile, search."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from apps.accounts.models import Role

from .test_permissions import ADMIN, CLIENT, DOCTOR, call

pytestmark = pytest.mark.django_db

R = uuid.uuid4()

ENDPOINTS: list[tuple[str, str, set[str]]] = [
    ("get", "/api/v1/doctor/availability/rules/", {DOCTOR}),
    ("post", "/api/v1/doctor/availability/rules/", {DOCTOR}),
    ("patch", f"/api/v1/doctor/availability/rules/{R}/", {DOCTOR}),
    ("delete", f"/api/v1/doctor/availability/rules/{R}/", {DOCTOR}),
    ("get", "/api/v1/doctor/availability/exceptions/", {DOCTOR}),
    ("post", "/api/v1/doctor/availability/exceptions/", {DOCTOR}),
    ("delete", f"/api/v1/doctor/availability/exceptions/{R}/", {DOCTOR}),
    ("get", "/api/v1/client/profile/", {CLIENT}),
    ("patch", "/api/v1/client/profile/", {CLIENT}),
    ("get", "/api/v1/client/language-alerts/", {CLIENT}),
    ("post", "/api/v1/client/language-alerts/", {CLIENT}),
    ("delete", f"/api/v1/client/language-alerts/{R}/", {CLIENT}),
    ("post", "/api/v1/doctors/search/", {CLIENT}),
    ("get", f"/api/v1/doctors/{R}/", {CLIENT}),
    ("get", f"/api/v1/doctors/{R}/slots/", {CLIENT}),
    ("get", f"/api/v1/doctors/{R}/photo/", {CLIENT}),
]


@pytest.mark.parametrize("method,url,allowed", ENDPOINTS)
def test_anonymous_is_denied(api: Any, method: str, url: str, allowed: set[str]) -> None:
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
def test_doctor_without_mfa_is_denied(
    as_role: Any, method: str, url: str, allowed: set[str]
) -> None:
    client, _ = as_role(Role.DOCTOR, verified=False)
    assert call(client, method, url).status_code == 403
