"""Load SAMPLE doctors, photos and reviews so the site can be shown before real doctors
join (decision of 2026-11-30: client demo on the live domain).

    python manage.py load_showcase_data            # add the 8 sample doctors
    python manage.py load_showcase_data --remove   # take them all down again

Everything here is fictional: names, qualifications, reviews. Registration numbers start
with "SAMPLE-" so they can never match a real register entry. Photos are free Unsplash
portraits downloaded by the server when the command runs (nothing stored in the code).
Run the site with DEMO_MODE=true while this data is loaded: every page then says it's a
demo with sample profiles.

Refuses to run unless MINDCARE_ALLOW_DEMO_ACCOUNTS=true. Remove before real launch.
"""

from __future__ import annotations

import datetime
import random
import urllib.request
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import CancellationRule, Language, PlatformSettings, Specialty
from apps.doctors import services as doctor_services
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.reviews.models import Review
from apps.scheduling.models import AvailabilityRule

DOMAIN = "showcase.mindcare.invalid"  # ".invalid" can never be a real address
PHOTO_URL = "https://images.unsplash.com/photo-{id}?w=600&h=720&fit=crop&crop=faces&q=70&fm=jpg"

SPECIALTIES = {
    "anxiety": "Anxiety and stress",
    "depression": "Low mood and depression",
    "relationships": "Relationships",
    "stress": "Work stress and burnout",
    "sleep": "Sleep",
    "trauma": "Trauma",
    "grief": "Grief and loss",
    "addiction": "Habits and addiction",
}

DOCTORS: list[dict[str, Any]] = [
    dict(
        name="Dr. Ananya Menon",
        photo="1622038094167-a2e40e21df17",
        type="psychologist",
        gender="female",
        qual="M.Phil Clinical Psychology",
        body="rci",
        langs=["en", "ml", "hi"],
        specs=["anxiety", "depression", "stress"],
        video=69900,
        chat=44900,
        reviews=9,
        bio="I work with adults facing anxiety, low mood and big life changes. My sessions "
        "are calm and unhurried. We'll go at your pace, using CBT and acceptance-based "
        "tools you can use between sessions.",
    ),
    dict(
        name="Dr. Kavya Iyer",
        photo="1725033489648-a819750348eb",
        type="psychiatrist",
        gender="female",
        qual="MD Psychiatry",
        body="nmc",
        langs=["en", "ta", "kn"],
        specs=["depression", "sleep", "anxiety"],
        video=120000,
        chat=None,
        reviews=6,
        bio="Psychiatric consultations for mood, anxiety and sleep concerns. I believe "
        "medication, when needed, works best alongside therapy and a clear plan you "
        "understand.",
    ),
    dict(
        name="Sana Qureshi",
        photo="1770626884824-291d1f8fad45",
        type="counsellor",
        gender="female",
        qual="M.A. Counselling Psychology",
        langs=["en", "hi", "ur"],
        specs=["relationships", "grief", "stress"],
        video=59900,
        chat=39900,
        reviews=7,
        bio="Counselling for relationships, family pressure and grief. Together we find "
        "words for what's happening and small, practical next steps.",
    ),
    dict(
        name="Dr. Rohan Mehta",
        photo="1778692258270-bc0e80e975c0",
        type="psychologist",
        gender="male",
        qual="Ph.D. Clinical Psychology",
        body="rci",
        langs=["en", "hi"],
        specs=["stress", "anxiety", "addiction"],
        video=89900,
        chat=59900,
        reviews=11,
        bio="I help working professionals with burnout, anxiety and habits they'd like to "
        "change. Practical, structured sessions with room to talk about what matters.",
    ),
    dict(
        name="Arjun Nair",
        photo="1764546373114-2d7a87221733",
        type="counsellor",
        gender="male",
        qual="M.Sc Applied Psychology",
        langs=["en", "ml"],
        specs=["relationships", "stress"],
        video=49900,
        chat=34900,
        reviews=4,
        bio="A relaxed, judgement-free space to work through stress, relationships and "
        "self-doubt. Talking about feelings isn't always easy; we start where you are.",
    ),
    dict(
        name="Dr. Imran Shaikh",
        photo="1649433658557-54cf58577c68",
        type="psychologist",
        gender="male",
        qual="M.Phil Clinical Psychology",
        body="rci",
        langs=["en", "hi", "ur"],
        specs=["trauma", "anxiety", "grief"],
        video=79900,
        chat=None,
        reviews=5,
        bio="Trauma-informed therapy for difficult memories, panic or loss. Safety and trust "
        "come first; we never move faster than you're ready for.",
    ),
    dict(
        name="Vikram Rao",
        photo="1781271780434-2a5ae98a3515",
        type="counsellor",
        gender="male",
        qual="M.A. Psychology, Diploma in Counselling",
        langs=["en", "kn", "ta"],
        specs=["addiction", "stress", "sleep"],
        video=54900,
        chat=39900,
        reviews=3,
        bio="Support for cutting down on alcohol, gaming or screen time, and building better "
        "sleep and routines. No lectures, just honest conversations.",
    ),
    dict(
        name="Dr. Aditya Kulkarni",
        photo="1589386417686-0d34b5903d23",
        type="psychiatrist",
        gender="male",
        qual="MD Psychiatry, DNB",
        body="state_council",
        langs=["en", "hi"],
        specs=["depression", "anxiety", "addiction"],
        video=99900,
        chat=None,
        reviews=0,
        bio="Psychiatrist with a focus on depression, anxiety and addiction. I explain every "
        "option clearly so you can make informed choices about your care.",
    ),
]

REVIEW_TEXTS = [
    (
        5,
        "I was nervous before the first session but felt heard within minutes. The "
        "techniques we practised actually help on hard days.",
    ),
    (
        5,
        "Being able to talk in my own language made all the difference. Warm, patient and "
        "very practical.",
    ),
    (4, "Thoughtful and kind. Video quality was good and the booking was simple."),
    (
        5,
        "After months of putting it off, I'm glad I booked. I finally have a plan that feels "
        "doable.",
    ),
    (4, "Good listener, never rushed me. I'd recommend to friends."),
    (5, "Explained everything clearly and checked I was comfortable at every step."),
    (5, "The chat sessions suit me better than video. Responsive and understanding."),
    (4, ""),
]


def _email(local: str) -> str:
    return f"{local}@{DOMAIN}"


class Command(BaseCommand):
    help = "Load (or --remove) SAMPLE doctors, photos and reviews for demos."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--remove", action="store_true", help="Take the sample data down.")
        parser.add_argument(
            "--no-photos", action="store_true", help="Skip downloading the sample photos."
        )

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.MINDCARE_ALLOW_DEMO_ACCOUNTS:
            raise CommandError(
                "Sample data is switched off. Set MINDCARE_ALLOW_DEMO_ACCOUNTS=true to use "
                "this command, and DEMO_MODE=true on the website so it says it's a demo."
            )
        if opts["remove"]:
            self._remove()
            return
        if User.objects.get_by_identifier(_email("sample.doctor1")):
            self.stdout.write("Sample data is already loaded. Use --remove first to reload.")
        else:
            self._load(photos=not opts["no_photos"])
        self._open_bookings()

    # --- Loading ---------------------------------------------------------------------

    def _photo(self, photo_id: str) -> bytes | None:
        try:
            with urllib.request.urlopen(  # noqa: S310 - fixed https Unsplash URL
                PHOTO_URL.format(id=photo_id), timeout=20
            ) as res:
                return res.read()
        except OSError as exc:
            self.stdout.write(self.style.WARNING(f"Photo download failed ({type(exc).__name__})"))
            return None

    def _load(self, *, photos: bool) -> None:
        rng = random.Random(7)  # noqa: S311 - only spreads sample review dates
        now = timezone.now()
        for slug, name in SPECIALTIES.items():
            Specialty.objects.get_or_create(slug=slug, defaults={"name": name})
        platform, rule = PlatformSettings.current(), CancellationRule.current()

        with transaction.atomic():
            reviewers = [
                User.objects.create_user(
                    email=_email(f"sample.reviewer{i}"),
                    phone=f"90000004{i:02d}",
                    password=None,
                    role=Role.CLIENT,
                    full_name=f"Sample Reviewer {i}",
                    date_of_birth=datetime.date(1990, 1, 1),
                    sex="other",
                )
                for i in range(12)
            ]
            for user in reviewers:
                user.set_unusable_password()
                user.save(update_fields=["password"])

            for n, d in enumerate(DOCTORS):
                user = User.objects.create_user(
                    email=_email(f"sample.doctor{n + 1}"),
                    phone=f"900000050{n}",
                    password=None,
                    role=Role.DOCTOR,
                    full_name=d["name"],
                    date_of_birth=datetime.date(1985, 1, 1),
                )
                user.set_unusable_password()  # nobody can sign in as a sample doctor
                user.save(update_fields=["password"])
                profile = DoctorProfile.objects.create(
                    user=user,
                    practitioner_type=d["type"],
                    gender=d["gender"],
                    qualification=d["qual"],
                    bio=d["bio"],
                    registration_body=d.get("body", ""),
                    registration_number=f"SAMPLE-{n + 1:04d}" if d.get("body") else "",
                    fee_video_paise=d["video"],
                    fee_chat_paise=d["chat"],
                    verification_status=VerificationStatus.DRAFT,
                )
                if photos:
                    data = self._photo(d["photo"])
                    if data:
                        doctor_services.store_document(profile, "photo", data)
                DoctorProfile.objects.filter(pk=profile.pk).update(
                    verification_status=VerificationStatus.APPROVED,
                    submitted_at=now,
                    verified_at=now,
                )
                profile.languages.set(Language.objects.filter(code__in=d["langs"]))
                profile.specialties.set(Specialty.objects.filter(slug__in=d["specs"]))
                start_hour = 9 + n % 3
                for weekday in range(7):
                    if weekday == n % 7:
                        continue  # a day off each
                    AvailabilityRule.objects.create(
                        doctor=profile,
                        weekday=weekday,
                        start_time=datetime.time(start_hour),
                        end_time=datetime.time(start_hour + 8),
                        offers_video=d["video"] is not None,
                        offers_chat=d["chat"] is not None,
                    )
                fee = d["video"] or d["chat"]
                for k in range(d["reviews"]):
                    reviewer = reviewers[(n * 3 + k) % len(reviewers)]
                    start = now - datetime.timedelta(days=rng.randint(10, 160), hours=k)
                    booking = Booking.objects.create(
                        client=reviewer,
                        doctor=profile,
                        session_type="video" if d["video"] else "chat",
                        start_at=start,
                        end_at=start + datetime.timedelta(minutes=50),
                        status=BookingStatus.COMPLETED,
                        fee_paise=fee,
                        commission_bps=platform.commission_bps,
                        charge_paise=fee,
                        settled_at=start,
                        platform_settings=platform,
                        cancellation_rule=rule,
                    )
                    rating, text = REVIEW_TEXTS[(n + k) % len(REVIEW_TEXTS)]
                    review = Review.objects.create(
                        booking=booking, client=reviewer, doctor=profile, rating=rating, text=text
                    )
                    Review.objects.filter(pk=review.pk).update(
                        created_at=start + datetime.timedelta(days=1)
                    )
            audit("showcase.load", metadata={"count": len(DOCTORS)})

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(DOCTORS)} sample doctors with reviews. Make sure the website runs "
                "with DEMO_MODE=true. Remove with --remove before real launch."
            )
        )

    def _open_bookings(self) -> None:
        """With demo payments on, sample doctors take (pretend-paid) bookings. Without it
        they only show their times: they must never receive real money."""
        doctors = [
            p
            for n in range(len(DOCTORS))
            if (u := User.objects.get_by_identifier(_email(f"sample.doctor{n + 1}"))) is not None
            and (p := DoctorProfile.objects.filter(user=u).first()) is not None
        ]
        if not settings.MINDCARE_DEMO_PAYMENTS:
            self.stdout.write(
                "Sample doctors show their times but don't take bookings. Set "
                "MINDCARE_DEMO_PAYMENTS=true (demo sites only) and run this again to let "
                "visitors book them with pretend payments."
            )
            return
        for n, profile in enumerate(doctors):
            if not profile.razorpay_account_id:
                profile.razorpay_account_id = f"acc_SAMPLE{n + 1:06d}"
                profile.save(update_fields=["razorpay_account_id"])
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(doctors)} sample doctors take demo bookings (no money moves)."
            )
        )

    # --- Removing --------------------------------------------------------------------

    def _remove(self) -> None:
        """Bookings keep their history, so sample accounts are switched off and the
        doctors suspended: they disappear from the site at once."""
        users = [
            u
            for local in [f"sample.doctor{n + 1}" for n in range(len(DOCTORS))]
            + [f"sample.reviewer{i}" for i in range(12)]
            if (u := User.objects.get_by_identifier(_email(local))) is not None
        ]
        with transaction.atomic():
            for user in users:
                user.is_active = False
                user.save(update_fields=["is_active"])
            DoctorProfile.objects.filter(user__in=users).update(
                verification_status=VerificationStatus.SUSPENDED
            )
            Review.objects.filter(client__in=users).update(
                hidden_at=timezone.now(), hidden_reason="Sample data removed"
            )
            audit("showcase.remove", metadata={"count": len(users)})
        self.stdout.write(self.style.SUCCESS(f"Took down {len(users)} sample accounts."))
