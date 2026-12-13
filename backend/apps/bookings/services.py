"""Booking lifecycle: hold → pay → confirmed → completed / no-show / cancelled.

Double-booking: creating or re-activating a booking locks the doctor's profile row and
the client's user row (always in that order), then checks for overlapping active
bookings. A partial unique index on (doctor, start) backs this up in the database.
"""

from __future__ import annotations

import datetime
import logging
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.http import HttpRequest

from apps.accounts.models import Sex, User
from apps.audit.services import audit
from apps.catalog.models import CancellationRule, PlatformSettings
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.notifications import services as notifications
from apps.notifications.models import Kind
from apps.payments import gateway as gw
from apps.payments import services as payments
from apps.scheduling import services as scheduling

from .models import ACTIVE_STATUSES, Booking, BookingStatus

logger = logging.getLogger(__name__)


class BookingError(Exception):
    """A request we can't fulfil. The message is safe to show."""

    status_code = 400


class BookingConflict(BookingError):
    status_code = 409


class PaymentServiceUnavailable(BookingError):
    status_code = 503


def now() -> datetime.datetime:
    return scheduling._now()


# --- Occupancy -------------------------------------------------------------------------


def occupied(qs: QuerySet[Booking] | None = None) -> QuerySet[Booking]:
    """Bookings that take up time: active ones, minus checkout holds that have lapsed."""
    qs = Booking.objects.all() if qs is None else qs
    return qs.filter(status__in=ACTIVE_STATUSES).exclude(
        status=BookingStatus.PENDING_PAYMENT, hold_expires_at__lt=now()
    )


def overlapping(
    qs: QuerySet[Booking], start: datetime.datetime, end: datetime.datetime
) -> QuerySet[Booking]:
    return occupied(qs).filter(start_at__lt=end, end_at__gt=start)


def expire_stale_holds(qs: QuerySet[Booking] | None = None) -> int:
    qs = Booking.objects.all() if qs is None else qs
    count = qs.filter(status=BookingStatus.PENDING_PAYMENT, hold_expires_at__lt=now()).update(
        status=BookingStatus.EXPIRED
    )
    if count:
        audit("booking.expire_holds", metadata={"count": count})
    return count


def _lock(doctor_id: Any, client_id: Any) -> None:
    DoctorProfile.objects.select_for_update().filter(pk=doctor_id).first()
    User.objects.select_for_update().filter(pk=client_id).first()


# --- Creating --------------------------------------------------------------------------


def bookable_doctor(doctor_id: Any) -> DoctorProfile:
    doctor = DoctorProfile.objects.filter(
        pk=doctor_id,
        verification_status=VerificationStatus.APPROVED,
        user__is_active=True,
        user__deleted_at__isnull=True,
    ).first()
    if doctor is None:
        raise BookingError("This doctor isn't available.")
    return doctor


def create_booking(
    *,
    client: User,
    doctor_id: Any,
    session_type: str,
    start_at: datetime.datetime,
    request: HttpRequest | None = None,
) -> tuple[Booking, Any]:
    if not client.date_of_birth or client.sex not in Sex.values:
        # Prescriptions must show age and sex (decision of 2026-12-13).
        raise BookingError(
            "Please add your date of birth and sex in Account before booking. Your doctor "
            "needs them if they write you a prescription."
        )
    doctor = bookable_doctor(doctor_id)
    if not doctor.razorpay_account_id:
        raise BookingError("This doctor isn't taking bookings yet.")
    fee = getattr(doctor, f"fee_{session_type}_paise", None)
    if fee is None:
        raise BookingError(f"This doctor doesn't offer {session_type} sessions.")
    local = start_at.astimezone(scheduling.IST)
    if start_at not in scheduling.slots(
        doctor, session_type, local.date(), 1, ignore_bookings=True
    ):
        raise BookingError("That time isn't available. Please pick another time.")

    platform = PlatformSettings.current()
    rule = CancellationRule.current()
    end_at = start_at + datetime.timedelta(minutes=platform.session_minutes)
    try:
        with transaction.atomic():
            _lock(doctor.pk, client.pk)
            expire_stale_holds(Booking.objects.filter(Q(doctor=doctor) | Q(client=client)))
            unpaid = occupied(Booking.objects.filter(client=client)).filter(
                status=BookingStatus.PENDING_PAYMENT
            )
            if unpaid.count() >= settings.MAX_UNPAID_HOLDS:
                raise BookingError(
                    "You have unpaid bookings waiting. Finish paying or cancel one first."
                )
            if overlapping(Booking.objects.filter(doctor=doctor), start_at, end_at).exists():
                raise BookingConflict("Someone has just booked this time. Please pick another.")
            if overlapping(Booking.objects.filter(client=client), start_at, end_at).exists():
                raise BookingConflict("You already have a session at this time.")
            booking = Booking.objects.create(
                client=client,
                doctor=doctor,
                session_type=session_type,
                start_at=start_at,
                end_at=end_at,
                fee_paise=fee,
                commission_bps=(
                    doctor.commission_bps_override
                    if doctor.commission_bps_override is not None
                    else platform.commission_bps
                ),
                platform_settings=platform,
                cancellation_rule=rule,
                hold_expires_at=now() + datetime.timedelta(minutes=settings.BOOKING_HOLD_MINUTES),
            )
            payment = payments.open_order(booking)
            audit("booking.create", request=request, actor=client, target=booking)
    except gw.GatewayError as exc:
        raise PaymentServiceUnavailable(
            "We couldn't reach the payment service. Please try again in a moment."
        ) from exc
    except IntegrityError as exc:
        raise BookingConflict("Someone has just booked this time. Please pick another.") from exc
    return booking, payment


def activate_after_payment(booking: Booking) -> bool:
    """Called inside the payment transaction. Confirms the booking if its time is still
    free (even if the checkout hold lapsed). Otherwise marks it for a full refund."""
    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    if booking.status in (BookingStatus.CONFIRMED, BookingStatus.COMPLETED):
        return True
    if booking.status in (BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED):
        _lock(booking.doctor_id, booking.client_id)
        others = Booking.objects.exclude(pk=booking.pk)
        # Lapsed holds still count for the unique index until they're marked expired.
        expire_stale_holds(
            others.filter(Q(doctor_id=booking.doctor_id) | Q(client_id=booking.client_id))
        )
        taken = (
            overlapping(
                others.filter(doctor_id=booking.doctor_id), booking.start_at, booking.end_at
            ).exists()
            or overlapping(
                others.filter(client_id=booking.client_id), booking.start_at, booking.end_at
            ).exists()
        )
        if not taken:
            booking.status = BookingStatus.CONFIRMED
            booking.hold_expires_at = None
            booking.save(update_fields=["status", "hold_expires_at", "updated_at"])
            audit("booking.confirm", target=booking, metadata={"to_status": booking.status})
            notifications.notify_booking(booking, Kind.BOOKING_CONFIRMED)
            return True
        booking.status = BookingStatus.EXPIRED
    # Paid for a booking that can no longer happen: refund everything.
    if booking.charge_paise is None:
        booking.charge_paise = 0
    booking.settled_at = None
    booking.save(update_fields=["status", "charge_paise", "settled_at", "updated_at"])
    audit("booking.payment_unusable", target=booking, metadata={"result": "refund"})
    return False


# --- Cancelling ------------------------------------------------------------------------


def cancellation_fee(booking: Booking) -> int:
    """The client's fee for cancelling right now (PRD §5, rule snapshot at booking)."""
    if booking.status == BookingStatus.PENDING_PAYMENT:
        return 0
    if booking.status != BookingStatus.CONFIRMED:
        raise BookingConflict("This booking can't be cancelled.")
    current = now()
    if current >= booking.start_at:
        raise BookingConflict("This session has already started.")
    hours = (booking.start_at - current).total_seconds() / 3600
    rule = booking.cancellation_rule
    if hours > rule.free_before_hours:
        bps = 0
    elif hours >= rule.partial_from_hours:
        bps = rule.partial_fee_bps
    else:
        bps = rule.late_fee_bps
    return booking.fee_paise * bps // 10000


def _locked(booking: Booking) -> Booking:
    return Booking.objects.select_for_update().get(pk=booking.pk)


# Saved when a booking ends. Not google_event_id, which the calendar sync owns.
_END_FIELDS = [
    "status",
    "charge_paise",
    "settled_at",
    "cancelled_at",
    "cancelled_by",
    "cancel_reason_code",
    "fee_override_reason",
    "fee_override_by",
    "outcome_reason",
    "outcome_marked_by",
    "updated_at",
]


def _end(
    booking: Booking,
    *,
    status: str,
    charge: int,
    action: str,
    actor: Any,
    request: HttpRequest | None,
    metadata: dict[str, Any] | None = None,
) -> Booking:
    booking.status = status
    booking.charge_paise = charge
    booking.settled_at = None
    booking.save(update_fields=_END_FIELDS)
    audit(
        action,
        request=request,
        actor=actor,
        target=booking,
        metadata={"to_status": status, "amount_paise": charge, **(metadata or {})},
    )
    payments.try_settle(booking, initiated_by=actor)
    from apps.calendar_sync.services import queue_sync

    queue_sync(booking.pk)
    booking.refresh_from_db()
    return booking


def cancel_by_client(booking: Booking, *, request: HttpRequest | None = None) -> Booking:
    with transaction.atomic():
        booking = _locked(booking)
        fee = cancellation_fee(booking)
        was_confirmed = booking.status == BookingStatus.CONFIRMED
        booking.cancelled_at = now()
        booking.cancelled_by = booking.client
        booking = _end(
            booking,
            status=BookingStatus.CANCELLED_CLIENT,
            charge=fee,
            action="booking.cancel_client",
            actor=booking.client,
            request=request,
        )
        if was_confirmed:  # an unpaid hold was never on the doctor's list
            notifications.notify_booking(booking, Kind.CANCELLED_BY_CLIENT)
        return booking


def cancel_by_doctor(
    booking: Booking, *, reason_code: str, request: HttpRequest | None = None
) -> Booking:
    with transaction.atomic():
        booking = _locked(booking)
        if booking.status != BookingStatus.CONFIRMED or now() >= booking.start_at:
            raise BookingConflict("Only upcoming confirmed sessions can be cancelled.")
        refund_bps = booking.cancellation_rule.doctor_cancel_refund_bps
        charge = booking.fee_paise - booking.fee_paise * refund_bps // 10000
        booking.cancelled_at = now()
        booking.cancelled_by = booking.doctor.user
        booking.cancel_reason_code = reason_code
        booking = _end(
            booking,
            status=BookingStatus.CANCELLED_DOCTOR,
            charge=charge,
            action="booking.cancel_doctor",
            actor=booking.doctor.user,
            request=request,
            metadata={"reason_code": reason_code},
        )
        notifications.notify_booking(booking, Kind.CANCELLED_BY_DOCTOR)
        return booking


# --- After the session -----------------------------------------------------------------


def mark_outcome(
    booking: Booking,
    *,
    outcome: str,
    actor: Any,
    reason: str = "",
    action: str | None = None,
    request: HttpRequest | None = None,
) -> Booking:
    with transaction.atomic():
        booking = _locked(booking)
        if booking.status != BookingStatus.CONFIRMED:
            raise BookingConflict("This session has already been marked.")
        if now() < booking.end_at:
            raise BookingConflict("You can mark this once the session has ended.")
        if outcome == BookingStatus.COMPLETED:
            charge = booking.fee_paise
        elif outcome == BookingStatus.NO_SHOW_CLIENT:
            charge = booking.fee_paise * booking.cancellation_rule.no_show_fee_bps // 10000
        else:
            raise BookingError("Choose completed or client didn't join.")
        booking.outcome_marked_by = actor
        booking.outcome_reason = reason
        return _end(
            booking,
            status=outcome,
            charge=charge,
            action=action or f"booking.{'complete' if outcome == 'completed' else 'no_show'}",
            actor=actor,
            request=request,
            metadata={"outcome": outcome},
        )


def auto_complete_past() -> int:
    """Sessions nobody marked within the grace period count as completed (decision
    2026-11-28)."""
    cutoff = now() - datetime.timedelta(hours=settings.AUTO_COMPLETE_AFTER_HOURS)
    count = 0
    for booking in Booking.objects.filter(status=BookingStatus.CONFIRMED, end_at__lte=cutoff):
        try:
            mark_outcome(
                booking,
                outcome=BookingStatus.COMPLETED,
                actor=None,
                action="booking.auto_complete",
            )
            count += 1
        except BookingConflict:
            continue
    return count


def override_fee(
    booking: Booking,
    *,
    fee_paise: int,
    reason: str,
    admin: User,
    request: HttpRequest | None = None,
) -> Booking:
    """PRD §6: admin can lower a cancellation or no-show fee, with a reason.
    The difference is refunded and the doctor's share adjusted."""
    with transaction.atomic():
        booking = _locked(booking)
        if (
            booking.status not in (BookingStatus.CANCELLED_CLIENT, BookingStatus.NO_SHOW_CLIENT)
            or booking.charge_paise is None
        ):
            raise BookingConflict("Only cancellation and no-show fees can be overridden.")
        if fee_paise > booking.charge_paise:
            raise BookingError("The new fee can't be more than the fee already charged.")
        booking.fee_override_reason = reason
        booking.fee_override_by = admin
        return _end(
            booking,
            status=booking.status,
            charge=fee_paise,
            action="booking.fee_override",
            actor=admin,
            request=request,
        )
