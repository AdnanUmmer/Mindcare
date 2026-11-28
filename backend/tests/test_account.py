"""Account self-service: forgot/reset/change password, email verification, editing names.

What must hold:
- Forgot-password never reveals whether an account exists.
- Reset links work once, can't be forged, never sign you in, and never skip MFA.
- Changing a password signs out every other device.
- Emails carry a link only: no name, nothing about health. Addresses and links are
  never logged or audited.
- Only clients edit their own names; doctors' names are verified credentials.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog

from .conftest import PASSWORD, login

pytestmark = pytest.mark.django_db

NEW_PASSWORD = "a calm new passphrase 42"


def links(message: Any) -> list[str]:
    return re.findall(r"https://mindcare\.test/\S+", message.body)


def reset_params(message: Any) -> dict[str, str]:
    (link,) = [u for u in links(message) if "/reset-password?" in u]
    uid = re.search(r"uid=([^&\s]+)", link).group(1)  # type: ignore[union-attr]
    token = re.search(r"token=([^&\s]+)", link).group(1)  # type: ignore[union-attr]
    return {"uid": uid, "token": token}


def forgot(api: APIClient, identifier: str, capture: Any) -> Any:
    with capture(execute=True):
        return api.post("/api/v1/auth/password/forgot/", {"identifier": identifier}, format="json")


# --- Forgot and reset password ---------------------------------------------------------


def test_forgot_password_gives_the_same_answer_for_unknown_accounts(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    make_user(Role.CLIENT, email="asha@example.test")
    known = forgot(api, "asha@example.test", django_capture_on_commit_callbacks)
    unknown = forgot(api, "nobody@example.test", django_capture_on_commit_callbacks)
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert [m.to for m in mail.outbox] == [["asha@example.test"]]


def test_reset_email_has_a_link_and_nothing_personal(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any, caplog: Any
) -> None:
    user = make_user(Role.CLIENT, email="asha@example.test", full_name="Asha Verma")
    caplog.set_level(logging.DEBUG)
    forgot(api, "asha@example.test", django_capture_on_commit_callbacks)
    (message,) = mail.outbox
    assert "Asha" not in message.body and "Asha" not in message.subject
    assert "14416" in message.body  # crisis line
    assert reset_params(message)
    # Neither the address nor the link ends up in logs or the audit trail.
    log = AuditLog.objects.get(action="account.password_reset_request")
    assert log.target_id == str(user.id) and log.metadata == {}
    assert "asha@example.test" not in caplog.text and "token=" not in caplog.text


def test_reset_link_sets_a_new_password_once_and_does_not_sign_in(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    make_user(Role.CLIENT, email="asha@example.test")
    forgot(api, "asha@example.test", django_capture_on_commit_callbacks)
    params = reset_params(mail.outbox[0])
    url = "/api/v1/auth/password/reset/"
    with django_capture_on_commit_callbacks(execute=True):
        res = api.post(url, {**params, "new_password": NEW_PASSWORD}, format="json")
    assert res.status_code == 200, res.content
    assert api.get("/api/v1/auth/me/").status_code == 403  # not signed in by the reset
    assert "changed" in mail.outbox[-1].subject  # a heads-up goes to the owner
    # The link works once.
    again = api.post(url, {**params, "new_password": "another passphrase 77"}, format="json")
    assert again.status_code == 400
    # Old password out, new one in.
    old = api.post(
        "/api/v1/auth/login/",
        {"identifier": "asha@example.test", "password": PASSWORD},
        format="json",
    )
    assert old.status_code == 400
    new = api.post(
        "/api/v1/auth/login/",
        {"identifier": "asha@example.test", "password": NEW_PASSWORD},
        format="json",
    )
    assert new.status_code == 200


def test_forged_or_mismatched_reset_links_are_refused(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    make_user(Role.CLIENT, email="asha@example.test")
    other = make_user(Role.CLIENT, email="ravi@example.test")
    forgot(api, "asha@example.test", django_capture_on_commit_callbacks)
    params = reset_params(mail.outbox[0])
    url = "/api/v1/auth/password/reset/"
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    wrong_user = {**params, "uid": urlsafe_base64_encode(force_bytes(other.pk))}
    for body in (
        {**params, "token": params["token"][:-2] + "xx"},
        wrong_user,
        {**params, "uid": "not-base64!"},
    ):
        assert (
            api.post(url, {**body, "new_password": NEW_PASSWORD}, format="json").status_code == 400
        )
    assert other.check_password(PASSWORD)


def test_weak_new_password_is_refused_and_the_link_still_works(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    make_user(Role.CLIENT, email="asha@example.test")
    forgot(api, "asha@example.test", django_capture_on_commit_callbacks)
    params = reset_params(mail.outbox[0])
    url = "/api/v1/auth/password/reset/"
    weak = api.post(url, {**params, "new_password": "12345678"}, format="json")
    assert weak.status_code == 400 and "new_password" in weak.json()
    assert api.post(url, {**params, "new_password": NEW_PASSWORD}, format="json").status_code == 200


def test_erased_accounts_get_no_reset_email(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user = make_user(Role.CLIENT, email="asha@example.test")
    User.objects.filter(pk=user.pk).update(deleted_at=timezone.now())
    assert forgot(api, "asha@example.test", django_capture_on_commit_callbacks).status_code == 200
    assert mail.outbox == []


def test_a_doctor_still_needs_mfa_after_a_reset(
    api: APIClient, make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    make_user(Role.DOCTOR, email="dr@example.test")
    forgot(api, "dr@example.test", django_capture_on_commit_callbacks)
    params = reset_params(mail.outbox[0])
    api.post(
        "/api/v1/auth/password/reset/", {**params, "new_password": NEW_PASSWORD}, format="json"
    )
    res = api.post(
        "/api/v1/auth/login/",
        {"identifier": "dr@example.test", "password": NEW_PASSWORD},
        format="json",
    )
    assert res.json()["mfa_required"] is True and res.json()["mfa_verified"] is False
    assert api.get("/api/v1/doctor/profile/").status_code == 403


# --- Change password ---------------------------------------------------------------------


def test_change_password_needs_the_current_one_and_signs_out_other_devices(
    make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    user = make_user(Role.CLIENT, email="asha@example.test")
    here = APIClient()
    here.post(
        "/api/v1/auth/login/",
        {"identifier": "asha@example.test", "password": PASSWORD},
        format="json",
    )
    elsewhere = APIClient()
    elsewhere.post(
        "/api/v1/auth/login/",
        {"identifier": "asha@example.test", "password": PASSWORD},
        format="json",
    )
    url = "/api/v1/auth/password/change/"
    wrong = here.post(
        url, {"current_password": "nope", "new_password": NEW_PASSWORD}, format="json"
    )
    assert wrong.status_code == 400 and "current_password" in wrong.json()
    with django_capture_on_commit_callbacks(execute=True):
        ok = here.post(
            url, {"current_password": PASSWORD, "new_password": NEW_PASSWORD}, format="json"
        )
    assert ok.status_code == 200
    assert here.get("/api/v1/auth/me/").status_code == 200  # this device stays signed in
    assert elsewhere.get("/api/v1/auth/me/").status_code == 403  # others are signed out
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert [m.subject for m in mail.outbox] == ["Your MindCare password was changed"]
    assert AuditLog.objects.filter(
        action="account.password_change", target_id=str(user.id)
    ).exists()


def test_change_password_needs_mfa_for_doctors(as_role: Any) -> None:
    client, _ = as_role(Role.DOCTOR, verified=False)
    res = client.post(
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert res.status_code == 403


# --- Email verification ------------------------------------------------------------------


def test_signing_up_sends_a_verification_link_that_confirms_the_email(
    api: APIClient, django_capture_on_commit_callbacks: Any
) -> None:
    from .test_auth import client_payload

    with django_capture_on_commit_callbacks(execute=True):
        res = api.post("/api/v1/auth/register/client/", client_payload(), format="json")
    assert res.json()["email_verified"] is False
    (message,) = mail.outbox
    (link,) = [u for u in links(message) if "/verify-email?" in u]
    token = link.split("token=", 1)[1]
    visitor = APIClient()  # the link may be opened on another device, signed out
    assert (
        visitor.post("/api/v1/auth/email/verify/", {"token": token}, format="json").status_code
        == 200
    )
    assert api.get("/api/v1/auth/me/").json()["email_verified"] is True
    assert (
        visitor.post(
            "/api/v1/auth/email/verify/", {"token": token + "x"}, format="json"
        ).status_code
        == 400
    )


def test_a_verification_link_for_an_old_email_stops_working(
    make_user: Any, django_capture_on_commit_callbacks: Any
) -> None:
    from apps.accounts.account_views import verification_token

    user = make_user(Role.CLIENT, email="old@example.test")
    token = verification_token(user)
    user.set_email("new@example.test")
    user.save()
    res = APIClient().post("/api/v1/auth/email/verify/", {"token": token}, format="json")
    assert res.status_code == 400


def test_resend_verification(as_role: Any, django_capture_on_commit_callbacks: Any) -> None:
    client, user = as_role(Role.CLIENT)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post("/api/v1/auth/email/verify/send/").status_code == 200
    assert [m.to for m in mail.outbox] == [[user.email]]
    User.objects.filter(pk=user.pk).update(email_verified_at=timezone.now())
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post("/api/v1/auth/email/verify/send/").status_code == 200
    assert mail.outbox == []  # already confirmed: nothing sent


# --- Editing your own name ---------------------------------------------------------------


def test_client_edits_their_names_and_it_is_audited_without_content(as_role: Any) -> None:
    client, user = as_role(Role.CLIENT)
    res = client.patch(
        "/api/v1/auth/account/", {"display_name": "Ashu", "full_name": "Asha V"}, format="json"
    )
    assert res.status_code == 200 and res.json()["display_name"] == "Ashu"
    log = AuditLog.objects.get(action="account.update")
    assert sorted(log.metadata["fields_changed"]) == ["display_name", "full_name"]
    assert "Ashu" not in json.dumps(log.metadata)
    blank = client.patch("/api/v1/auth/account/", {"full_name": "  "}, format="json")
    assert blank.status_code == 400


def test_blank_display_name_means_the_full_name_as_at_sign_up(as_role: Any) -> None:
    client, user = as_role(Role.CLIENT, full_name="Asha Verma", display_name="Ashu")
    res = client.patch("/api/v1/auth/account/", {"display_name": "  "}, format="json")
    assert res.json()["display_name"] == "Asha Verma"


@pytest.mark.parametrize("role", [Role.DOCTOR, Role.ADMIN])
def test_only_clients_edit_names_here(as_role: Any, role: str) -> None:
    client, _ = as_role(role)
    res = client.patch("/api/v1/auth/account/", {"full_name": "Someone Else"}, format="json")
    assert res.status_code == 403


def test_signed_out_visitors_cannot_change_accounts() -> None:
    visitor = APIClient()
    assert visitor.patch("/api/v1/auth/account/", {}, format="json").status_code == 403
    assert visitor.post("/api/v1/auth/password/change/", {}, format="json").status_code == 403
    assert visitor.post("/api/v1/auth/email/verify/send/").status_code == 403


def test_contact_details_cannot_be_changed_here(as_role: Any) -> None:
    client, user = as_role(Role.CLIENT)
    client.patch(
        "/api/v1/auth/account/", {"email": "x@example.test", "phone": "9999999999"}, format="json"
    )
    user.refresh_from_db()
    assert user.email != "x@example.test"


def test_login_helper_still_works(make_user: Any) -> None:
    # Guard against the account endpoints changing how sessions are built.
    user = make_user(Role.CLIENT)
    assert login(APIClient(), user).get("/api/v1/auth/me/").status_code == 200
