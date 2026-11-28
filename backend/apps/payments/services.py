"""Payment flows: open an order, confirm a payment, settle a finished booking.

Settlement is the single place money moves after payment. A booking's charge_paise
says what the client finally pays. settle() makes Razorpay match it:
  1. refund the client whatever they paid beyond the charge;
  2. cut the doctor's held Route transfer down to their share of the charge
     (charge minus MindCare's commission; commission also applies to cancellation fees);
  3. release the hold on what remains.
Every step is recorded as soon as Razorpay accepts it, so settle() can be re-run
after an outage and only does what's left.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.bookings.models import Booking, BookingStatus
from apps.scheduling import services as scheduling

from . import gateway as gw
from .models import Payment, PaymentStatus, Refund, RefundReason, RouteTransfer, WebhookEvent

logger = logging.getLogger(__name__)

PAID_STATUSES = (
    PaymentStatus.CAPTURED,
    PaymentStatus.PARTIALLY_REFUNDED,
    PaymentStatus.REFUNDED,
)


class PaymentRejected(Exception):
    """The payment can't be accepted. The message is safe to show the client."""


def commission(charge: int, bps: int) -> int:
    return charge * bps // 10000


def doctor_share(charge: int, bps: int) -> int:
    return charge - commission(charge, bps)


def _notes(booking: Booking) -> dict[str, str]:
    # The only thing Razorpay ever learns about a booking is its ID.
    return {"booking_id": str(booking.id)}


def open_order(booking: Booking) -> Payment:
    order = gw.get_gateway().create_order(
        amount=booking.fee_paise, receipt=f"bk_{booking.id.hex[:24]}", notes=_notes(booking)
    )
    return Payment.objects.create(
        booking=booking, razorpay_order_id=order["id"], amount_paise=booking.fee_paise
    )


def captured_payment(booking: Booking) -> Payment | None:
    return booking.payments.filter(status__in=PAID_STATUSES).first()


# --- Confirming a payment -------------------------------------------------------------


def verify_and_capture(booking: Booking, order_id: str, payment_id: str, signature: str) -> str:
    """Called when Razorpay Checkout hands the browser a payment. Returns the result."""
    if not gw.verify_checkout_signature(order_id, payment_id, signature):
        raise PaymentRejected("We couldn't verify this payment.")
    payment = booking.payments.filter(razorpay_order_id=order_id).first()
    if payment is None:
        raise PaymentRejected("This payment doesn't belong to this booking.")
    if payment.razorpay_payment_id == payment_id and payment.status in PAID_STATUSES:
        return "already"
    gateway = gw.get_gateway()
    entity = gateway.fetch_payment(payment_id)
    _check_entity(payment, entity)
    if entity.get("status") == "authorized":
        entity = gateway.capture(payment_id, payment.amount_paise)
    if entity.get("status") != "captured":
        raise PaymentRejected("This payment hasn't gone through.")
    return record_capture(payment, payment_id)


def _check_entity(payment: Payment, entity: dict[str, Any]) -> None:
    if (
        entity.get("order_id") != payment.razorpay_order_id
        or entity.get("amount") != payment.amount_paise
        or entity.get("currency", "INR") != "INR"
    ):
        raise PaymentRejected("This payment doesn't match the booking.")


def record_capture(payment: Payment, payment_id: str) -> str:
    """Mark the payment captured and confirm the booking (or refund if the slot was lost).
    Idempotent: safe for the browser callback and the webhook to both call."""
    from apps.bookings import services as bookings

    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status in PAID_STATUSES:
            if payment.razorpay_payment_id == payment_id:
                return "already"
            raise PaymentRejected("This booking has already been paid.")
        payment.razorpay_payment_id = payment_id
        payment.status = PaymentStatus.CAPTURED
        payment.captured_at = timezone.now()
        payment.save()
        confirmed = bookings.activate_after_payment(payment.booking)

    booking = Booking.objects.get(pk=payment.booking_id)
    if confirmed:
        from apps.calendar_sync.services import queue_sync

        queue_sync(booking.pk)
    try:
        if confirmed:
            ensure_transfer(booking)
        else:
            settle(booking)
    except gw.GatewayError:
        logger.warning("Post-payment step deferred for a booking; retry_settlements will finish it")
    return "confirmed" if confirmed else "refunded"


def ensure_transfer(booking: Booking) -> RouteTransfer | None:
    """Move the doctor's share of the full fee to their linked account, ON HOLD."""
    payment = captured_payment(booking)
    if payment is None:
        return None
    existing = RouteTransfer.objects.filter(payment=payment).first()
    if existing is not None:
        return existing
    account = booking.doctor.razorpay_account_id
    if not account:
        logger.warning("Doctor has no linked account; transfer not created")
        return None
    amount = doctor_share(booking.fee_paise, booking.commission_bps)
    res = gw.get_gateway().create_transfer(
        payment.razorpay_payment_id,
        account=account,
        amount=amount,
        on_hold=True,
        notes=_notes(booking),
    )
    return RouteTransfer.objects.create(
        payment=payment,
        doctor=booking.doctor,
        account_id=account,
        razorpay_transfer_id=res["id"],
        amount_paise=amount,
        on_hold=True,
    )


# --- Settlement ----------------------------------------------------------------------


def _refund_reason(booking: Booking) -> str:
    if booking.fee_override_by_id:
        return RefundReason.ADMIN_OVERRIDE
    return {
        BookingStatus.CANCELLED_CLIENT: RefundReason.CLIENT_CANCELLED,
        BookingStatus.CANCELLED_DOCTOR: RefundReason.DOCTOR_CANCELLED,
        BookingStatus.EXPIRED: RefundReason.SLOT_TAKEN,
    }.get(booking.status, RefundReason.OTHER)


def settle(booking: Booking, *, initiated_by: Any = None) -> None:
    """Make refunds and the doctor's transfer match booking.charge_paise. Re-runnable."""
    if booking.charge_paise is None:
        raise ValueError("Booking has no final charge yet")
    charge = booking.charge_paise
    payment = captured_payment(booking)
    if payment is not None:
        gateway = gw.get_gateway()
        due = payment.amount_paise - payment.refunded_paise - charge
        if due > 0:
            res = gateway.refund(payment.razorpay_payment_id, due, _notes(booking))
            Refund.objects.create(
                payment=payment,
                razorpay_refund_id=res["id"],
                amount_paise=due,
                reason_code=_refund_reason(booking),
                status=res.get("status", "pending"),
                initiated_by=initiated_by,
            )

        keep = doctor_share(charge, booking.commission_bps)
        transfer = RouteTransfer.objects.filter(payment=payment).first()
        if transfer is None and keep > 0:
            transfer = ensure_transfer(booking)
        if transfer is not None:
            excess = transfer.net_paise - keep
            if excess > 0:
                gateway.reverse_transfer(transfer.razorpay_transfer_id, excess)
                transfer.reversed_paise += excess
                transfer.save(update_fields=["reversed_paise", "updated_at"])
            if keep > 0 and transfer.on_hold:
                gateway.release_transfer(transfer.razorpay_transfer_id)
                transfer.on_hold = False
                transfer.released_at = timezone.now()
                transfer.save(update_fields=["on_hold", "released_at", "updated_at"])

        refunded = payment.refunded_paise
        payment.status = (
            PaymentStatus.REFUNDED
            if refunded >= payment.amount_paise
            else PaymentStatus.PARTIALLY_REFUNDED if refunded else PaymentStatus.CAPTURED
        )
        payment.save(update_fields=["status", "updated_at"])

    booking.settled_at = scheduling._now()
    booking.save(update_fields=["settled_at", "updated_at"])


def try_settle(booking: Booking, *, initiated_by: Any = None) -> bool:
    """Settle now if Razorpay is reachable; otherwise leave it for retry_settlements."""
    try:
        settle(booking, initiated_by=initiated_by)
        return True
    except gw.GatewayError:
        logger.warning("Settlement deferred for a booking; retry_settlements will finish it")
        return False


def retry_pending() -> int:
    """Finish settlements and transfers that an outage interrupted. Returns how many."""
    done = 0
    for booking in Booking.objects.filter(charge_paise__isnull=False, settled_at__isnull=True):
        done += try_settle(booking)
    confirmed_without_transfer = Booking.objects.filter(
        status=BookingStatus.CONFIRMED,
        payments__status=PaymentStatus.CAPTURED,
        payments__transfer__isnull=True,
    ).distinct()
    for booking in confirmed_without_transfer:
        try:
            ensure_transfer(booking)
            done += 1
        except gw.GatewayError:
            logger.warning("Transfer still deferred for a booking")
    return done


# --- Webhooks ------------------------------------------------------------------------


def handle_webhook(event_id: str, event: dict[str, Any]) -> None:
    """Process a verified Razorpay webhook once. Raises GatewayError to ask for a retry."""
    event_type = str(event.get("event", ""))[:64]
    record, _ = WebhookEvent.objects.get_or_create(
        event_id=event_id, defaults={"event_type": event_type}
    )
    if record.processed_at is not None:
        return

    payload = event.get("payload") or {}
    entity = (payload.get("payment") or {}).get("entity") or {}
    if event_type in ("payment.captured", "payment.authorized") and entity:
        payment = Payment.objects.filter(razorpay_order_id=entity.get("order_id")).first()
        if payment is not None and entity.get("amount") == payment.amount_paise:
            if event_type == "payment.authorized":
                gw.get_gateway().capture(entity["id"], payment.amount_paise)
            try:
                record_capture(payment, entity["id"])
            except PaymentRejected:
                logger.warning("Webhook capture rejected for an order")
    elif event_type == "payment.failed" and entity:
        Payment.objects.filter(
            razorpay_order_id=entity.get("order_id"), status=PaymentStatus.CREATED
        ).update(status=PaymentStatus.FAILED)
    elif event_type in ("refund.processed", "refund.failed"):
        refund = (payload.get("refund") or {}).get("entity") or {}
        Refund.objects.filter(razorpay_refund_id=refund.get("id")).update(
            status=event_type.split(".")[1]
        )

    record.processed_at = timezone.now()
    record.save(update_fields=["processed_at"])
