"""Create one demo client, one approved demo doctor and one demo admin, for checking the
whole flow on a TEST server.

    python manage.py create_demo_accounts --domain demo.example.in [--razorpay-account acc_...]

Refuses to run unless MINDCARE_ALLOW_DEMO_ACCOUNTS=true. Passwords are random and printed
once, here only (never logged). The doctor and admin set up their authenticator app on
first sign-in, as real users do. Re-running skips accounts that already exist.
"""

from __future__ import annotations

import datetime
import secrets
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import ConsentRecord, Role, User
from apps.accounts.serializers import PRIVACY_VERSION, TERMS_VERSION
from apps.audit.services import audit
from apps.catalog.models import Language, Specialty
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.scheduling.models import AvailabilityRule

ACCOUNTS: list[dict[str, Any]] = [
    {
        "role": Role.CLIENT,
        "local": "demo.client",
        "phone": "9000000801",
        "full_name": "Demo Client",
        "display_name": "Demo",
    },
    {
        "role": Role.DOCTOR,
        "local": "demo.doctor",
        "phone": "9000000802",
        "full_name": "Dr. Demo Doctor",
        "display_name": "",
    },
    {
        "role": Role.ADMIN,
        "local": "demo.admin",
        "phone": "9000000803",
        "full_name": "Demo Admin",
        "display_name": "",
    },
]


class Command(BaseCommand):
    help = "Create demo client, doctor and admin accounts (test servers only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--domain", required=True, help="Email domain, e.g. demo.example.in")
        parser.add_argument(
            "--razorpay-account",
            default="",
            help="The doctor's Razorpay TEST linked account (acc_...), so bookings can be paid.",
        )
        parser.add_argument(
            "--remove",
            action="store_true",
            help="Switch the demo accounts off: no sign-in, demo doctor hidden from the site.",
        )

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.MINDCARE_ALLOW_DEMO_ACCOUNTS:
            raise CommandError(
                "Demo accounts are switched off. Set MINDCARE_ALLOW_DEMO_ACCOUNTS=true, on a "
                "test server only, to use this command."
            )
        domain = opts["domain"].strip().lstrip("@")
        if opts["remove"]:
            self._remove(domain)
            return
        created: list[tuple[str, str, str]] = []
        with transaction.atomic():
            for spec in ACCOUNTS:
                email = f"{spec['local']}@{domain}"
                if User.objects.get_by_identifier(email):
                    self.stdout.write(f"{spec['role']}: {email} already exists, skipped")
                    continue
                password = secrets.token_urlsafe(12)
                user = User.objects.create_user(
                    email=email,
                    phone=spec["phone"],
                    password=password,
                    role=spec["role"],
                    full_name=spec["full_name"],
                    display_name=spec["display_name"],
                    date_of_birth=datetime.date(1990, 1, 1),
                    sex="female",
                )
                user.email_verified_at = timezone.now()
                user.save(update_fields=["email_verified_at"])
                ConsentRecord.objects.bulk_create(
                    [
                        ConsentRecord(
                            user=user, consent_type="terms", policy_version=TERMS_VERSION
                        ),
                        ConsentRecord(
                            user=user, consent_type="privacy", policy_version=PRIVACY_VERSION
                        ),
                    ]
                )
                if spec["role"] == Role.DOCTOR:
                    self._doctor(user, opts["razorpay_account"])
                audit("account.demo_create", target=user, metadata={"role": spec["role"]})
                created.append((spec["role"], email, password))

        if created:
            self.stdout.write(self.style.WARNING("\nDemo accounts (shown once, save them now):"))
            for role, email, password in created:
                self.stdout.write(f"  {role:7} {email:40} {password}")
            self.stdout.write(
                "\nThe doctor and admin set up an authenticator app on first sign-in.\n"
                "Delete these accounts before launch (see docs/DEPLOY.md)."
            )

    def _remove(self, domain: str) -> None:
        """Bookings keep their history, so accounts are switched off, not deleted."""
        for spec in ACCOUNTS:
            user = User.objects.get_by_identifier(f"{spec['local']}@{domain}")
            if user is None:
                continue
            with transaction.atomic():
                user.is_active = False
                user.set_unusable_password()
                user.save(update_fields=["is_active", "password"])
                DoctorProfile.objects.filter(user=user).update(
                    verification_status=VerificationStatus.SUSPENDED
                )
                audit("account.demo_remove", target=user, metadata={"role": spec["role"]})
            self.stdout.write(f"{spec['role']}: {user.email} switched off")

    def _doctor(self, user: User, razorpay_account: str) -> None:
        profile = DoctorProfile.objects.create(
            user=user,
            practitioner_type="psychologist",
            gender="female",
            qualification="M.Phil Clinical Psychology (demo)",
            bio="A demo profile for checking the booking flow. Not a real doctor.",
            registration_body="rci",
            registration_number="DEMO-0001",
            fee_video_paise=59900,
            fee_chat_paise=39900,
            razorpay_account_id=razorpay_account,
            verification_status=VerificationStatus.APPROVED,
            submitted_at=timezone.now(),
            verified_at=timezone.now(),
        )
        profile.languages.set(Language.objects.filter(code__in=["en", "hi"]))
        profile.specialties.set(Specialty.objects.filter(is_active=True)[:2])
        for weekday in range(6):  # Monday to Saturday
            AvailabilityRule.objects.create(
                doctor=profile,
                weekday=weekday,
                start_time=datetime.time(10),
                end_time=datetime.time(18),
                offers_video=True,
                offers_chat=True,
            )
        if not razorpay_account:
            self.stdout.write(
                self.style.WARNING(
                    "No --razorpay-account given: the demo doctor is listed but can't take "
                    "bookings until an admin adds a Razorpay test linked account."
                )
            )
