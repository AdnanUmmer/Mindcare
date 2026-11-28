"""Slot computation.

A slot is a session start time. Sessions last PlatformSettings.session_minutes
(50) and slots sit on a grid of session length + SLOT_BREAK_MINUTES (so 10:00,
11:00, ...), giving the doctor a short break between clients.
"""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.catalog.models import PlatformSettings
from apps.doctors.models import DoctorProfile

from .models import AvailabilityException

IST = ZoneInfo("Asia/Kolkata")
SLOT_BREAK_MINUTES = 10  # [CONFIRM] not in PRD
MAX_DAYS = 28  # how far ahead clients can see/book. [CONFIRM] not in PRD
SESSION_TYPES = ("video", "chat")

Range = tuple[datetime.datetime, datetime.datetime]


def _now() -> datetime.datetime:
    return timezone.now()


def busy_ranges(
    doctor: DoctorProfile, start: datetime.datetime, end: datetime.datetime
) -> list[Range]:
    """Times the doctor is already booked, including live checkout holds."""
    from apps.bookings.services import overlapping

    return [
        (b.start_at, b.end_at)
        for b in overlapping(doctor.bookings.all(), start, end).only("start_at", "end_at")
    ]


def _at(day: datetime.date, t: datetime.time | None, default: datetime.time) -> datetime.datetime:
    return datetime.datetime.combine(day, t or default, tzinfo=IST)


def _overlaps(start: datetime.datetime, end: datetime.datetime, ranges: list[Range]) -> bool:
    return any(start < r_end and r_start < end for r_start, r_end in ranges)


def slots(
    doctor: DoctorProfile,
    session_type: str,
    start_date: datetime.date,
    days: int,
    *,
    ignore_bookings: bool = False,
) -> list[datetime.datetime]:
    """Open start times. ignore_bookings=True gives the doctor's grid only, so a booking
    request can tell "not a real slot" (400) from "just taken" (409)."""
    if session_type not in SESSION_TYPES:
        raise ValueError("unknown session type")
    days = max(1, min(days, MAX_DAYS))
    settings_now = PlatformSettings.current()
    length = datetime.timedelta(minutes=settings_now.session_minutes)
    step = length + datetime.timedelta(minutes=SLOT_BREAK_MINUTES)
    earliest = _now() + datetime.timedelta(minutes=settings_now.lead_time_minutes)
    offers = f"offers_{session_type}"
    end_date = start_date + datetime.timedelta(days=days)

    # .all() so prefetch_related() on a search queryset is used.
    rules = [r for r in doctor.availability_rules.all() if getattr(r, offers)]
    exceptions = [
        e for e in doctor.availability_exceptions.all() if start_date <= e.date < end_date
    ]
    busy = (
        []
        if ignore_bookings
        else busy_ranges(
            doctor,
            _at(start_date, None, datetime.time.min),
            _at(end_date, None, datetime.time.min),
        )
    )
    found: set[datetime.datetime] = set()
    for offset in range(days):
        day = start_date + datetime.timedelta(days=offset)
        next_midnight = _at(day + datetime.timedelta(days=1), None, datetime.time.min)
        windows: list[Range] = [
            (_at(day, r.start_time, r.start_time), _at(day, r.end_time, r.end_time))
            for r in rules
            if r.weekday == day.weekday()
            and (r.effective_from is None or r.effective_from <= day)
            and (r.effective_to is None or day <= r.effective_to)
        ]
        blocked: list[Range] = []
        for e in exceptions:
            if e.date != day:
                continue
            if e.kind == AvailabilityException.Kind.EXTRA and getattr(e, offers):
                windows.append(
                    (_at(day, e.start_time, e.start_time), _at(day, e.end_time, e.end_time))
                )
            elif e.kind == AvailabilityException.Kind.BLOCKED:
                start = _at(day, e.start_time, datetime.time.min)
                end = _at(day, e.end_time, datetime.time.min) if e.end_time else next_midnight
                blocked.append((start, end))
        for w_start, w_end in windows:
            t = w_start
            while t + length <= w_end:
                if t >= earliest and not _overlaps(t, t + length, blocked + busy):
                    found.add(t)
                t += step
    return sorted(found)


def first_available(
    doctor: DoctorProfile, session_type: str, days: int = 14
) -> datetime.datetime | None:
    found = slots(doctor, session_type, timezone.localdate(), days)
    return found[0] if found else None
