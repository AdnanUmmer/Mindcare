from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.catalog.models import Language, Specialty


class PractitionerType(models.TextChoices):
    PSYCHOLOGIST = "psychologist", "Psychologist"
    COUNSELLOR = "counsellor", "Counsellor"
    PSYCHIATRIST = "psychiatrist", "Psychiatrist"


class RegistrationBody(models.TextChoices):
    RCI = "rci", "Rehabilitation Council of India"
    NMC = "nmc", "National Medical Commission"
    STATE_COUNCIL = "state_council", "State medical council"


# Which registration bodies each practitioner type may use. Counsellors have no
# mandatory register (decision 2026-11-27): number and body are optional.
ALLOWED_BODIES = {
    PractitionerType.PSYCHOLOGIST: {RegistrationBody.RCI},
    PractitionerType.PSYCHIATRIST: {RegistrationBody.NMC, RegistrationBody.STATE_COUNCIL},
    PractitionerType.COUNSELLOR: {RegistrationBody.RCI},
}
REGISTRATION_REQUIRED = {PractitionerType.PSYCHOLOGIST, PractitionerType.PSYCHIATRIST}


class Gender(models.TextChoices):
    FEMALE = "female", "Female"
    MALE = "male", "Male"
    NON_BINARY = "non_binary", "Non-binary"


class VerificationStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted for review"
    REUPLOAD_REQUESTED = "reupload_requested", "Changes requested"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    SUSPENDED = "suspended", "Suspended"


class DoctorProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="doctor_profile"
    )
    practitioner_type = models.CharField(max_length=16, choices=PractitionerType.choices)
    gender = models.CharField(max_length=16, choices=Gender.choices, blank=True)
    qualification = models.CharField(max_length=255, blank=True)
    bio = models.TextField(max_length=2000, blank=True)
    registration_number = models.CharField(max_length=64, blank=True)
    registration_body = models.CharField(
        max_length=16, choices=RegistrationBody.choices, blank=True
    )
    registration_state = models.CharField(max_length=64, blank=True)
    specialties = models.ManyToManyField(Specialty, blank=True, related_name="doctors")
    languages = models.ManyToManyField(Language, blank=True, related_name="doctors")
    # Null fee = the doctor doesn't offer that session type.
    fee_video_paise = models.PositiveIntegerField(null=True, blank=True)
    fee_chat_paise = models.PositiveIntegerField(null=True, blank=True)
    commission_bps_override = models.PositiveIntegerField(null=True, blank=True)
    # Razorpay Route linked account ("acc_..."). The doctor does KYC with Razorpay
    # directly; MindCare never sees bank details (decision 2026-11-28). Blank means
    # the doctor can't take bookings yet.
    razorpay_account_id = models.CharField(max_length=32, blank=True)

    verification_status = models.CharField(
        max_length=24,
        choices=VerificationStatus.choices,
        default=VerificationStatus.DRAFT,
        db_index=True,
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(commission_bps_override__isnull=True)
                | models.Q(commission_bps_override__lte=10000),
                name="doctor_commission_lte_100pct",
            )
        ]

    def __str__(self) -> str:
        return f"DoctorProfile {self.pk} ({self.verification_status})"


class DocumentType(models.TextChoices):
    DEGREE = "degree", "Degree certificate"
    REGISTRATION_CERTIFICATE = "registration_certificate", "Registration certificate"
    GOVERNMENT_ID = "government_id", "Government ID"
    PHOTO = "photo", "Profile photo"
    # Psychiatrists only: printed on prescriptions (decision of 2026-12-13).
    SIGNATURE = "signature", "Signature for prescriptions"


class DoctorDocument(models.Model):
    """An uploaded credential file. Content is encrypted at rest; see core.storage."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=32, choices=DocumentType.choices)
    storage_name = models.CharField(max_length=64, unique=True, editable=False)
    content_type = models.CharField(max_length=64)
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    is_current = models.BooleanField(default=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "doc_type"],
                condition=models.Q(is_current=True),
                name="one_current_document_per_type",
            )
        ]

    def __str__(self) -> str:
        return f"DoctorDocument {self.pk} ({self.doc_type})"

    @property
    def aad(self) -> str:
        return f"doctor-document:{self.pk}"


class VerificationAction(models.TextChoices):
    SUBMIT = "submit", "Submitted"
    APPROVE = "approve", "Approved"
    REJECT = "reject", "Rejected"
    REQUEST_REUPLOAD = "request_reupload", "Changes requested"
    SUSPEND = "suspend", "Suspended"
    REINSTATE = "reinstate", "Reinstated"


class DoctorVerificationEvent(models.Model):
    """History of verification decisions. The doctor can see these, reasons included."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    action = models.CharField(max_length=24, choices=VerificationAction.choices)
    from_status = models.CharField(max_length=24, choices=VerificationStatus.choices)
    to_status = models.CharField(max_length=24, choices=VerificationStatus.choices)
    reason = models.TextField(max_length=2000, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at"]

    def __str__(self) -> str:
        return f"{self.action} {self.from_status}->{self.to_status}"
