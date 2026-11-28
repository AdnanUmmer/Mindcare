"""The notification outbox: one row per message we intend to send.

A row records *that* something was sent, never what it said or where it went: the
text is rebuilt from the booking at send time, and the address is read from the
(encrypted) user record. Failures keep only the error's type, never its message,
which could contain an address.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Kind(models.TextChoices):
    BOOKING_CONFIRMED = "booking_confirmed", "Session booked"
    REMINDER_24H = "reminder_24h", "Reminder, a day before"
    REMINDER_1H = "reminder_1h", "Reminder, an hour before"
    CANCELLED_BY_CLIENT = "cancelled_by_client", "Cancelled by the client"
    CANCELLED_BY_DOCTOR = "cancelled_by_doctor", "Cancelled by the doctor"
    LANGUAGE_MATCH = "language_match", "A doctor in your language joined"


class Channel(models.TextChoices):
    EMAIL = "email", "Email"
    SMS = "sms", "SMS"


class Status(models.TextChoices):
    PENDING = "pending", "Waiting to send"
    SENT = "sent", "Sent"
    FAILED = "failed", "Gave up"
    SKIPPED = "skipped", "Not sent"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    channel = models.CharField(max_length=8, choices=Channel.choices)
    # What the message is about: a booking id, or a language alert id.
    ref = models.CharField(max_length=64)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=64, blank=True)  # exception type only
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            # The same event never reaches the same person twice on one channel.
            models.UniqueConstraint(
                fields=["user", "kind", "channel", "ref"], name="notification_once"
            )
        ]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self) -> str:
        return f"Notification {self.pk}"
