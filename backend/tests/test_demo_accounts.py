"""create_demo_accounts: test servers only, never on by default."""

from __future__ import annotations

import io
import re
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.doctors.models import VerificationStatus

pytestmark = pytest.mark.django_db


def run(**kwargs: Any) -> str:
    out = io.StringIO()
    call_command("create_demo_accounts", domain="demo.test", stdout=out, **kwargs)
    return out.getvalue()


def test_refused_unless_explicitly_allowed(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = False
    with pytest.raises(CommandError, match="switched off"):
        run()
    assert not User.objects.exists()


def test_creates_a_client_an_approved_bookable_doctor_and_an_admin(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    output = run(razorpay_account="acc_TEST0000000001")
    users = {u.role: u for u in User.objects.all()}
    assert set(users) == {Role.CLIENT, Role.DOCTOR, Role.ADMIN}
    doctor = users[Role.DOCTOR].doctor_profile
    assert doctor.verification_status == VerificationStatus.APPROVED
    assert doctor.razorpay_account_id == "acc_TEST0000000001"
    assert doctor.availability_rules.count() == 6
    # The doctor shows up in the public directory.
    found = APIClient().post("/api/v1/doctors/search/", {}, format="json").json()["results"]
    assert [d["id"] for d in found] == [str(doctor.id)]
    # Each password is printed once and works.
    for role, user in users.items():
        line = next(line for line in output.splitlines() if user.email in line)
        password = line.split()[-1]
        assert user.check_password(password), role
        assert user.email_verified_at is not None
    # Doctor and admin still have to set up MFA themselves.
    assert not users[Role.DOCTOR].has_confirmed_mfa and users[Role.DOCTOR].requires_mfa


def test_remove_switches_them_off_and_hides_the_doctor(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    run(remove=True)
    assert not User.objects.filter(is_active=True).exists()
    assert all(not u.has_usable_password() for u in User.objects.all())
    found = APIClient().post("/api/v1/doctors/search/", {}, format="json").json()["results"]
    assert found == []


def test_running_twice_skips_existing_accounts(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    second = run()
    assert User.objects.count() == 3
    assert len(re.findall("already exists, skipped", second)) == 3
