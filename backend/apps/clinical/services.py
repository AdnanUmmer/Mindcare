"""The only way in and out of clinical data.

Every function takes the requesting user and checks access before touching a key:
- admins are refused unconditionally (CLAUDE.md rule 2), and the attempt is audited;
- notes: only the doctor who wrote them (decision 2026-11-28);
- chat: only the booking's doctor and client.
Audit entries record IDs and counts, never content. Nothing here logs content.
"""

from __future__ import annotations

import base64
import os
from functools import lru_cache
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.http import HttpRequest

from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from core.crypto import Keyring

from .models import CareKey, ChatMessage, ClinicalNote


class ClinicalAccessDenied(Exception):
    """The requester may not see or write this. Shown as a plain 404/403."""


@lru_cache(maxsize=4)
def _master(spec: str) -> Keyring:
    return Keyring(spec, "clinical")


def _master_keyring() -> Keyring:
    return _master(settings.MINDCARE_CLINICAL_KEYS)


def _wrap_aad(client_id: Any, doctor_id: Any) -> str:
    return f"clinical.CareKey:{client_id}:{doctor_id}"


def _data_keyring(care_key: CareKey) -> Keyring:
    # Not cached: data keys live in memory only for the call that needs them.
    dek = _master_keyring().decrypt(
        base64.b64decode(care_key.wrapped_dek), _wrap_aad(care_key.client_id, care_key.doctor_id)
    )
    return Keyring("d1:" + base64.b64encode(dek).decode(), "care")


def _care_key(client_id: Any, doctor_id: Any) -> CareKey:
    existing = CareKey.objects.filter(client_id=client_id, doctor_id=doctor_id).first()
    if existing is not None:
        return existing
    dek = os.urandom(32)
    wrapped = _master_keyring().encrypt(dek, _wrap_aad(client_id, doctor_id))
    try:
        with transaction.atomic():
            return CareKey.objects.create(
                client_id=client_id,
                doctor_id=doctor_id,
                wrapped_dek=base64.b64encode(wrapped).decode(),
            )
    except IntegrityError:  # created by a concurrent request
        return CareKey.objects.get(client_id=client_id, doctor_id=doctor_id)


def _refuse_admin(user: Any, what: str, target: Any, request: HttpRequest | None) -> None:
    if getattr(user, "role", None) == "admin" or not getattr(user, "role", None):
        audit(
            "clinical.access_denied",
            request=request,
            actor=user if getattr(user, "pk", None) else None,
            target=target,
            metadata={"result": what},
        )
        raise ClinicalAccessDenied


def _note_aad(note_id: Any) -> str:
    return f"clinical.ClinicalNote:{note_id}"


def _chat_aad(message_id: Any) -> str:
    return f"clinical.ChatMessage:{message_id}"


# --- Notes ----------------------------------------------------------------------------

NOTE_STATUSES = (
    BookingStatus.CONFIRMED,
    BookingStatus.COMPLETED,
    BookingStatus.NO_SHOW_CLIENT,
    BookingStatus.CANCELLED_CLIENT,
    BookingStatus.CANCELLED_DOCTOR,
)


def _doctor_booking(user: Any, booking: Booking, request: HttpRequest | None) -> None:
    _refuse_admin(user, "notes", booking, request)
    if (
        user.role != "doctor"
        or booking.doctor.user_id != user.pk
        or booking.status not in NOTE_STATUSES
    ):
        raise ClinicalAccessDenied


def add_note(
    user: Any,
    booking: Booking,
    body: str,
    *,
    amends: ClinicalNote | None = None,
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    _doctor_booking(user, booking, request)
    if amends is not None and (
        amends.author_id != booking.doctor_id or amends.care_key.client_id != booking.client_id
    ):
        raise ClinicalAccessDenied
    care_key = _care_key(booking.client_id, booking.doctor_id)
    note = ClinicalNote(care_key=care_key, booking=booking, author=booking.doctor, amends=amends)
    note.body = _data_keyring(care_key).encrypt_text(body, _note_aad(note.id))
    note.save()
    audit(
        "clinical_note.amend" if amends else "clinical_note.create",
        request=request,
        actor=user,
        target=note,
    )
    return _note_view(note, body)


def notes_for_booking_client(
    user: Any, booking: Booking, *, request: HttpRequest | None = None
) -> list[dict[str, Any]]:
    """All of this doctor's notes about this booking's client, oldest first."""
    _doctor_booking(user, booking, request)
    care_key = CareKey.objects.filter(
        client_id=booking.client_id, doctor_id=booking.doctor_id
    ).first()
    if care_key is None:
        return []
    keyring = _data_keyring(care_key)
    notes = list(care_key.notes.filter(author_id=booking.doctor_id))
    audit(
        "clinical_note.read",
        request=request,
        actor=user,
        target=booking,
        metadata={"count": len(notes)},
    )
    return [_note_view(n, keyring.decrypt_text(n.body, _note_aad(n.id))) for n in notes]


def note_for_amend(user: Any, note_id: Any) -> ClinicalNote:
    _refuse_admin(user, "notes", None, None)
    note = ClinicalNote.objects.select_related("care_key", "booking").filter(pk=note_id).first()
    if note is None or user.role != "doctor" or note.author.user_id != user.pk:
        raise ClinicalAccessDenied
    return note


def _note_view(note: ClinicalNote, body: str) -> dict[str, Any]:
    return {
        "id": str(note.id),
        "booking_id": str(note.booking_id) if note.booking_id else None,
        "amends": str(note.amends_id) if note.amends_id else None,
        "body": body,
        "created_at": note.created_at,
    }


# --- Chat -----------------------------------------------------------------------------


def check_chat_party(user: Any, booking: Booking, request: HttpRequest | None = None) -> str:
    """Return "doctor" or "client" if the user is in this booking, else refuse."""
    _refuse_admin(user, "chat", booking, request)
    if user.role == "client" and booking.client_id == user.pk:
        return "client"
    if user.role == "doctor" and booking.doctor.user_id == user.pk:
        return "doctor"
    raise ClinicalAccessDenied


def send_message(
    user: Any, booking: Booking, body: str, *, request: HttpRequest | None = None
) -> dict[str, Any]:
    """Caller has already checked that the session is open."""
    role = check_chat_party(user, booking, request)
    care_key = _care_key(booking.client_id, booking.doctor_id)
    message = ChatMessage(booking=booking, care_key=care_key, sender=user)
    message.body = _data_keyring(care_key).encrypt_text(body, _chat_aad(message.id))
    message.save()
    audit("chat.send", request=request, actor=user, target=booking, metadata={"role": role})
    return _message_view(message, body, role)


def messages(
    user: Any, booking: Booking, *, request: HttpRequest | None = None
) -> list[dict[str, Any]]:
    check_chat_party(user, booking, request)
    care_key = CareKey.objects.filter(
        client_id=booking.client_id, doctor_id=booking.doctor_id
    ).first()
    if care_key is None:
        return []
    keyring = _data_keyring(care_key)
    items = list(ChatMessage.objects.filter(booking=booking, care_key=care_key))
    audit("chat.read", request=request, actor=user, target=booking, metadata={"count": len(items)})
    client_id = booking.client_id
    return [
        _message_view(
            m,
            keyring.decrypt_text(m.body, _chat_aad(m.id)),
            "client" if m.sender_id == client_id else "doctor",
        )
        for m in items
    ]


def _message_view(message: ChatMessage, body: str, role: str) -> dict[str, Any]:
    return {
        "id": str(message.id),
        "sender": role,
        "body": body,
        "created_at": message.created_at.isoformat(),
    }


# --- DPDP access export ---------------------------------------------------------------


def export_for_client(user: Any) -> dict[str, list[dict[str, Any]]]:
    """Everything clinical about this client, for their own access request (decision
    2026-11-28: clients get their doctors' notes this way). Only the client themself may
    call this; admins are refused like everywhere else."""
    _refuse_admin(user, "export", None, None)
    if user.role != "client":
        raise ClinicalAccessDenied
    notes: list[dict[str, Any]] = []
    chat: list[dict[str, Any]] = []
    for care_key in (
        CareKey.objects.filter(client=user).exclude(wrapped_dek="").select_related("doctor__user")
    ):
        keyring = _data_keyring(care_key)
        doctor_name = care_key.doctor.user.full_name
        for n in care_key.notes.all():
            notes.append(
                {
                    "doctor": doctor_name,
                    "booking_id": str(n.booking_id) if n.booking_id else None,
                    "amends": str(n.amends_id) if n.amends_id else None,
                    "body": keyring.decrypt_text(n.body, _note_aad(n.id)),
                    "created_at": n.created_at.isoformat(),
                }
            )
        for m in care_key.messages.all():
            chat.append(
                {
                    "booking_id": str(m.booking_id),
                    "sender": "you" if m.sender_id == user.pk else "doctor",
                    "body": keyring.decrypt_text(m.body, _chat_aad(m.id)),
                    "created_at": m.created_at.isoformat(),
                }
            )
    from .prescriptions import export_for_client as prescriptions_for

    issued = prescriptions_for(user)
    audit(
        "clinical.export",
        actor=user,
        target=user,
        metadata={"count": len(notes) + len(chat) + len(issued)},
    )
    return {"clinical_notes": notes, "chat_messages": chat, "prescriptions": issued}
