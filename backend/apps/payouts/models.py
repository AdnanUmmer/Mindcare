from __future__ import annotations

import uuid

from django.db import models

from apps.bookings.models import Booking
from apps.doctors.models import DoctorProfile


class Payout(models.Model):
    """A doctor's weekly statement (Monday to Sunday, India time).

    Razorpay Route moves the money as each session settles (decision 2026-11-28); this
    records what was earned that week, for the doctor and for accounting."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="payouts")
    period_start = models.DateField()  # Monday
    period_end = models.DateField()  # the next Monday (exclusive)
    gross_paise = models.IntegerField()
    commission_paise = models.IntegerField()
    net_paise = models.IntegerField()
    item_count = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "period_start"], name="one_payout_per_doctor_week"
            )
        ]

    def __str__(self) -> str:
        return f"Payout {self.pk} ({self.period_start})"


class PayoutItem(models.Model):
    class Kind(models.TextChoices):
        SESSION = "session", "Session"
        ADJUSTMENT = "adjustment", "Adjustment"

    payout = models.ForeignKey(Payout, on_delete=models.CASCADE, related_name="items")
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    # Signed: an adjustment can take money back.
    charge_paise = models.IntegerField()
    commission_paise = models.IntegerField()
    net_paise = models.IntegerField()

    class Meta:
        ordering = ["booking__start_at"]

    def __str__(self) -> str:
        return f"PayoutItem {self.pk}"
