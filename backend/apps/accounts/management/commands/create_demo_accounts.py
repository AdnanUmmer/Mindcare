"""Create one demo client, one approved demo doctor and one demo admin, for checking the
whole flow on a TEST server.

    python manage.py create_demo_accounts --domain demo.example.in [--razorpay-account acc_...]

Refuses to run unless MINDCARE_ALLOW_DEMO_ACCOUNTS=true. Passwords are random and printed
once, here only (never logged). --reset-passwords gives existing demo accounts new ones.
The demo doctor is a psychiatrist with a sample registration and signature, so the demo
can show prescriptions too. With MINDCARE_DEMO_PAYMENTS=true it takes demo bookings.
The doctor and admin set up their authenticator app on first sign-in, as real users do.
Re-running keeps existing accounts (and brings them up to date).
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

_SAMPLE_PDF = b"%PDF-1.4\n% MindCare demo registration certificate (not real)\n%%EOF\n"


def _signature_png() -> bytes:
    """A pretend handwritten signature for the demo doctor's prescriptions."""
    import io
    import math

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (420, 140), "white")
    draw = ImageDraw.Draw(img)
    points = [(20 + x, 80 + 28 * math.sin(x / 17) * math.cos(x / 41)) for x in range(0, 380, 3)]
    draw.line(points, fill=(20, 40, 90), width=4)
    draw.line([(60, 110), (330, 104)], fill=(20, 40, 90), width=3)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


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
            "--reset-passwords",
            action="store_true",
            help="Give demo accounts that already exist new random passwords (printed once).",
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
                existing = User.objects.get_by_identifier(email)
                if existing:
                    self._refresh(existing, opts["razorpay_account"])
                    if opts["reset_passwords"]:
                        password = secrets.token_urlsafe(12)
                        existing.set_password(password)
                        existing.save(update_fields=["password"])
                        audit(
                            "account.demo_reset", target=existing, metadata={"role": spec["role"]}
                        )
                        created.append((spec["role"], email, password))
                    else:
                        self.stdout.write(f"{spec['role']}: {email} already exists, kept")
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

    def _refresh(self, user: User, razorpay_account: str) -> None:
        """Bring an existing demo account up to date (age and sex, prescribing, bookings)."""
        if user.role == Role.CLIENT and (not user.sex or not user.date_of_birth):
            user.sex = user.sex or "female"
            user.date_of_birth = user.date_of_birth or datetime.date(1990, 1, 1)
            user.save(update_fields=["sex", "date_of_birth"])
        profile = DoctorProfile.objects.filter(user=user).first()
        if profile is not None and profile.verification_status == VerificationStatus.APPROVED:
            self._prescriber(profile, razorpay_account)

    def _prescriber(self, profile: DoctorProfile, razorpay_account: str) -> None:
        """A psychiatrist with a sample NMC registration, certificate and signature."""
        from apps.doctors import services as doctor_services
        from apps.doctors.models import DocumentType

        profile.practitioner_type = "psychiatrist"
        profile.qualification = "MD Psychiatry (demo)"
        profile.registration_body = "nmc"
        profile.registration_number = "DEMO-0001"
        account = razorpay_account or profile.razorpay_account_id
        if not account and settings.MINDCARE_DEMO_PAYMENTS:
            account = "acc_DEMODOCTOR01"
        profile.razorpay_account_id = account
        profile.save()
        current = set(profile.documents.filter(is_current=True).values_list("doc_type", flat=True))
        missing = {
            DocumentType.REGISTRATION_CERTIFICATE: _SAMPLE_PDF,
            DocumentType.SIGNATURE: _signature_png(),
        }
        missing = {k: v for k, v in missing.items() if k not in current}
        if missing:
            # Documents can only be added before review, so step back for a moment.
            status = profile.verification_status
            DoctorProfile.objects.filter(pk=profile.pk).update(
                verification_status=VerificationStatus.DRAFT
            )
            profile.refresh_from_db()
            for doc_type, content in missing.items():
                doctor_services.store_document(profile, doc_type, content)
            DoctorProfile.objects.filter(pk=profile.pk).update(verification_status=status)

    def _doctor(self, user: User, razorpay_account: str) -> None:
        profile = DoctorProfile.objects.create(
            user=user,
            practitioner_type="psychiatrist",
            gender="female",
            qualification="MD Psychiatry (demo)",
            bio="A demo profile for checking the booking flow. Not a real doctor.",
            registration_body="nmc",
            registration_number="DEMO-0001",
            fee_video_paise=59900,
            fee_chat_paise=39900,
            razorpay_account_id=razorpay_account,
            verification_status=VerificationStatus.APPROVED,
            submitted_at=timezone.now(),
            verified_at=timezone.now(),
        )
        self._prescriber(profile, razorpay_account)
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
        if not razorpay_account and not settings.MINDCARE_DEMO_PAYMENTS:
            self.stdout.write(
                self.style.WARNING(
                    "No --razorpay-account given: the demo doctor is listed but can't take "
                    "bookings until an admin adds a Razorpay test linked account."
                )
            )
