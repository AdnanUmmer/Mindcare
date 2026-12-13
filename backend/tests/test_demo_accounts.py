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
    assert len(re.findall("already exists, kept", second)) == 3


def test_demo_doctor_can_prescribe_and_take_demo_bookings(settings: Any) -> None:
    import datetime

    from django.utils import timezone

    from apps.bookings.models import Booking, BookingStatus
    from apps.catalog.models import CancellationRule, PlatformSettings
    from apps.clinical.prescriptions import prescriber_problems

    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    settings.MINDCARE_DEMO_PAYMENTS = True
    run()
    users = {u.role: u for u in User.objects.all()}
    doctor = users[Role.DOCTOR].doctor_profile
    assert doctor.practitioner_type == "psychiatrist" and doctor.razorpay_account_id
    start = timezone.now() - datetime.timedelta(minutes=5)
    booking = Booking.objects.create(
        client=users[Role.CLIENT],
        doctor=doctor,
        session_type="video",
        start_at=start,
        end_at=start + datetime.timedelta(minutes=50),
        status=BookingStatus.CONFIRMED,
        fee_paise=59900,
        commission_bps=1500,
        platform_settings=PlatformSettings.current(),
        cancellation_rule=CancellationRule.current(),
    )
    assert prescriber_problems(booking) == []


def test_reset_passwords_and_upgrade_existing_accounts(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    client = User.objects.get(role=Role.CLIENT)
    client.sex = ""
    client.save(update_fields=["sex"])
    output = run(reset_passwords=True)
    assert User.objects.count() == 3
    for user in User.objects.all():
        line = next(line for line in output.splitlines() if user.email in line)
        assert user.check_password(line.split()[-1])
    client.refresh_from_db()
    assert client.sex == "female"


def test_demo_history_fills_every_dashboard_once(settings: Any) -> None:
    from apps.bookings.models import Booking, BookingStatus
    from apps.clinical.models import ClinicalNote
    from apps.payments.models import RouteTransfer

    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    settings.MINDCARE_DEMO_PAYMENTS = True
    assert "3 past sessions" in run()
    users = {u.role: u for u in User.objects.all()}
    statuses = sorted(Booking.objects.values_list("status", flat=True))
    assert statuses.count(BookingStatus.COMPLETED) == 3
    assert statuses.count(BookingStatus.CONFIRMED) == 2
    assert ClinicalNote.objects.count() == 1
    assert RouteTransfer.objects.filter(on_hold=True).count() == 2

    api = APIClient()
    api.force_authenticate(users[Role.CLIENT])
    mine = api.get("/api/v1/client/bookings/").json()
    assert len(mine) == 5 and any(b["review"] for b in mine)

    from django_otp.plugins.otp_totp.models import TOTPDevice

    from .conftest import login

    TOTPDevice.objects.create(user=users[Role.DOCTOR], name="demo", confirmed=True)
    api = login(APIClient(), users[Role.DOCTOR])
    assert len(api.get("/api/v1/doctor/bookings/").json()) == 5
    assert api.get("/api/v1/doctor/payouts/").json()["on_hold_paise"] > 0
    assert len(api.get("/api/v1/doctor/reviews/").json()) == 1

    # Running again (e.g. to reset passwords) adds nothing more.
    assert "past sessions" not in run(reset_passwords=True)
    assert Booking.objects.count() == 5


def test_no_demo_history_without_demo_payments(settings: Any) -> None:
    from apps.bookings.models import Booking

    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    settings.MINDCARE_DEMO_PAYMENTS = False
    run(razorpay_account="acc_TEST0000000001")
    assert not Booking.objects.exists()
