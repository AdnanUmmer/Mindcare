"""Doctor calendar sync (CLAUDE.md: doctor's own calendar, title "Session", no patient
details).

An event holds the time and the word "Session". There are no attendees, so Google
never emails anyone, and nothing about the client or the session type. Calendar
problems never block or undo a booking: sync_booking returns False and
retry_unsynced picks it up later.
"""

from __future__ import annotations

import datetime
import hmac
import logging
import secrets
from typing import Any

from django.db import transaction
from django.http import HttpRequest

from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.doctors.models import DoctorProfile
from apps.scheduling import services as scheduling

from . import google
from .models import CalendarConnection

logger = logging.getLogger(__name__)
STATE_KEY = "calendar_oauth_state"
REMOVE_STATUSES = (
    BookingStatus.CANCELLED_CLIENT,
    BookingStatus.CANCELLED_DOCTOR,
    BookingStatus.EXPIRED,
)


class BadState(Exception):
    pass


def event_body(booking: Booking) -> dict[str, Any]:
    def when(t: datetime.datetime) -> dict[str, str]:
        return {"dateTime": t.astimezone(datetime.UTC).isoformat(), "timeZone": "Asia/Kolkata"}

    return {
        "summary": "Session",
        "description": "Open MindCare to join.",
        "start": when(booking.start_at),
        "end": when(booking.end_at),
        "visibility": "private",
        "transparency": "opaque",
        "reminders": {"useDefault": True},
    }


# --- Connecting ------------------------------------------------------------------------


def start_connect(request: HttpRequest) -> str:
    state = secrets.token_urlsafe(32)
    request.session[STATE_KEY] = state
    return google.auth_url(state)


def finish_connect(
    request: HttpRequest, doctor: DoctorProfile, *, code: str, state: str, error: str
) -> bool:
    """Returns True if connected. Raises BadState for a missing, reused or forged state."""
    expected = request.session.pop(STATE_KEY, None)
    if not expected or not hmac.compare_digest(str(expected), state or ""):
        raise BadState
    if error or not code:
        return False
    try:
        tokens = google.get_google().exchange_code(code)
    except google.GoogleError:
        return False
    refresh = tokens.get("refresh_token")
    if not refresh:
        return False
    CalendarConnection.objects.update_or_create(
        doctor=doctor,
        defaults={"refresh_token": refresh, "calendar_id": "primary", "needs_reconnect": False},
    )
    audit("calendar.connect", request=request, target=doctor)
    for booking_id in _upcoming(doctor).values_list("id", flat=True):
        queue_sync(booking_id)
    return True


def _upcoming(doctor: DoctorProfile) -> Any:
    return Booking.objects.filter(
        doctor=doctor, status=BookingStatus.CONFIRMED, end_at__gt=scheduling._now()
    )


def status(doctor: DoctorProfile) -> dict[str, Any]:
    conn = CalendarConnection.objects.filter(doctor=doctor).first()
    return {
        "configured": google.configured(),
        "connected": conn is not None,
        "needs_reconnect": bool(conn and conn.needs_reconnect),
        "connected_at": conn.connected_at if conn else None,
    }


def disconnect(request: HttpRequest | None, doctor: DoctorProfile) -> None:
    conn = CalendarConnection.objects.filter(doctor=doctor).first()
    if conn is None:
        return
    client = google.get_google()
    with_events = _upcoming(doctor).exclude(google_event_id="")
    try:
        token = client.access_token(conn.refresh_token)
        for booking in with_events:
            client.delete_event(token, conn.calendar_id, booking.google_event_id)
    except google.GoogleError:
        logger.warning("Couldn't remove calendar events while disconnecting")
    with_events.update(google_event_id="")
    try:
        client.revoke(conn.refresh_token)
    except google.GoogleError:
        logger.warning("Couldn't revoke Google access while disconnecting")
    conn.delete()
    audit("calendar.disconnect", request=request, target=doctor)


# --- Syncing ----------------------------------------------------------------------------


def queue_sync(booking_id: Any) -> None:
    """Sync after the current transaction commits. Never raises into the caller."""

    def _send() -> None:
        from .tasks import sync_booking

        try:
            sync_booking.delay(str(booking_id))
        except Exception:  # broker down: the retry job will catch up
            logger.warning("Couldn't queue a calendar sync; it will be retried")

    transaction.on_commit(_send)


def sync_booking(booking_id: Any) -> bool:
    """Make the doctor's calendar match the booking. True if nothing is left to do."""
    booking = Booking.objects.select_related("doctor").filter(pk=booking_id).first()
    if booking is None:
        return True
    conn = CalendarConnection.objects.filter(doctor=booking.doctor).first()
    wants_event = booking.status == BookingStatus.CONFIRMED and booking.end_at > scheduling._now()
    remove = booking.status in REMOVE_STATUSES and bool(booking.google_event_id)

    if not wants_event and not remove:
        return True
    if conn is None or conn.needs_reconnect:
        if remove:  # nothing we can delete from; forget the stale ID
            Booking.objects.filter(pk=booking.pk).update(google_event_id="")
        return not wants_event or conn is None

    client = google.get_google()
    try:
        token = client.access_token(conn.refresh_token)
        if wants_event and not booking.google_event_id:
            event_id = client.insert_event(token, conn.calendar_id, event_body(booking))
            Booking.objects.filter(pk=booking.pk).update(google_event_id=event_id)
        elif remove:
            client.delete_event(token, conn.calendar_id, booking.google_event_id)
            Booking.objects.filter(pk=booking.pk).update(google_event_id="")
        return True
    except google.GoogleAuthRevoked:
        CalendarConnection.objects.filter(pk=conn.pk).update(needs_reconnect=True)
        audit("calendar.revoked", target=booking.doctor)
        return False
    except google.GoogleError:
        logger.warning("Calendar sync deferred for a booking")
        return False


def retry_unsynced() -> int:
    """Catch up after outages or a lost queue message. Returns how many were fixed."""
    connected = CalendarConnection.objects.filter(needs_reconnect=False).values("doctor_id")
    missing = Booking.objects.filter(
        doctor_id__in=connected,
        status=BookingStatus.CONFIRMED,
        end_at__gt=scheduling._now(),
        google_event_id="",
    )
    stale = Booking.objects.filter(status__in=REMOVE_STATUSES).exclude(google_event_id="")
    fixed = 0
    for booking_id in [*missing.values_list("id", flat=True), *stale.values_list("id", flat=True)]:
        fixed += sync_booking(booking_id)
    return fixed
