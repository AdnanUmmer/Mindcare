from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from core.fields import EncryptedTextField


class DataRequest(models.Model):
    """A DPDP request from a client or doctor (PRD §9)."""

    class Kind(models.TextChoices):
        ACCESS = "access", "Copy of my data"
        CORRECTION = "correction", "Correct my details"
        ERASURE = "erasure", "Delete my account"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for review"
        COMPLETED = "completed", "Done"
        REJECTED = "rejected", "Not done"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="data_requests"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    # What to correct, in the person's words. Personal data, so encrypted.
    details = EncryptedTextField(blank=True)
    response_note = models.TextField(max_length=1000, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # Access exports: an encrypted file only the requester can download, for a few days.
    export_name = models.CharField(max_length=128, blank=True)
    export_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self) -> str:
        return f"DataRequest {self.pk} ({self.kind}, {self.status})"

    @property
    def export_aad(self) -> str:
        return f"privacy.DataRequest.export:{self.pk}"
