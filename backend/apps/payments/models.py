"""Money records. No card, UPI or bank details are ever stored, and nothing sent to
Razorpay carries more than a booking ID."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.bookings.models import Booking
from apps.doctors.models import DoctorProfile


class PaymentStatus(models.TextChoices):
    CREATED = "created", "Order created"
    AUTHORIZED = "authorized", "Authorised"
    CAPTURED = "captured", "Paid"
    FAILED = "failed", "Failed"
    PARTIALLY_REFUNDED = "partially_refunded", "Partly refunded"
    REFUNDED = "refunded", "Refunded"


class Payment(models.Model):
    """One Razorpay order for one booking (a client may retry within the order)."""

    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="payments")
    razorpay_order_id = models.CharField(max_length=40, unique=True)
    razorpay_payment_id = models.CharField(max_length=40, unique=True, null=True, blank=True)
    amount_paise = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(
        max_length=24, choices=PaymentStatus.choices, default=PaymentStatus.CREATED
    )
    captured_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Payment {self.razorpay_order_id} ({self.status})"

    @property
    def refunded_paise(self) -> int:
        return sum(r.amount_paise for r in self.refunds.all())


class RefundReason(models.TextChoices):
    CLIENT_CANCELLED = "client_cancelled", "Client cancelled"
    DOCTOR_CANCELLED = "doctor_cancelled", "Doctor cancelled"
    SLOT_TAKEN = "slot_taken", "Paid after the slot was taken"
    ADMIN_OVERRIDE = "admin_override", "Admin fee override"
    OTHER = "other", "Other"


class Refund(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    razorpay_refund_id = models.CharField(max_length=40, unique=True)
    amount_paise = models.PositiveIntegerField()
    reason_code = models.CharField(max_length=24, choices=RefundReason.choices)
    status = models.CharField(max_length=16, default="pending")
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Refund {self.razorpay_refund_id} ({self.status})"


class RouteTransfer(models.Model):
    """The doctor's share, moved to their Razorpay linked account on hold at payment."""

    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="transfer")
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="+")
    account_id = models.CharField(max_length=32)
    razorpay_transfer_id = models.CharField(max_length=40, unique=True)
    amount_paise = models.PositiveIntegerField()
    reversed_paise = models.PositiveIntegerField(default=0)
    on_hold = models.BooleanField(default=True)
    released_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"RouteTransfer {self.razorpay_transfer_id}"

    @property
    def net_paise(self) -> int:
        return self.amount_paise - self.reversed_paise


class WebhookEvent(models.Model):
    """Idempotency record for Razorpay webhooks. The payload is NOT stored: Razorpay
    payment entities include the payer's email and phone."""

    event_id = models.CharField(max_length=64, unique=True)
    event_type = models.CharField(max_length=64)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"WebhookEvent {self.event_id}"
