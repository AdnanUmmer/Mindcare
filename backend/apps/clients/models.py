from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.catalog.models import Language
from apps.doctors.models import DoctorProfile


class GenderPreference(models.TextChoices):
    ANY = "any", "No preference"
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    NON_BINARY = "non_binary", "Non-binary"


class ClientProfile(models.Model):
    """A client's matching preferences. Personal data, visible only to the client."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="client_profile"
    )
    preferred_languages = models.ManyToManyField(Language, blank=True, related_name="+")
    gender_preference = models.CharField(
        max_length=16, choices=GenderPreference.choices, default=GenderPreference.ANY
    )
    # PRD "repeat-doctor preference": shown first in search and booking.
    my_doctor = models.ForeignKey(
        DoctorProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"ClientProfile {self.pk}"


class LanguageAlert(models.Model):
    """'Tell me when a doctor who speaks X joins' (PRD §4).

    Delivery needs a notification channel (email/SMS provider not chosen yet).
    Until then, matching alerts are marked when a doctor is approved and shown in-app.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="language_alerts"
    )
    language = models.ForeignKey(Language, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    matched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["client", "language"],
                condition=models.Q(matched_at__isnull=True),
                name="one_open_alert_per_language",
            )
        ]

    def __str__(self) -> str:
        return f"LanguageAlert {self.pk}"
