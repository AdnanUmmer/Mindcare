from __future__ import annotations

import datetime
from typing import Any

import pytest
from axes.models import AccessAttempt
from django.utils import timezone
from django_otp.plugins.otp_static.models import StaticDevice
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.accounts.models import ConsentRecord, Role, User
from apps.audit.models import AuditLog
from apps.doctors.models import DoctorProfile, VerificationStatus

from .conftest import PASSWORD, totp_token

pytestmark = pytest.mark.django_db


def client_payload(**overrides: Any) -> dict[str, Any]:
    data = {
        "email": "Asha@Example.test",
        "phone": "98765 43210",
        "password": PASSWORD,
        "full_name": "Asha Rao",
        "display_name": "Asha",
        "date_of_birth": "1995-05-17",
        "sex": "female",
        "accept_terms": True,
        "accept_privacy": True,
    }
    data.update(overrides)
    return data


def doctor_payload(**overrides: Any) -> dict[str, Any]:
    data = client_payload(email="dr.meera@example.test", phone="+91 91234 56789")
    data.pop("date_of_birth")
    data.pop("display_name")
    data["full_name"] = "Dr Meera Nair"
    data["practitioner_type"] = "psychologist"
    data.update(overrides)
    return data


# --- Registration -----------------------------------------------------------


def test_client_registration_creates_client_and_consents(api: APIClient) -> None:
    res = api.post("/api/v1/auth/register/client/", client_payload(), format="json")
    assert res.status_code == 201, res.content
    user = User.objects.get()
    assert user.role == Role.CLIENT
    assert user.email == "asha@example.test"
    assert user.phone == "+919876543210"
    assert set(ConsentRecord.objects.values_list("consent_type", flat=True)) == {"terms", "privacy"}
    # Registered clients are signed in and can use the app straight away.
    assert api.get("/api/v1/client/profile/").status_code == 200


def test_registration_response_has_no_password_or_hash(api: APIClient) -> None:
    res = api.post("/api/v1/auth/register/client/", client_payload(), format="json")
    body = res.content.decode()
    assert PASSWORD not in body and "argon2" not in body


def test_registration_requires_consent(api: APIClient) -> None:
    res = api.post(
        "/api/v1/auth/register/client/", client_payload(accept_privacy=False), format="json"
    )
    assert res.status_code == 400
    assert not User.objects.exists()


def test_under_18_registration_is_blocked_until_guardian_flow_exists(api: APIClient) -> None:
    dob = (timezone.localdate() - datetime.timedelta(days=17 * 365)).isoformat()
    res = api.post(
        "/api/v1/auth/register/client/", client_payload(date_of_birth=dob), format="json"
    )
    assert res.status_code == 400
    assert not User.objects.exists()


@pytest.mark.parametrize(
    "field,value",
    [("email", "ASHA@example.test"), ("phone", "+919876543210")],
)
def test_duplicate_email_or_phone_rejected(api: APIClient, field: str, value: str) -> None:
    api.post("/api/v1/auth/register/client/", client_payload(), format="json")
    other = client_payload(email="other@example.test", phone="9123400000")
    other[field] = value
    res = APIClient().post("/api/v1/auth/register/client/", other, format="json")
    assert res.status_code == 400
    assert User.objects.count() == 1


@pytest.mark.parametrize("phone", ["12345", "5876543210", "+1 415 555 0100"])
def test_non_indian_mobile_rejected(api: APIClient, phone: str) -> None:
    res = api.post("/api/v1/auth/register/client/", client_payload(phone=phone), format="json")
    assert res.status_code == 400


def test_weak_password_rejected(api: APIClient) -> None:
    res = api.post(
        "/api/v1/auth/register/client/", client_payload(password="password1"), format="json"
    )
    assert res.status_code == 400


def test_role_cannot_be_chosen_by_client(api: APIClient) -> None:
    res = api.post("/api/v1/auth/register/client/", client_payload(role="admin"), format="json")
    assert res.status_code == 201
    assert User.objects.get().role == Role.CLIENT


def test_doctor_registration_creates_draft_profile_and_requires_mfa(api: APIClient) -> None:
    res = api.post("/api/v1/auth/register/doctor/", doctor_payload(), format="json")
    assert res.status_code == 201, res.content
    user = User.objects.get()
    assert user.role == Role.DOCTOR
    assert DoctorProfile.objects.get(user=user).verification_status == VerificationStatus.DRAFT
    assert res.json()["mfa_required"] is True
    # Logged in, but nothing beyond MFA setup works yet.
    assert api.get("/api/v1/doctor/profile/").status_code == 403


def test_there_is_no_public_admin_registration(api: APIClient) -> None:
    assert api.post("/api/v1/auth/register/admin/", {}, format="json").status_code == 404


# --- Login ------------------------------------------------------------------


@pytest.mark.parametrize("identifier", ["user@example.test", "USER@example.test", "09812345670"])
def test_login_with_email_or_phone(api: APIClient, make_user: Any, identifier: str) -> None:
    make_user(Role.CLIENT, email="user@example.test", phone="9812345670")
    res = api.post(
        "/api/v1/auth/login/", {"identifier": identifier, "password": PASSWORD}, format="json"
    )
    assert res.status_code == 200, res.content
    assert res.json()["mfa_required"] is False


def test_wrong_password_gives_generic_error(api: APIClient, make_user: Any) -> None:
    make_user(Role.CLIENT, email="user@example.test")
    wrong = api.post(
        "/api/v1/auth/login/",
        {"identifier": "user@example.test", "password": "nope-nope-nope"},
        format="json",
    )
    unknown = api.post(
        "/api/v1/auth/login/",
        {"identifier": "nobody@example.test", "password": "nope-nope-nope"},
        format="json",
    )
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()


def test_lockout_after_repeated_failures_and_no_plaintext_stored(
    api: APIClient, make_user: Any
) -> None:
    make_user(Role.CLIENT, email="user@example.test")
    for _ in range(5):
        api.post(
            "/api/v1/auth/login/",
            {"identifier": "user@example.test", "password": "wrong-wrong-wrong"},
            format="json",
        )
    res = api.post(
        "/api/v1/auth/login/",
        {"identifier": "user@example.test", "password": PASSWORD},
        format="json",
    )
    assert res.status_code == 429
    attempt = AccessAttempt.objects.get()
    assert "user@example.test" not in (attempt.username or "")
    assert "example.test" not in str(attempt.get_data) + str(attempt.post_data)


def test_suspended_account_cannot_log_in(api: APIClient, make_user: Any) -> None:
    user = make_user(Role.CLIENT, email="user@example.test")
    user.is_active = False
    user.save()
    res = api.post(
        "/api/v1/auth/login/",
        {"identifier": "user@example.test", "password": PASSWORD},
        format="json",
    )
    assert res.status_code == 400


def test_login_rotates_session(api: APIClient, make_user: Any) -> None:
    make_user(Role.CLIENT, email="user@example.test")
    api.get("/api/v1/auth/csrf/")
    before = api.cookies.get("sessionid")
    api.post(
        "/api/v1/auth/login/",
        {"identifier": "user@example.test", "password": PASSWORD},
        format="json",
    )
    after = api.cookies.get("sessionid")
    assert after is not None and (before is None or before.value != after.value)


def test_login_enforces_csrf(make_user: Any) -> None:
    make_user(Role.CLIENT, email="user@example.test")
    client = APIClient(enforce_csrf_checks=True)
    res = client.post(
        "/api/v1/auth/login/",
        {"identifier": "user@example.test", "password": PASSWORD},
        format="json",
    )
    assert res.status_code == 403


def test_logout(as_role: Any) -> None:
    client, _ = as_role(Role.CLIENT)
    assert client.post("/api/v1/auth/logout/").status_code == 204
    assert client.get("/api/v1/auth/me/").status_code == 403


# --- MFA --------------------------------------------------------------------


def _password_login(api: APIClient, identifier: str) -> Any:
    return api.post(
        "/api/v1/auth/login/", {"identifier": identifier, "password": PASSWORD}, format="json"
    )


def test_doctor_full_mfa_enrolment_flow(api: APIClient, make_user: Any) -> None:
    make_user(Role.DOCTOR, email="doc@example.test", mfa=False)
    res = _password_login(api, "doc@example.test")
    assert res.json() == {"mfa_required": True, "mfa_enrolled": False, "mfa_verified": False}

    setup = api.post("/api/v1/auth/mfa/totp/setup/")
    assert setup.status_code == 201
    assert setup.json()["otpauth_url"].startswith("otpauth://totp/")
    device = TOTPDevice.objects.get(confirmed=False)

    ok = api.post("/api/v1/auth/mfa/totp/confirm/", {"token": totp_token(device)}, format="json")
    assert ok.status_code == 200
    codes = ok.json()["backup_codes"]
    assert len(codes) == 10
    assert api.get("/api/v1/doctor/profile/").status_code == 200
    assert AuditLog.objects.filter(action="mfa.enrol").count() == 1


def test_confirm_rejects_wrong_code_and_throttles(api: APIClient, make_user: Any) -> None:
    make_user(Role.DOCTOR, email="doc@example.test", mfa=False)
    _password_login(api, "doc@example.test")
    api.post("/api/v1/auth/mfa/totp/setup/")
    device = TOTPDevice.objects.get(confirmed=False)
    bad = api.post("/api/v1/auth/mfa/totp/confirm/", {"token": "000000"}, format="json")
    assert bad.status_code == 400
    # Straight after a failure, even the right code is refused (brute-force throttle).
    again = api.post("/api/v1/auth/mfa/totp/confirm/", {"token": totp_token(device)}, format="json")
    assert again.status_code == 400
    assert not TOTPDevice.objects.filter(confirmed=True).exists()


def test_mfa_verify_with_totp(api: APIClient, make_user: Any) -> None:
    user = make_user(Role.ADMIN, email="admin@example.test")
    res = _password_login(api, "admin@example.test")
    assert res.json() == {"mfa_required": True, "mfa_enrolled": True, "mfa_verified": False}
    assert api.get("/api/v1/admin/doctors/").status_code == 403

    device = TOTPDevice.objects.get(user=user)
    ok = api.post("/api/v1/auth/mfa/verify/", {"token": totp_token(device)}, format="json")
    assert ok.status_code == 200
    assert api.get("/api/v1/admin/doctors/").status_code == 200


def test_mfa_verify_with_backup_code_is_single_use(api: APIClient, make_user: Any) -> None:
    user = make_user(Role.DOCTOR, email="doc@example.test")
    static = StaticDevice.objects.create(user=user, name="backup", confirmed=True)
    static.token_set.create(token="abcd1234")

    _password_login(api, "doc@example.test")
    assert (
        api.post("/api/v1/auth/mfa/verify/", {"token": "abcd1234"}, format="json").status_code
        == 200
    )

    other = APIClient()
    _password_login(other, "doc@example.test")
    assert (
        other.post("/api/v1/auth/mfa/verify/", {"token": "abcd1234"}, format="json").status_code
        == 400
    )


def test_wrong_mfa_token_rejected(api: APIClient, make_user: Any) -> None:
    make_user(Role.DOCTOR, email="doc@example.test")
    _password_login(api, "doc@example.test")
    res = api.post("/api/v1/auth/mfa/verify/", {"token": "123456"}, format="json")
    assert res.status_code == 400
    assert api.get("/api/v1/doctor/profile/").status_code == 403


def test_password_alone_cannot_enrol_a_new_device(api: APIClient, make_user: Any) -> None:
    """Someone with a stolen password must not be able to replace the victim's authenticator."""
    make_user(Role.DOCTOR, email="doc@example.test")
    _password_login(api, "doc@example.test")
    assert api.post("/api/v1/auth/mfa/totp/setup/").status_code == 403


def test_me_returns_only_own_details(as_role: Any) -> None:
    client, user = as_role(Role.CLIENT, email="me@example.test")
    body = client.get("/api/v1/auth/me/").json()
    assert body["id"] == str(user.id)
    assert body["email"] == "me@example.test"
    assert body["role"] == "client"
    assert "password" not in body
