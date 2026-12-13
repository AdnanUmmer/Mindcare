"""Prescriptions (decision of 2026-12-13), under India's Telemedicine Practice Guidelines.

Who may prescribe is decided here, on every request, never by the screens:
- a signed-in, MFA-verified doctor who is this booking's doctor (admins: always refused);
- verified and active (approved, not suspended);
- a psychiatrist (a registered medical practitioner); psychologists and counsellors can't;
- with a medical registration (NMC or a state medical council) and its number, and the
  registration certificate that was checked at approval;
- with an uploaded signature;
- for a session that has started, isn't cancelled or a no-show, and ended at most
  PRESCRIPTION_WINDOW_HOURS ago;
- for an active client with a date of birth and sex on record.

What may be prescribed:
- never a medicine on the admin's blocked list (Schedule X / NDPS): checked on the
  generic name the doctor types;
- "List A" medicines only in a video session; "List B" only in a follow-up (an earlier
  completed session with this doctor); "List O" in any session;
- the doctor confirms they prescribed by generic name and that nothing is a controlled
  drug that can't be prescribed by teleconsultation.

Prescriptions are visible to their doctor and their client, never to admins, and never
sent by email or SMS. Audit entries hold IDs and counts only.
"""

from __future__ import annotations

import datetime
import io
import json
import re
from typing import Any

from django.conf import settings
from django.http import HttpRequest
from django.utils import timezone

from apps.accounts.models import Sex
from apps.accounts.serializers import age_on
from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import BlockedMedicine
from apps.doctors.models import (
    DocumentType,
    PractitionerType,
    RegistrationBody,
    VerificationStatus,
)

from .models import CareKey, Prescription
from .services import ClinicalAccessDenied, _care_key, _data_keyring, _refuse_admin


class PrescriptionError(Exception):
    """The prescription can't be written as it stands. The message says why."""


MEDICAL_REGISTERS = (RegistrationBody.NMC, RegistrationBody.STATE_COUNCIL)
PRESCRIBING_STATUSES = (BookingStatus.CONFIRMED, BookingStatus.COMPLETED)
CATEGORIES = {
    "O": "List O: over-the-counter, any session",
    "A": "List A: needs a video session",
    "B": "List B: follow-up sessions only",
}


def _aad(prescription_id: Any) -> str:
    return f"clinical.Prescription:{prescription_id}"


def _now() -> datetime.datetime:
    return timezone.now()


# --- Who may prescribe -------------------------------------------------------------------


def _doctor_for(user: Any, booking: Booking, request: HttpRequest | None) -> None:
    _refuse_admin(user, "prescriptions", booking, request)
    if user.role != "doctor" or booking.doctor.user_id != user.pk:
        raise ClinicalAccessDenied


def prescriber_problems(booking: Booking, *, at: datetime.datetime | None = None) -> list[str]:
    """Everything that stops this booking's doctor prescribing for it now. Empty means
    they may. Messages are shown to the doctor."""
    at = at or _now()
    profile = booking.doctor
    problems: list[str] = []
    if profile.verification_status != VerificationStatus.APPROVED or not profile.user.is_active:
        problems.append("Your profile must be verified and active to prescribe.")
    if profile.practitioner_type != PractitionerType.PSYCHIATRIST:
        problems.append(
            "Only psychiatrists (registered medical practitioners) can prescribe medicines."
        )
    if profile.registration_body not in MEDICAL_REGISTERS or not profile.registration_number:
        problems.append(
            "Prescribing needs a registration with the National Medical Commission or a state "
            "medical council on your verified profile."
        )
    current = set(profile.documents.filter(is_current=True).values_list("doc_type", flat=True))
    if DocumentType.REGISTRATION_CERTIFICATE not in current:
        problems.append("Your registration certificate is missing from your profile.")
    if DocumentType.SIGNATURE not in current:
        problems.append("Upload your signature in Your profile → Documents to prescribe.")
    if booking.status not in PRESCRIBING_STATUSES:
        problems.append("Prescriptions can only be written for sessions that took place.")
    elif at < booking.start_at:
        problems.append("You can write a prescription once the session has started.")
    elif at > booking.end_at + datetime.timedelta(hours=settings.PRESCRIPTION_WINDOW_HOURS):
        problems.append(
            f"Prescriptions can be written up to {settings.PRESCRIPTION_WINDOW_HOURS} hours "
            "after the session. Book a follow-up to prescribe again."
        )
    client = booking.client
    if not client.is_active or client.deleted_at:
        problems.append("This client's account is closed.")
    elif not client.date_of_birth or client.sex not in Sex.values:
        problems.append(
            "The client hasn't added their date of birth and sex yet. Ask them to add these "
            "in Account; they're required on a prescription."
        )
    return problems


def is_follow_up(booking: Booking) -> bool:
    return Booking.objects.filter(
        doctor_id=booking.doctor_id,
        client_id=booking.client_id,
        status=BookingStatus.COMPLETED,
        start_at__lt=booking.start_at,
    ).exists()


# --- Checking the medicines --------------------------------------------------------------


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def blocked_in(name: str) -> BlockedMedicine | None:
    """The blocked medicine this name contains, if any (whole words, any case)."""
    words = _words(name)
    for blocked in BlockedMedicine.objects.all():
        parts = _words(blocked.name)
        if parts and parts <= words:
            return blocked
    return None


def check_medicines(booking: Booking, medicines: list[dict[str, Any]]) -> None:
    if not medicines:
        raise PrescriptionError("Add at least one medicine.")
    follow_up = is_follow_up(booking)
    for item in medicines:
        name = item["name"]
        blocked = blocked_in(name)
        if blocked is not None:
            raise PrescriptionError(
                f"{name} can't be prescribed by teleconsultation "
                f"({blocked.reason or 'controlled medicine'}). The client needs an in-person "
                "consultation for it."
            )
        category = item["category"]
        if category == "A" and booking.session_type != "video":
            raise PrescriptionError(
                f"{name} is a List A medicine, which needs a video consultation. "
                "This was a chat session."
            )
        if category == "B" and not follow_up:
            raise PrescriptionError(
                f"{name} is a List B medicine, which can only be added in a follow-up "
                "consultation. This is the client's first session with you."
            )


# --- Writing and reading -------------------------------------------------------------------


def issue(
    user: Any,
    booking: Booking,
    data: dict[str, Any],
    *,
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    _doctor_for(user, booking, request)
    problems = prescriber_problems(booking)
    if problems:
        raise PrescriptionError(problems[0])
    if not data.get("confirm_generic_and_not_controlled"):
        raise PrescriptionError(
            "Confirm that you prescribed by generic name and that nothing here is a Schedule X "
            "or NDPS medicine."
        )
    check_medicines(booking, data["medicines"])

    supersedes = None
    if data.get("supersedes"):
        supersedes = (
            Prescription.objects.filter(
                pk=data["supersedes"],
                author_id=booking.doctor_id,
                care_key__client_id=booking.client_id,
            )
            .exclude(superseded_by__isnull=False)
            .first()
        )
        if supersedes is None:
            raise PrescriptionError("That prescription can't be corrected here.")

    client = booking.client
    profile = booking.doctor
    content = {
        "patient": {
            "name": client.full_name,
            "age": age_on(client.date_of_birth, timezone.localdate()),
            "sex": client.sex,
        },
        "diagnosis": data["diagnosis"],
        "medicines": data["medicines"],
        "advice": data.get("advice", ""),
        "follow_up": data.get("follow_up", ""),
    }
    care_key = _care_key(booking.client_id, booking.doctor_id)
    prescription = Prescription(
        care_key=care_key,
        booking=booking,
        author=profile,
        supersedes=supersedes,
        session_type=booking.session_type,
        consult_kind=(
            Prescription.ConsultKind.FOLLOW_UP
            if is_follow_up(booking)
            else Prescription.ConsultKind.FIRST
        ),
        prescriber_name=profile.user.full_name,
        prescriber_qualification=profile.qualification,
        registration_body=profile.registration_body,
        registration_number=profile.registration_number,
    )
    prescription.body = _data_keyring(care_key).encrypt_text(
        json.dumps(content), _aad(prescription.id)
    )
    prescription.save()
    audit(
        "prescription.correct" if supersedes else "prescription.create",
        request=request,
        actor=user,
        target=prescription,
        metadata={"count": len(data["medicines"])},
    )
    return view(prescription, content)


def _content(prescription: Prescription, care_key: CareKey) -> dict[str, Any]:
    return json.loads(
        _data_keyring(care_key).decrypt_text(prescription.body, _aad(prescription.id))
    )


def view(prescription: Prescription, content: dict[str, Any]) -> dict[str, Any]:
    superseded = Prescription.objects.filter(supersedes=prescription).exists()
    return {
        "id": str(prescription.id),
        "booking_id": str(prescription.booking_id),
        "created_at": prescription.created_at,
        "supersedes": str(prescription.supersedes_id) if prescription.supersedes_id else None,
        "superseded": superseded,
        "session_type": prescription.session_type,
        "consult_kind": prescription.consult_kind,
        "prescriber": {
            "name": prescription.prescriber_name,
            "qualification": prescription.prescriber_qualification,
            "registration_body": prescription.registration_body,
            "registration_number": prescription.registration_number,
        },
        **content,
    }


def _party(user: Any, booking: Booking, request: HttpRequest | None) -> str:
    _refuse_admin(user, "prescriptions", booking, request)
    if user.role == "doctor" and booking.doctor.user_id == user.pk:
        return "doctor"
    if user.role == "client" and booking.client_id == user.pk:
        return "client"
    raise ClinicalAccessDenied


def for_booking(
    user: Any, booking: Booking, *, request: HttpRequest | None = None
) -> list[dict[str, Any]]:
    """This booking's prescriptions, for its doctor or its client."""
    _party(user, booking, request)
    items = list(Prescription.objects.filter(booking=booking).select_related("care_key"))
    if not items:
        return []
    keyring_owner = items[0].care_key
    if not keyring_owner.wrapped_dek:  # crypto-shredded after erasure
        return []
    audit(
        "prescription.read",
        request=request,
        actor=user,
        target=booking,
        metadata={"count": len(items)},
    )
    return [view(p, _content(p, p.care_key)) for p in items]


def one_for(
    user: Any, prescription_id: Any, *, request: HttpRequest | None = None
) -> tuple[Prescription, dict[str, Any]]:
    _refuse_admin(user, "prescriptions", None, request)
    p = (
        Prescription.objects.select_related("care_key", "booking__doctor", "author__user")
        .filter(pk=prescription_id)
        .first()
    )
    if p is None or not p.care_key.wrapped_dek:
        raise ClinicalAccessDenied
    _party(user, p.booking, request)
    return p, _content(p, p.care_key)


def export_for_client(user: Any) -> list[dict[str, Any]]:
    """For the client's own DPDP data copy (apps.clinical.services.export_for_client)."""
    out = []
    for p in (
        Prescription.objects.filter(care_key__client=user)
        .exclude(care_key__wrapped_dek="")
        .select_related("care_key")
    ):
        out.append({**view(p, _content(p, p.care_key)), "created_at": p.created_at.isoformat()})
    return out


# --- PDF ------------------------------------------------------------------------------------


def render_pdf(prescription: Prescription, content: dict[str, Any]) -> bytes:
    """The prescription in the format the Telemedicine Practice Guidelines ask for."""
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Image,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    from apps.doctors.models import DoctorDocument
    from core import storage

    styles = getSampleStyleSheet()
    small = styles["Normal"].clone("small", fontSize=8, leading=10, textColor=colors.grey)
    body = styles["Normal"]
    h = styles["Heading3"]

    def p(text: str, style: Any = body) -> Paragraph:
        return Paragraph(escape(text).replace("\n", "<br/>"), style)

    registers = {
        RegistrationBody.NMC: "National Medical Commission",
        RegistrationBody.STATE_COUNCIL: "State Medical Council",
    }
    register = registers.get(prescription.registration_body, prescription.registration_body)
    issued = timezone.localtime(prescription.created_at)
    patient = content["patient"]
    sex = dict(Sex.choices).get(patient["sex"], patient["sex"])
    mode = "Video" if prescription.session_type == "video" else "Chat"
    kind = dict(Prescription.ConsultKind.choices)[prescription.consult_kind]

    story: list[Any] = [
        p("MindCare · Teleconsultation prescription", styles["Title"]),
        p(
            f"{prescription.prescriber_name}, {prescription.prescriber_qualification}\n"
            f"Registration: {register}, no. {prescription.registration_number}"
        ),
        Spacer(1, 4 * mm),
        Table(
            [
                ["Patient", patient["name"], "Date", issued.strftime("%d %b %Y, %I:%M %p IST")],
                ["Age / Sex", f"{patient['age']} / {sex}", "Consultation", f"{mode}, {kind}"],
            ],
            colWidths=[25 * mm, 60 * mm, 28 * mm, 62 * mm],
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                    ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            ),
        ),
        Spacer(1, 4 * mm),
        p("Diagnosis / provisional diagnosis", h),
        p(content["diagnosis"]),
        p("Rx", h),
    ]
    rows = [["Medicine (generic)", "Strength", "Dose & frequency", "Duration", "Instructions"]]
    for m in content["medicines"]:
        rows.append(
            [
                p(m["name"]),
                p(m.get("strength", "")),
                p(f"{m['dose']}, {m['frequency']}"),
                p(m["duration"]),
                p(m.get("instructions", "")),
            ]
        )
    story.append(
        Table(
            rows,
            colWidths=[45 * mm, 22 * mm, 40 * mm, 22 * mm, 46 * mm],
            repeatRows=1,
            style=TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d8efee")),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            ),
        )
    )
    if content.get("advice"):
        story += [p("Advice", h), p(content["advice"])]
    if content.get("follow_up"):
        story += [p("Follow-up", h), p(content["follow_up"])]

    signature = (
        DoctorDocument.objects.filter(
            doctor_id=prescription.author_id, doc_type=DocumentType.SIGNATURE, is_current=True
        )
        .order_by("-uploaded_at")
        .first()
    )
    story.append(Spacer(1, 8 * mm))
    if signature is not None:
        image = storage.read_decrypted(signature.storage_name, signature.aad)
        story.append(Image(io.BytesIO(image), width=45 * mm, height=18 * mm, kind="proportional"))
    story += [
        p(f"{prescription.prescriber_name}, Reg. no. {prescription.registration_number}"),
        Spacer(1, 6 * mm),
        p(
            f"Prescription ID {prescription.id}. Issued through MindCare by teleconsultation "
            "under the Telemedicine Practice Guidelines. "
            + (
                f"This replaces prescription {prescription.supersedes_id}. "
                if prescription.supersedes_id
                else ""
            )
            + "In an emergency call 112 or Tele-MANAS 14416.",
            small,
        ),
    ]

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Prescription",
        author="MindCare",
    ).build(story)
    return buffer.getvalue()


def pdf_for(user: Any, prescription_id: Any, *, request: HttpRequest | None = None) -> bytes:
    prescription, content = one_for(user, prescription_id, request=request)
    audit("prescription.pdf", request=request, actor=user, target=prescription)
    return render_pdf(prescription, content)
