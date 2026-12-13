"""load_showcase_data: sample doctors for demos, clearly fake, switched off by default."""

from __future__ import annotations

import io
from typing import Any

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.doctors.models import DoctorProfile, VerificationStatus

pytestmark = pytest.mark.django_db
SEARCH = "/api/v1/doctors/search/"


def run(**kwargs: Any) -> str:
    out = io.StringIO()
    call_command("load_showcase_data", no_photos=True, stdout=out, **kwargs)
    return out.getvalue()


def test_refused_unless_explicitly_allowed(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = False
    with pytest.raises(CommandError, match="switched off"):
        run()
    assert not DoctorProfile.objects.exists()


def test_loads_eight_sample_doctors_with_reviews(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    found = APIClient().post(SEARCH, {"sort": "rating"}, format="json").json()["results"]
    assert len(found) == 8
    assert sum(d["review_count"] for d in found) == 45
    # Clearly fake: SAMPLE- registration numbers, unusable logins, .invalid emails.
    for p in DoctorProfile.objects.all():
        assert p.registration_number in ("",) or p.registration_number.startswith("SAMPLE-")
        assert not p.user.has_usable_password()
        assert p.user.email.endswith("@showcase.mindcare.invalid")


def test_running_twice_does_not_duplicate(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    assert "already loaded" in run()
    assert DoctorProfile.objects.count() == 8


def test_remove_takes_everything_off_the_site(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    run()
    run(remove=True)
    assert APIClient().post(SEARCH, {}, format="json").json()["results"] == []
    assert not User.objects.filter(is_active=True).exists()
    assert set(DoctorProfile.objects.values_list("verification_status", flat=True)) == {
        VerificationStatus.SUSPENDED
    }


def test_sample_doctors_take_bookings_only_with_demo_payments(settings: Any) -> None:
    settings.MINDCARE_ALLOW_DEMO_ACCOUNTS = True
    settings.MINDCARE_DEMO_PAYMENTS = False
    run()
    assert not DoctorProfile.objects.exclude(razorpay_account_id="").exists()
    # Already loaded: switching demo payments on and re-running opens bookings.
    settings.MINDCARE_DEMO_PAYMENTS = True
    assert "take demo bookings" in run()
    found = APIClient().post(SEARCH, {}, format="json").json()["results"]
    assert len(found) == 8 and all(d["accepts_bookings"] for d in found)
