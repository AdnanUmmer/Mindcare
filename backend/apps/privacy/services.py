"""DPDP data requests and retention (decisions of 2026-11-28).

- Access: built automatically and encrypted at rest. Only the requester can download it,
  for DATA_EXPORT_DAYS. Clients get their doctors' notes about them; doctors don't get
  other people's data.
- Correction: an admin reviews and applies it.
- Erasure: confirmed with the password and blocked while sessions are upcoming. The
  account is anonymised at once. Clinical records stay (legal retention) and are
  crypto-shredded CLINICAL_RETENTION_DAYS after erasure.
"""

from __future__ import annotations

import datetime
import json
import uuid
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest

from apps.accounts.models import Sex, User
from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.clinical import services as clinical
from apps.clinical.models import CareKey, ChatMessage, ClinicalNote
from apps.scheduling import services as scheduling
from core import storage
from core.crypto import normalise_email, normalise_phone

from .models import DataRequest


class RequestError(Exception):
    status_code = 400


class RequestConflict(RequestError):
    status_code = 409


def _now() -> datetime.datetime:
    return scheduling._now()


# --- Creating requests ----------------------------------------------------------------


def create(
    user: User,
    *,
    kind: str,
    details: str = "",
    password: str = "",
    request: HttpRequest | None = None,
) -> DataRequest:
    if kind == DataRequest.Kind.CORRECTION and not details.strip():
        raise RequestError("Tell us what needs correcting.")
    if kind == DataRequest.Kind.ERASURE:
        if not user.check_password(password):
            raise RequestError("That password isn't right.")
        upcoming = Booking.objects.filter(
            status__in=[BookingStatus.CONFIRMED, BookingStatus.PENDING_PAYMENT],
            end_at__gt=_now(),
        )
        if (upcoming.filter(client=user) | upcoming.filter(doctor__user=user)).exists():
            raise RequestConflict(
                "You have upcoming sessions. Please cancel them before deleting your account."
            )
    req = DataRequest.objects.create(user=user, kind=kind, details=details.strip())
    audit("data_request.create", request=request, actor=user, target=req, metadata={"result": kind})
    if kind == DataRequest.Kind.ACCESS:
        build_export(req, request=request)
    elif kind == DataRequest.Kind.ERASURE:
        erase(req, request=request)
    return req


# --- Access ---------------------------------------------------------------------------


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _account(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "role": user.role,
        "full_name": user.full_name,
        "display_name": user.display_name,
        "email": user.email,
        "phone": user.phone,
        "date_of_birth": _iso(user.date_of_birth),
        "sex": user.sex,
        "created_at": _iso(user.created_at),
    }


def _client_data(user: User) -> dict[str, Any]:
    from apps.reviews.models import Review

    bookings = Booking.objects.filter(client=user).select_related("doctor__user")
    profile = getattr(user, "client_profile", None)
    return {
        "client_profile": (
            {
                "preferred_languages": list(
                    profile.preferred_languages.values_list("code", flat=True)
                ),
                "gender_preference": profile.gender_preference,
            }
            if profile
            else None
        ),
        "bookings": [
            {
                "id": str(b.id),
                "doctor": b.doctor.user.full_name,
                "session_type": b.session_type,
                "start_at": _iso(b.start_at),
                "end_at": _iso(b.end_at),
                "status": b.status,
                "fee_paise": b.fee_paise,
                "charged_paise": b.charge_paise,
                "refunded_paise": sum(
                    r.amount_paise for p in b.payments.all() for r in p.refunds.all()
                ),
            }
            for b in bookings
        ],
        **clinical.export_for_client(user),
        "reviews": [
            {"booking_id": str(r.booking_id), "rating": r.rating, "text": r.text}
            for r in Review.objects.filter(client=user)
        ],
    }


def _doctor_data(user: User) -> dict[str, Any]:
    from apps.reviews.models import Review

    p = user.doctor_profile
    return {
        "doctor_profile": {
            "practitioner_type": p.practitioner_type,
            "qualification": p.qualification,
            "registration_body": p.registration_body,
            "registration_number": p.registration_number,
            "registration_state": p.registration_state,
            "bio": p.bio,
            "gender": p.gender,
            "languages": list(p.languages.values_list("code", flat=True)),
            "specialties": list(p.specialties.values_list("slug", flat=True)),
            "fee_video_paise": p.fee_video_paise,
            "fee_chat_paise": p.fee_chat_paise,
            "verification_status": p.verification_status,
            "documents": [
                {"type": d.doc_type, "uploaded_at": _iso(d.uploaded_at)}
                for d in p.documents.filter(is_current=True)
            ],
        },
        # Bookings without the client: that's someone else's personal data.
        "bookings": [
            {
                "id": str(b.id),
                "session_type": b.session_type,
                "start_at": _iso(b.start_at),
                "end_at": _iso(b.end_at),
                "status": b.status,
                "fee_paise": b.fee_paise,
            }
            for b in Booking.objects.filter(doctor=p).exclude(status=BookingStatus.EXPIRED)
        ],
        "reviews_received": [
            {"rating": r.rating, "text": r.text}
            for r in Review.objects.filter(doctor=p, hidden_at__isnull=True)
        ],
    }


def build_export(req: DataRequest, *, request: HttpRequest | None = None) -> None:
    user = req.user
    data: dict[str, Any] = {
        "generated_at": _iso(_now()),
        "account": _account(user),
        "consents": [
            {
                "consent_type": c.consent_type,
                "policy_version": c.policy_version,
                "granted_at": _iso(c.granted_at),
                "withdrawn_at": _iso(c.withdrawn_at),
            }
            for c in user.consents.all()
        ],
    }
    data.update(_client_data(user) if user.role == "client" else _doctor_data(user))
    content = json.dumps(data, indent=2, ensure_ascii=False).encode()
    req.export_name = storage.save_encrypted(content, req.export_aad)
    req.export_expires_at = _now() + datetime.timedelta(days=settings.DATA_EXPORT_DAYS)
    req.status = DataRequest.Status.COMPLETED
    req.completed_at = _now()
    req.save()
    audit("data_request.export_ready", request=request, actor=user, target=req)


def read_export(user: User, request_id: Any, *, request: HttpRequest | None = None) -> bytes:
    """Raises DataRequest.DoesNotExist (404) for anyone but the requester, and
    RequestExpired (410) once the download window has passed."""
    req = DataRequest.objects.get(pk=request_id, user=user, kind=DataRequest.Kind.ACCESS)
    if not req.export_name or req.export_expires_at is None or _now() > req.export_expires_at:
        raise RequestExpired
    audit("data_request.export_download", request=request, actor=user, target=req)
    return storage.read_decrypted(req.export_name, req.export_aad)


class RequestExpired(Exception):
    pass


def purge_expired_exports() -> int:
    count = 0
    for req in DataRequest.objects.exclude(export_name="").filter(export_expires_at__lt=_now()):
        storage.delete(req.export_name)
        DataRequest.objects.filter(pk=req.pk).update(export_name="")
        count += 1
    return count


# --- Correction (admin) ---------------------------------------------------------------


CORRECTABLE = ("full_name", "email", "phone", "date_of_birth", "sex")


def apply_correction(
    req: DataRequest, changes: dict[str, Any], *, admin: User, request: HttpRequest | None = None
) -> None:
    if req.kind != DataRequest.Kind.CORRECTION or req.status != DataRequest.Status.PENDING:
        raise RequestConflict("Only pending correction requests can be applied.")
    user = req.user
    changed = sorted(k for k in CORRECTABLE if k in changes)
    if not changed:
        raise RequestError("Choose at least one detail to correct.")
    with transaction.atomic():
        if "email" in changes:
            try:
                normalise_email(changes["email"])
            except ValueError as exc:
                raise RequestError("Enter a valid email address.") from exc
            other = User.objects.get_by_identifier(changes["email"])
            if other and other.pk != user.pk:
                raise RequestConflict("Another account already uses that email.")
            user.set_email(changes["email"])
        if "phone" in changes:
            try:
                normalise_phone(changes["phone"])
            except ValueError as exc:
                raise RequestError("Enter a valid Indian mobile number.") from exc
            other = User.objects.get_by_identifier(changes["phone"])
            if other and other.pk != user.pk:
                raise RequestConflict("Another account already uses that phone number.")
            user.set_phone(changes["phone"])
        if "full_name" in changes:
            user.full_name = str(changes["full_name"]).strip()[:150]
        if "date_of_birth" in changes:
            user.date_of_birth = changes["date_of_birth"]
        if "sex" in changes:
            if changes["sex"] not in Sex.values:
                raise RequestError("Choose female, male or other.")
            user.sex = changes["sex"]
        user.save()
        _close(
            req, admin=admin, status=DataRequest.Status.COMPLETED, note="Your details were updated."
        )
        audit(
            "data_request.correct",
            request=request,
            actor=admin,
            target=req,
            metadata={"fields_changed": changed},
        )


def _close(req: DataRequest, *, admin: User | None, status: str, note: str) -> None:
    req.status = status
    req.response_note = note
    req.handled_by = admin
    req.completed_at = _now()
    req.save()


def close(
    req: DataRequest, *, admin: User, status: str, note: str, request: HttpRequest | None = None
) -> None:
    if req.status != DataRequest.Status.PENDING:
        raise RequestConflict("This request has already been handled.")
    _close(req, admin=admin, status=status, note=note)
    audit(
        f"data_request.{'complete' if status == DataRequest.Status.COMPLETED else 'reject'}",
        request=request,
        actor=admin,
        target=req,
    )


# --- Erasure --------------------------------------------------------------------------


def erase(req: DataRequest, *, request: HttpRequest | None = None) -> None:
    from django_otp.plugins.otp_static.models import StaticDevice
    from django_otp.plugins.otp_totp.models import TOTPDevice

    from apps.clients.models import ClientProfile, LanguageAlert
    from apps.reviews.models import Review

    user = req.user
    with transaction.atomic():
        if user.role == "doctor":
            from apps.calendar_sync import services as calendar

            calendar.disconnect(request, user.doctor_profile)
        Review.objects.filter(client=user).update(text="")
        LanguageAlert.objects.filter(client=user).delete()
        profile = ClientProfile.objects.filter(user=user).first()
        if profile:
            profile.preferred_languages.clear()
            profile.my_doctor = None
            profile.save()
        TOTPDevice.objects.filter(user=user).delete()
        StaticDevice.objects.filter(user=user).delete()

        tombstone = uuid.uuid4().hex
        user.full_name = "Deleted user"
        user.display_name = ""
        user.email = ""
        user.phone = ""
        user.email_bidx = f"deleted:{tombstone}"
        user.phone_bidx = f"deleted:{tombstone}"
        user.date_of_birth = None
        user.sex = ""
        user.set_unusable_password()
        user.is_active = False
        user.deleted_at = _now()
        user.save()
        _close(
            req,
            admin=None,
            status=DataRequest.Status.COMPLETED,
            note="Your account has been deleted.",
        )
        audit("data_request.erasure", request=request, target=req, metadata={"role": user.role})


def purge_expired_clinical_records() -> int:
    """Crypto-shred notes and chat of people erased more than CLINICAL_RETENTION_DAYS ago:
    destroy the pair's data key, then delete the rows. Returns pairs purged."""
    cutoff = _now() - datetime.timedelta(days=settings.CLINICAL_RETENTION_DAYS)
    keys = CareKey.objects.filter(client__deleted_at__lte=cutoff).exclude(wrapped_dek="")
    count = 0
    for key in keys:
        with transaction.atomic():
            # The only deletion path for clinical records: _base_manager skips the
            # append-only guard on purpose.
            ChatMessage._base_manager.filter(care_key=key).delete()
            ClinicalNote._base_manager.filter(care_key=key, amends__isnull=False).delete()
            ClinicalNote._base_manager.filter(care_key=key).delete()
            CareKey._base_manager.filter(pk=key.pk).update(wrapped_dek="")
        count += 1
    if count:
        audit("clinical.purge", metadata={"count": count})
    return count
