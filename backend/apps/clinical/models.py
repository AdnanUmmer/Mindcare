"""Clinical data: doctors' notes and session chat.

Every body is ciphertext. It's encrypted with a data key that belongs to one
doctor–client pair (CareKey), and that data key is wrapped by the clinical master key.
Rows are append-only: notes are amended by adding a new row, never overwritten, and
nothing here can be deleted through the ORM.

Never read these fields directly. Go through apps.clinical.services, which checks who
is asking (and refuses admins) before decrypting.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.bookings.models import Booking
from apps.doctors.models import DoctorProfile


class AppendOnlyError(Exception):
    pass


class _AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs: Any) -> int:
        raise AppendOnlyError("Clinical records can't be changed.")

    def delete(self) -> tuple[int, dict[str, int]]:
        raise AppendOnlyError("Clinical records can't be deleted.")


class _AppendOnly(models.Model):
    objects = _AppendOnlyQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError("Clinical records can't be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        raise AppendOnlyError("Clinical records can't be deleted.")


class CareKey(_AppendOnly):
    """One data key per doctor–client pair, wrapped by the clinical master key."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="+")
    wrapped_dek = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["client", "doctor"], name="one_care_key_per_pair")
        ]

    def __str__(self) -> str:
        return f"CareKey {self.pk}"


class ClinicalNote(_AppendOnly):
    """A doctor's private note. Only its author can read it (decision 2026-11-28)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    care_key = models.ForeignKey(CareKey, on_delete=models.PROTECT, related_name="notes")
    booking = models.ForeignKey(
        Booking, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    author = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="+")
    body = models.TextField()  # ciphertext
    amends = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="amendments"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"ClinicalNote {self.pk}"


class ChatMessage(_AppendOnly):
    """A message sent during a session. Readable by that booking's doctor and client."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="+")
    care_key = models.ForeignKey(CareKey, on_delete=models.PROTECT, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField()  # ciphertext
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["booking", "created_at"])]

    def __str__(self) -> str:
        return f"ChatMessage {self.pk}"


class Prescription(_AppendOnly):
    """A psychiatrist's prescription for one session (decision of 2026-12-13).

    Readable by the writing doctor and the client it's for; never by admins. The clinical
    content (patient name, age and sex, diagnosis, medicines, advice) is one encrypted JSON
    document under the doctor-client care key, so erasure crypto-shreds it with the notes.
    The prescriber's public details are kept in plain text as they were at issue time.
    Corrections are new prescriptions that point at the one they replace.
    """

    class ConsultKind(models.TextChoices):
        FIRST = "first", "First consultation"
        FOLLOW_UP = "follow_up", "Follow-up"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    care_key = models.ForeignKey(CareKey, on_delete=models.PROTECT, related_name="prescriptions")
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="+")
    author = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="+")
    supersedes = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by"
    )
    body = models.TextField()  # ciphertext of the clinical JSON
    session_type = models.CharField(max_length=8)
    consult_kind = models.CharField(max_length=12, choices=ConsultKind.choices)
    prescriber_name = models.CharField(max_length=150)
    prescriber_qualification = models.CharField(max_length=255)
    registration_body = models.CharField(max_length=32)
    registration_number = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Prescription {self.pk}"
