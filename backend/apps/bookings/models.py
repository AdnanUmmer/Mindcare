from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.catalog.models import CancellationRule, PlatformSettings
from apps.doctors.models import DoctorProfile


class BookingStatus(models.TextChoices):
    PENDING_PAYMENT = "pending_payment", "Waiting for payment"
    CONFIRMED = "confirmed", "Confirmed"
    CANCELLED_CLIENT = "cancelled_client", "Cancelled by client"
    CANCELLED_DOCTOR = "cancelled_doctor", "Cancelled by doctor"
    NO_SHOW_CLIENT = "no_show_client", "Client didn't join"
    COMPLETED = "completed", "Completed"
    EXPIRED = "expired", "Expired"


# Statuses that occupy the doctor's (and client's) time.
ACTIVE_STATUSES = (
    BookingStatus.PENDING_PAYMENT,
    BookingStatus.CONFIRMED,
    BookingStatus.COMPLETED,
    BookingStatus.NO_SHOW_CLIENT,
)


class DoctorCancelReason(models.TextChoices):
    """Codes only: free text here could end up holding something about the client."""

    UNWELL = "unwell", "I'm unwell"
    EMERGENCY = "emergency", "Personal emergency"
    SCHEDULING_CONFLICT = "scheduling_conflict", "Scheduling conflict"
    OTHER = "other", "Other"


class Booking(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="bookings")
    session_type = models.CharField(max_length=8)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=24,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING_PAYMENT,
        db_index=True,
    )

    # Snapshots: the terms in force when the client booked.
    fee_paise = models.PositiveIntegerField()
    commission_bps = models.PositiveIntegerField()
    platform_settings = models.ForeignKey(
        PlatformSettings, on_delete=models.PROTECT, related_name="+"
    )
    cancellation_rule = models.ForeignKey(
        CancellationRule, on_delete=models.PROTECT, related_name="+"
    )
    hold_expires_at = models.DateTimeField(null=True, blank=True)

    # What the client finally pays once the booking ends (full fee, a cancellation
    # fee, or 0). Null while the booking is still open. settled_at is set once the
    # refund and the doctor's transfer match it.
    charge_paise = models.PositiveIntegerField(null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    cancel_reason_code = models.CharField(
        max_length=24, choices=DoctorCancelReason.choices, blank=True
    )
    # Admin notes are kept here, never in the audit log or sent anywhere.
    fee_override_reason = models.TextField(max_length=1000, blank=True)
    fee_override_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    outcome_reason = models.TextField(max_length=1000, blank=True)
    outcome_marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # The doctor's Google Calendar event ("Session", no details). Blank if none.
    google_event_id = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_at"]
        indexes = [
            models.Index(fields=["doctor", "start_at"]),
            models.Index(fields=["client", "start_at"]),
            models.Index(fields=["status", "end_at"]),
        ]
        constraints = [
            # Backstop for double-booking. The service also checks overlaps under row
            # locks, which covers slots that overlap without sharing a start time.
            models.UniqueConstraint(
                fields=["doctor", "start_at"],
                condition=models.Q(status__in=ACTIVE_STATUSES),
                name="booking_one_active_per_doctor_start",
            ),
            models.UniqueConstraint(
                fields=["client", "start_at"],
                condition=models.Q(status__in=ACTIVE_STATUSES),
                name="booking_one_active_per_client_start",
            ),
            models.CheckConstraint(
                condition=models.Q(start_at__lt=models.F("end_at")),
                name="booking_start_before_end",
            ),
            models.CheckConstraint(
                condition=models.Q(charge_paise__isnull=True)
                | models.Q(charge_paise__lte=models.F("fee_paise")),
                name="booking_charge_lte_fee",
            ),
        ]

    def __str__(self) -> str:
        return f"Booking {self.pk} ({self.status})"
