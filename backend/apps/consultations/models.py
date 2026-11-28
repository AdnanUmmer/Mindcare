from __future__ import annotations

from django.db import models

from apps.bookings.models import Booking


class Session(models.Model):
    """The live side of a booking. Holds no content: no recordings, no messages."""

    booking = models.OneToOneField(Booking, on_delete=models.PROTECT, related_name="session")
    provider = models.CharField(max_length=16, default="100ms")
    room_id = models.CharField(max_length=64, blank=True)
    doctor_joined_at = models.DateTimeField(null=True, blank=True)
    client_joined_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Session for booking {self.booking_id}"

    @property
    def both_joined(self) -> bool:
        return bool(self.doctor_joined_at and self.client_joined_at)
