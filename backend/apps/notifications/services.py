"""Queue, send and retry notifications.

Callers say *what happened* (notify_booking / notify_language_match); this module
decides who hears about it and on which channels, writes one outbox row per message,
and sends after the surrounding transaction commits. Sending never raises into the
caller: a booking must not fail because an email couldn't go out.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from . import channels, messages
from .models import Channel, Kind, Notification, Status

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
# Bookings made less than this long before the start get no 24-hour reminder: the
# confirmation has only just arrived.
REMINDER_24H_MIN_NOTICE = datetime.timedelta(hours=26)


def _reachable(user: Any) -> bool:
    return bool(user.is_active and not user.deleted_at)


def _queue(user: Any, kind: str, ref: str) -> list[Notification]:
    if not _reachable(user):
        return []
    wanted = []
    if channels.email_enabled():
        wanted.append(Channel.EMAIL)
    if channels.sms_template(kind):
        wanted.append(Channel.SMS)
    created = []
    for channel in wanted:
        try:
            with transaction.atomic():
                created.append(
                    Notification.objects.create(user=user, kind=kind, channel=channel, ref=ref)
                )
        except IntegrityError:
            continue  # already queued or sent for this event
    for n in created:
        transaction.on_commit(lambda n_id=n.pk: _dispatch(n_id))
    return created


def _dispatch(notification_id: Any) -> None:
    from .tasks import deliver_notification

    try:
        deliver_notification.delay(str(notification_id))
    except Exception:  # broker down: the retry job will pick it up
        logger.warning("Couldn't queue a notification; it will be retried")


# --- Events -----------------------------------------------------------------------------

# Who hears about each booking event.
_AUDIENCE: dict[str, tuple[str, ...]] = {
    Kind.BOOKING_CONFIRMED: ("client", "doctor"),
    Kind.REMINDER_24H: ("client", "doctor"),
    Kind.REMINDER_1H: ("client", "doctor"),
    Kind.CANCELLED_BY_CLIENT: ("doctor",),
    Kind.CANCELLED_BY_DOCTOR: ("client",),
}


def notify_booking(booking: Any, kind: str) -> None:
    for role in _AUDIENCE[kind]:
        user = booking.client if role == "client" else booking.doctor.user
        _queue(user, kind, str(booking.pk))


def notify_language_match(alert: Any) -> None:
    _queue(alert.client, Kind.LANGUAGE_MATCH, str(alert.pk))


# --- Sending ----------------------------------------------------------------------------


def _subject_of(n: Notification) -> tuple[str, Any] | None:
    """The role the recipient plays and the object the message is about."""
    if n.kind == Kind.LANGUAGE_MATCH:
        from apps.clients.models import LanguageAlert

        alert = LanguageAlert.objects.select_related("language").filter(pk=n.ref).first()
        return ("client", alert) if alert else None
    from apps.bookings.models import Booking

    booking = Booking.objects.select_related("client", "doctor__user").filter(pk=n.ref).first()
    if booking is None:
        return None
    return ("client" if booking.client_id == n.user_id else "doctor", booking)


def _still_relevant(n: Notification, obj: Any) -> bool:
    if n.kind not in (Kind.REMINDER_24H, Kind.REMINDER_1H, Kind.BOOKING_CONFIRMED):
        return True
    from apps.bookings.models import BookingStatus

    # Don't remind anyone about a session that's been cancelled or has started.
    return obj.status == BookingStatus.CONFIRMED and obj.start_at > timezone.now()


def deliver(notification_id: Any) -> str:
    """Send one notification. Returns its status. Safe to call more than once."""
    with transaction.atomic():
        n = (
            Notification.objects.select_for_update()
            .select_related("user")
            .filter(pk=notification_id)
            .first()
        )
        if n is None or n.status != Status.PENDING:
            return n.status if n else Status.SKIPPED
        found = _subject_of(n)
        if found is None or not _reachable(n.user) or not _still_relevant(n, found[1]):
            n.status = Status.SKIPPED
            n.save(update_fields=["status"])
            return n.status
        role, obj = found
        message = messages.build(n.kind, role, obj)
        n.attempts += 1
        try:
            if n.channel == Channel.EMAIL:
                channels.send_email(n.user.email, message)
            else:
                template = channels.sms_template(n.kind)
                if not template:
                    n.status = Status.SKIPPED
                    n.save(update_fields=["status", "attempts"])
                    return n.status
                channels.send_sms(n.user.phone, template, message)
        except Exception as exc:  # noqa: BLE001 - any provider failure is retried
            n.last_error = type(exc).__name__[:64]
            if n.attempts >= MAX_ATTEMPTS:
                n.status = Status.FAILED
            n.save(update_fields=["status", "attempts", "last_error"])
            # Never log the exception text: SMTP errors can echo the address.
            logger.warning("Notification %s (%s) failed: %s", n.pk, n.channel, n.last_error)
            return n.status
        n.status = Status.SENT
        n.sent_at = timezone.now()
        n.last_error = ""
        n.save(update_fields=["status", "attempts", "sent_at", "last_error"])
        return n.status


def retry_pending() -> int:
    """Send anything still waiting (a failed attempt, or the broker was down)."""
    cutoff = timezone.now() - datetime.timedelta(minutes=2)
    ids = list(
        Notification.objects.filter(status=Status.PENDING, created_at__lte=cutoff).values_list(
            "pk", flat=True
        )[:500]
    )
    return sum(1 for pk in ids if deliver(pk) == Status.SENT)


def queue_reminders() -> int:
    """Queue the 24-hour and 1-hour reminders that are now due. Idempotent."""
    from apps.bookings.models import Booking, BookingStatus

    now = timezone.now()
    count = 0
    upcoming = Booking.objects.filter(status=BookingStatus.CONFIRMED, start_at__gt=now)
    for booking in upcoming.filter(start_at__lte=now + datetime.timedelta(hours=24)).select_related(
        "client", "doctor__user"
    ):
        # Skip the day-before reminder if it's already this close: the 1-hour one follows.
        late = booking.start_at - now <= datetime.timedelta(hours=2)
        if booking.start_at - booking.created_at >= REMINDER_24H_MIN_NOTICE and not late:
            notify_booking(booking, Kind.REMINDER_24H)
            count += 1
    for booking in upcoming.filter(start_at__lte=now + datetime.timedelta(hours=1)).select_related(
        "client", "doctor__user"
    ):
        notify_booking(booking, Kind.REMINDER_1H)
        count += 1
    return count
