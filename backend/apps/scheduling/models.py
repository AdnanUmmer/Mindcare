"""Doctor availability. All times are India time (Asia/Kolkata): the platform is India-only.

Slots are computed from rules and exceptions, never stored. Bookings (a later
milestone) will subtract busy ranges in services.busy_ranges().
"""

from __future__ import annotations

import uuid

from django.db import models

from apps.doctors.models import DoctorProfile


class Weekday(models.IntegerChoices):
    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


class AvailabilityRule(models.Model):
    """A weekly recurring window, e.g. Mondays 10:00–13:00 for video and chat."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(
        DoctorProfile, on_delete=models.CASCADE, related_name="availability_rules"
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    offers_video = models.BooleanField(default=True)
    offers_chat = models.BooleanField(default=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="rule_start_before_end",
            ),
            models.CheckConstraint(
                condition=models.Q(offers_video=True) | models.Q(offers_chat=True),
                name="rule_offers_something",
            ),
        ]

    def __str__(self) -> str:
        return f"Rule {self.get_weekday_display()} {self.start_time}-{self.end_time}"


class AvailabilityException(models.Model):
    """A one-off change: block time off, or add an extra window on a date."""

    class Kind(models.TextChoices):
        BLOCKED = "blocked", "Unavailable"
        EXTRA = "extra", "Extra availability"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(
        DoctorProfile, on_delete=models.CASCADE, related_name="availability_exceptions"
    )
    date = models.DateField()
    kind = models.CharField(max_length=8, choices=Kind.choices)
    # Blank start/end on a blocked exception means the whole day.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    offers_video = models.BooleanField(default=True)
    offers_chat = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time"]
        indexes = [models.Index(fields=["doctor", "date"])]

    def __str__(self) -> str:
        return f"{self.kind} {self.date}"
