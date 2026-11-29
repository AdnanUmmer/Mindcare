"""What each notification says.

CLAUDE.md rule 1: no client name, condition, note or chat text in any email or SMS.
Messages give a time and a link into the app; everything else stays behind sign-in.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from django.conf import settings

from .models import Kind

IST = ZoneInfo("Asia/Kolkata")

CRISIS_LINE = (
    "If you're in crisis, call 112, or Tele-MANAS on 14416 (free, 24/7). "
    "MindCare is not an emergency service."
)


@dataclass(frozen=True)
class Message:
    subject: str
    body: str
    # Values for the approved DLT SMS template: VAR1 is the time, VAR2 the link.
    sms_vars: dict[str, str]


def when(at: datetime.datetime) -> str:
    """'Tue 1 Dec, 11:00 am (India time)'."""
    local = at.astimezone(IST)
    hour = local.strftime("%I").lstrip("0")
    return (
        f"{local:%a} {local.day} {local:%b}, {hour}:{local:%M} {local:%p}".replace(
            "AM", "am"
        ).replace("PM", "pm")
        + " (India time)"
    )


def link(path: str) -> str:
    return f"{settings.SITE_URL.rstrip('/')}{path}"


def _booking_message(kind: str, role: str, booking: object) -> Message:
    start = when(booking.start_at)  # type: ignore[attr-defined]
    booking_id = booking.pk  # type: ignore[attr-defined]
    url = link(f"/client/bookings/{booking_id}" if role == "client" else "/doctor/sessions")
    you = "your" if role == "client" else "a"
    texts = {
        Kind.BOOKING_CONFIRMED: (
            "Your MindCare session is booked" if role == "client" else "New MindCare session",
            f"{you.capitalize()} MindCare session is booked for {start}. "
            "It opens in the app 10 minutes before the start.",
        ),
        Kind.REMINDER_24H: (
            (
                "Your MindCare session is tomorrow"
                if role == "client"
                else "MindCare session tomorrow"
            ),
            f"A reminder: {you} MindCare session is on {start}.",
        ),
        Kind.REMINDER_1H: (
            "Your MindCare session starts soon" if role == "client" else "Session in an hour",
            f"{you.capitalize()} MindCare session starts at {start}. "
            "You can join from the app 10 minutes before.",
        ),
        Kind.CANCELLED_BY_DOCTOR: (
            "Your MindCare session was cancelled",
            f"We're sorry: your doctor had to cancel your session on {start}. "
            "You'll get a full refund to your original payment method. You can book "
            "the same doctor again, or someone else, from the link below.",
        ),
        Kind.CANCELLED_BY_CLIENT: (
            "A MindCare session was cancelled",
            f"The session on {start} was cancelled. Your calendar has been updated.",
        ),
    }
    subject, first = texts[Kind(kind)]
    body = f"{first}\n\nOpen MindCare: {url}\n\n{CRISIS_LINE}\n"
    return Message(subject=subject, body=body, sms_vars={"VAR1": start, "VAR2": url})


def build(kind: str, role: str, subject_obj: object) -> Message:
    if kind == Kind.LANGUAGE_MATCH:
        language = subject_obj.language.name  # type: ignore[attr-defined]
        url = link("/client/search")
        return Message(
            subject="A doctor who speaks your language has joined MindCare",
            body=(
                f"A verified doctor who holds sessions in {language} has joined MindCare. "
                f"You asked us to let you know.\n\nFind a doctor: {url}\n\n{CRISIS_LINE}\n"
            ),
            sms_vars={"VAR1": language, "VAR2": url},
        )
    return _booking_message(kind, role, subject_obj)
