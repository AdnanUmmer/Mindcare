"""Doctor verification state machine and document handling.

draft ──submit──▶ submitted ──approve──▶ approved ◀─reinstate─┐
                      │  │                    └──suspend──▶ suspended
      reupload_requested◀┘ └─reject─▶ rejected (final)
      (doctor fixes, then submits again)
"""

from __future__ import annotations

import hashlib
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from apps.audit.services import audit
from core import storage

from .models import (
    REGISTRATION_REQUIRED,
    DoctorDocument,
    DoctorProfile,
    DoctorVerificationEvent,
    DocumentType,
    PractitionerType,
)
from .models import VerificationAction as A
from .models import VerificationStatus as S
from .signals import doctor_approved


class TransitionError(Exception):
    """The requested change isn't allowed from the profile's current status."""


class UploadError(Exception):
    pass


# action → (allowed from-statuses, to-status, reason required)
TRANSITIONS: dict[str, tuple[set[str], str, bool]] = {
    A.SUBMIT: ({S.DRAFT, S.REUPLOAD_REQUESTED}, S.SUBMITTED, False),
    A.APPROVE: ({S.SUBMITTED}, S.APPROVED, False),
    A.REJECT: ({S.SUBMITTED}, S.REJECTED, True),
    A.REQUEST_REUPLOAD: ({S.SUBMITTED}, S.REUPLOAD_REQUESTED, True),
    A.SUSPEND: ({S.APPROVED}, S.SUSPENDED, True),
    A.REINSTATE: ({S.SUSPENDED}, S.APPROVED, False),
}

# Statuses in which the doctor may edit everything / only practice details.
FULLY_EDITABLE = {S.DRAFT, S.REUPLOAD_REQUESTED}
PRACTICE_EDITABLE = {S.APPROVED}
# Changing these after approval would bypass verification.
CREDENTIAL_FIELDS = {
    "practitioner_type",
    "qualification",
    "registration_number",
    "registration_body",
    "registration_state",
}

IMAGE_TYPES = {"image/png", "image/jpeg"}
DOCUMENT_TYPES = IMAGE_TYPES | {"application/pdf"}


def required_documents(profile: DoctorProfile) -> list[str]:
    docs = [DocumentType.DEGREE, DocumentType.GOVERNMENT_ID, DocumentType.PHOTO]
    if profile.practitioner_type in REGISTRATION_REQUIRED:
        docs.insert(1, DocumentType.REGISTRATION_CERTIFICATE)
    return [str(d) for d in docs]


def missing_for_submission(profile: DoctorProfile) -> list[str]:
    missing: list[str] = []
    if not profile.qualification:
        missing.append("qualification")
    if profile.practitioner_type in REGISTRATION_REQUIRED:
        if not profile.registration_number:
            missing.append("registration_number")
        if not profile.registration_body:
            missing.append("registration_body")
    if not profile.languages.filter(is_active=True).exists():
        missing.append("languages")
    if profile.fee_video_paise is None and profile.fee_chat_paise is None:
        missing.append("fee")
    present = set(profile.documents.filter(is_current=True).values_list("doc_type", flat=True))
    missing += [d for d in required_documents(profile) if d not in present]
    return missing


def transition(
    profile: DoctorProfile,
    action: str,
    *,
    actor: Any,
    request: HttpRequest | None = None,
    reason: str = "",
) -> DoctorProfile:
    allowed_from, to_status, needs_reason = TRANSITIONS[action]
    reason = reason.strip()
    if needs_reason and not reason:
        raise ValueError("A reason is required.")
    with transaction.atomic():
        profile = DoctorProfile.objects.select_for_update().get(pk=profile.pk)
        from_status = profile.verification_status
        if from_status not in allowed_from:
            raise TransitionError(
                f"Can't {action.replace('_', ' ')} a profile that is "
                f"{from_status.replace('_', ' ')}."
            )
        now = timezone.now()
        profile.verification_status = to_status
        if action == A.SUBMIT:
            profile.submitted_at = now
        if action == A.APPROVE:
            profile.verified_at = now
            profile.verified_by = actor
        profile.save()
        DoctorVerificationEvent.objects.create(
            doctor=profile,
            actor=actor,
            action=action,
            from_status=from_status,
            to_status=to_status,
            reason=reason,
        )
        audit(
            f"doctor.{action}",
            request=request,
            actor=actor,
            target=profile,
            metadata={"from_status": from_status, "to_status": to_status},
        )
        if action == A.APPROVE:
            doctor_approved.send(sender=DoctorProfile, profile=profile)
    return profile


def store_document(
    profile: DoctorProfile,
    doc_type: str,
    content: bytes,
    *,
    request: HttpRequest | None = None,
) -> DoctorDocument:
    if doc_type == DocumentType.SIGNATURE:
        # Not a credential, so it can be added or replaced after approval too; but only a
        # psychiatrist ever prescribes (decision of 2026-12-13).
        if profile.practitioner_type != PractitionerType.PSYCHIATRIST:
            raise UploadError("Only psychiatrists add a signature for prescriptions.")
        if profile.verification_status not in FULLY_EDITABLE | PRACTICE_EDITABLE:
            raise TransitionError("Your signature can't be changed while the profile is in review.")
    elif profile.verification_status not in FULLY_EDITABLE:
        raise TransitionError("Documents can't be changed while the profile is in review.")
    if len(content) > settings.DOCUMENT_MAX_BYTES:
        raise UploadError(f"Files must be under {settings.DOCUMENT_MAX_BYTES // (1024 * 1024)} MB.")
    content_type = storage.sniff_content_type(content)
    image_only = doc_type in (DocumentType.PHOTO, DocumentType.SIGNATURE)
    allowed = IMAGE_TYPES if image_only else DOCUMENT_TYPES
    if content_type not in allowed:
        kinds = "a JPEG or PNG image" if image_only else "a PDF, JPEG or PNG"
        raise UploadError(f"Please upload {kinds}.")

    with transaction.atomic():
        old = list(profile.documents.select_for_update().filter(doc_type=doc_type, is_current=True))
        profile.documents.filter(pk__in=[d.pk for d in old]).update(is_current=False)
        doc = DoctorDocument(
            doctor=profile,
            doc_type=doc_type,
            content_type=content_type,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )
        doc.storage_name = storage.save_encrypted(content, doc.aad)
        transaction.on_commit(lambda: [storage.delete(d.storage_name) for d in old])
        doc.save()
        audit(
            "doctor_document.upload",
            request=request,
            target=doc,
            metadata={"doc_type": doc_type},
        )
    return doc


def remove_document(doc: DoctorDocument, *, request: HttpRequest | None = None) -> None:
    if doc.doctor.verification_status not in FULLY_EDITABLE:
        raise TransitionError("Documents can't be changed while the profile is in review.")
    name = doc.storage_name
    doc_id = str(doc.pk)
    doc.delete()
    transaction.on_commit(lambda: storage.delete(name))
    audit(
        "doctor_document.delete",
        request=request,
        target_type="doctors.doctordocument",
        target_id=doc_id,
    )


def register_lookup_url(profile: DoctorProfile) -> str | None:
    if not profile.registration_body:
        return None
    return settings.REGISTER_LOOKUP_URLS.get(profile.registration_body)


__all__ = [
    "PractitionerType",
    "TransitionError",
    "UploadError",
    "missing_for_submission",
    "register_lookup_url",
    "remove_document",
    "store_document",
    "transition",
]
