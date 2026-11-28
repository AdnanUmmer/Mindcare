"""Joining a session and the chat rules.

A session is open from SESSION_OPENS_BEFORE_MINUTES before the start until
SESSION_CLOSES_AFTER_MINUTES after the end, for a confirmed booking only. Only the
booking's doctor and client can join. Chat can be sent while it's open; both can read
the history afterwards (decision 2026-11-28).
"""

from __future__ import annotations

import datetime
import hashlib
from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import transaction
from django.http import HttpRequest

from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.clinical import services as clinical
from apps.scheduling import services as scheduling

from . import video
from .models import Session


class SessionError(Exception):
    status_code = 409


def window(booking: Booking) -> tuple[datetime.datetime, datetime.datetime]:
    opens = booking.start_at - datetime.timedelta(minutes=settings.SESSION_OPENS_BEFORE_MINUTES)
    closes = booking.end_at + datetime.timedelta(minutes=settings.SESSION_CLOSES_AFTER_MINUTES)
    return opens, closes


def state(booking: Booking) -> str:
    """ "upcoming", "open" or "closed"."""
    if booking.status != BookingStatus.CONFIRMED:
        return "closed"
    opens, closes = window(booking)
    now = scheduling._now()
    if now < opens:
        return "upcoming"
    return "open" if now <= closes else "closed"


def summary(user: Any, booking: Booking) -> dict[str, Any]:
    role = clinical.check_chat_party(user, booking)
    opens, closes = window(booking)
    other = (
        booking.doctor.user.full_name
        if role == "client"
        else (booking.client.display_name or "Client")
    )
    return {
        "booking_id": str(booking.id),
        "role": role,
        "session_type": booking.session_type,
        "start_at": booking.start_at,
        "end_at": booking.end_at,
        "opens_at": opens,
        "closes_at": closes,
        "state": state(booking),
        "booking_status": booking.status,
        "other_party": other,
    }


def _peer_id(booking: Booking, role: str) -> str:
    # Opaque to 100ms: can't be linked back to a MindCare user without our database.
    return hashlib.sha256(f"{booking.id}:{role}".encode()).hexdigest()[:24]


def join(user: Any, booking: Booking, *, request: HttpRequest | None = None) -> dict[str, Any]:
    role = clinical.check_chat_party(user, booking, request)
    current = state(booking)
    if current == "upcoming":
        raise SessionError("Your session opens 10 minutes before it starts.")
    if current == "closed":
        raise SessionError("This session has ended.")
    with transaction.atomic():
        session, _ = Session.objects.select_for_update().get_or_create(booking=booking)
        if booking.session_type == "video" and not session.room_id:
            session.room_id = video.get_video_gateway().create_room(f"mc-{booking.id.hex}")
        field = f"{role}_joined_at"
        if getattr(session, field) is None:
            setattr(session, field, scheduling._now())
        session.save()
    audit("session.join", request=request, actor=user, target=booking, metadata={"role": role})

    result: dict[str, Any] = {"role": role, "video": None}
    if booking.session_type == "video":
        _, closes = window(booking)
        ttl = max(60, int((closes - scheduling._now()).total_seconds()))
        result["video"] = {
            "room_id": session.room_id,
            "auth_token": video.get_video_gateway().auth_token(
                room_id=session.room_id, role=role, peer_id=_peer_id(booking, role), expires_in=ttl
            ),
            # Shown to the other person in the call. A role, not a name.
            "display_name": "Doctor" if role == "doctor" else "Client",
        }
    return result


def group_name(booking_id: Any) -> str:
    return f"session.{booking_id}"


def send_chat(
    user: Any, booking: Booking, body: str, *, request: HttpRequest | None = None
) -> dict[str, Any]:
    clinical.check_chat_party(user, booking, request)
    if state(booking) != "open":
        raise SessionError("Messages can only be sent during the session.")
    message = clinical.send_message(user, booking, body, request=request)
    layer = get_channel_layer()
    if layer is not None:
        # Delivered to the two people in this session over their sockets, once saved.
        # Never logged.
        transaction.on_commit(
            lambda: async_to_sync(layer.group_send)(
                group_name(booking.id), {"type": "chat.message", "message": message}
            )
        )
    return message


def mark_completed_if_both_joined() -> int:
    """Decision 2026-11-28: when both joined, the session completes at its end time."""
    from apps.bookings import services as bookings

    count = 0
    now = scheduling._now()
    ready = Booking.objects.filter(
        status=BookingStatus.CONFIRMED,
        end_at__lte=now,
        session__doctor_joined_at__isnull=False,
        session__client_joined_at__isnull=False,
    )
    for booking in ready:
        try:
            bookings.mark_outcome(
                booking,
                outcome=BookingStatus.COMPLETED,
                actor=None,
                action="booking.auto_complete_joined",
            )
            count += 1
        except bookings.BookingConflict:
            continue
    return count
