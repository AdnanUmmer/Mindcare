"""Permission matrix for the bookings and payments endpoints (written before the feature)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from apps.accounts.models import Role

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .test_permissions import ADMIN, CLIENT, DOCTOR, call

pytestmark = pytest.mark.django_db
R = uuid.uuid4()

ENDPOINTS: list[tuple[str, str, set[str]]] = [
    ("get", "/api/v1/client/bookings/", {CLIENT}),
    ("post", "/api/v1/client/bookings/", {CLIENT}),
    ("get", f"/api/v1/client/bookings/{R}/", {CLIENT}),
    ("post", f"/api/v1/client/bookings/{R}/pay/", {CLIENT}),
    ("get", f"/api/v1/client/bookings/{R}/cancel-quote/", {CLIENT}),
    ("post", f"/api/v1/client/bookings/{R}/cancel/", {CLIENT}),
    ("get", "/api/v1/doctor/bookings/", {DOCTOR}),
    ("post", f"/api/v1/doctor/bookings/{R}/cancel/", {DOCTOR}),
    ("post", f"/api/v1/doctor/bookings/{R}/complete/", {DOCTOR}),
    ("post", f"/api/v1/doctor/bookings/{R}/no-show/", {DOCTOR}),
    ("get", "/api/v1/admin/bookings/", {ADMIN}),
    ("get", f"/api/v1/admin/bookings/{R}/", {ADMIN}),
    ("post", f"/api/v1/admin/bookings/{R}/fee-override/", {ADMIN}),
    ("post", f"/api/v1/admin/bookings/{R}/outcome/", {ADMIN}),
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
def test_mfa_pending_doctor_and_admin_denied(
    as_role: Any, method: str, url: str, allowed: set[str]
) -> None:
    for role in (DOCTOR, ADMIN):
        client, _ = as_role(role, verified=False)
        assert call(client, method, url).status_code == 403


def test_webhook_is_public_but_needs_a_valid_signature(api: Any) -> None:
    res = api.post(
        "/api/v1/payments/razorpay/webhook/",
        data=b'{"event":"payment.captured"}',
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE="bad",
        HTTP_X_RAZORPAY_EVENT_ID="evt_1",
    )
    assert res.status_code == 400


def test_clients_only_see_their_own_bookings(
    as_role: Any, bookable_doctor: Any, gateway: Any
) -> None:
    from .booking_fixtures import at, book, slot_day

    doctor = bookable_doctor()
    alice, _ = as_role(Role.CLIENT)
    bob, _ = as_role(Role.CLIENT)
    booking_id = book(alice, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    assert bob.get(f"/api/v1/client/bookings/{booking_id}/").status_code == 404
    assert bob.post(f"/api/v1/client/bookings/{booking_id}/cancel/").status_code == 404
    assert bob.get("/api/v1/client/bookings/").json() == []


def test_doctors_only_act_on_their_own_bookings(
    as_role: Any, bookable_doctor: Any, gateway: Any
) -> None:
    from .booking_fixtures import at, book, pay, slot_day

    doctor = bookable_doctor()
    client, _ = as_role(Role.CLIENT)
    res = book(client, doctor, at(slot_day(), 10))
    pay(client, gateway, res)
    other_doctor, _ = as_role(Role.DOCTOR)
    booking_id = res.json()["booking"]["id"]
    assert (
        other_doctor.post(
            f"/api/v1/doctor/bookings/{booking_id}/cancel/",
            {"reason_code": "unwell"},
            format="json",
        ).status_code
        == 404
    )
    assert other_doctor.get("/api/v1/doctor/bookings/").json() == []
