from __future__ import annotations

from django.db import models

from apps.doctors.models import DoctorProfile
from core.fields import EncryptedTextField


class CalendarConnection(models.Model):
    """A doctor's own Google Calendar. Only the refresh token is kept, encrypted."""

    doctor = models.OneToOneField(
        DoctorProfile, on_delete=models.CASCADE, related_name="calendar_connection"
    )
    refresh_token = EncryptedTextField()
    calendar_id = models.CharField(max_length=128, default="primary")
    needs_reconnect = models.BooleanField(default=False)
    connected_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"CalendarConnection for doctor {self.doctor_id}"
