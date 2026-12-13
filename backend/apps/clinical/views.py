"""Doctors' private notes. Only the writing doctor can read them; admins never can."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import Http404, HttpResponse
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking
from core.permissions import IsClient, IsDoctor, IsSessionParty

from . import prescriptions, services


class NoteSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=settings.CLINICAL_NOTE_MAX_CHARS)


class _NotesView(APIView):
    permission_classes = [IsDoctor]

    def handle_exception(self, exc: Exception) -> Any:
        if isinstance(exc, services.ClinicalAccessDenied):
            exc = Http404()
        return super().handle_exception(exc)


def _booking(booking_id: str) -> Booking:
    booking = Booking.objects.select_related("doctor__user").filter(pk=booking_id).first()
    if booking is None:
        raise Http404
    return booking


class BookingNotesView(_NotesView):
    def get(self, request: Request, booking_id: str) -> Response:
        return Response(
            services.notes_for_booking_client(request.user, _booking(booking_id), request=request)
        )

    def post(self, request: Request, booking_id: str) -> Response:
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = services.add_note(
            request.user, _booking(booking_id), serializer.validated_data["body"], request=request
        )
        return Response(note, status=201)


class NoteAmendView(_NotesView):
    def post(self, request: Request, note_id: str) -> Response:
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        original = services.note_for_amend(request.user, note_id)
        if original.booking is None:
            raise Http404
        note = services.add_note(
            request.user,
            original.booking,
            serializer.validated_data["body"],
            amends=original,
            request=request,
        )
        return Response(note, status=201)


# --- Prescriptions (decision of 2026-12-13) ----------------------------------------------


class MedicineSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)  # generic name
    strength = serializers.CharField(max_length=40, required=False, allow_blank=True)
    dose = serializers.CharField(max_length=60)
    frequency = serializers.CharField(max_length=60)
    duration = serializers.CharField(max_length=40)
    instructions = serializers.CharField(max_length=200, required=False, allow_blank=True)
    category = serializers.ChoiceField(choices=sorted(prescriptions.CATEGORIES))


class PrescriptionSerializer(serializers.Serializer):
    diagnosis = serializers.CharField(max_length=500)
    medicines = MedicineSerializer(many=True, min_length=1, max_length=15)
    advice = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    follow_up = serializers.CharField(max_length=200, required=False, allow_blank=True)
    supersedes = serializers.UUIDField(required=False)
    confirm_generic_and_not_controlled = serializers.BooleanField()


class _PrescriptionView(APIView):
    def handle_exception(self, exc: Exception) -> Any:
        if isinstance(exc, services.ClinicalAccessDenied):
            exc = Http404()
        return super().handle_exception(exc)


def _booking_full(booking_id: str) -> Booking:
    booking = Booking.objects.select_related("doctor__user", "client").filter(pk=booking_id).first()
    if booking is None:
        raise Http404
    return booking


class DoctorPrescriptionsView(_PrescriptionView):
    """The booking's doctor: whether they may prescribe (and why not), and what they wrote."""

    permission_classes = [IsDoctor]

    def get(self, request: Request, booking_id: str) -> Response:
        booking = _booking_full(booking_id)
        items = prescriptions.for_booking(request.user, booking, request=request)
        problems = prescriptions.prescriber_problems(booking)
        return Response(
            {
                # Only psychiatrists ever prescribe; other doctors aren't shown the form.
                "psychiatrist": booking.doctor.practitioner_type == "psychiatrist",
                "eligible": not problems,
                "problems": problems,
                "session_type": booking.session_type,
                "follow_up": prescriptions.is_follow_up(booking),
                "categories": prescriptions.CATEGORIES,
                "results": items,
            }
        )

    def post(self, request: Request, booking_id: str) -> Response:
        serializer = PrescriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            created = prescriptions.issue(
                request.user, _booking_full(booking_id), serializer.validated_data, request=request
            )
        except prescriptions.PrescriptionError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(created, status=201)


class ClientPrescriptionsView(_PrescriptionView):
    permission_classes = [IsClient]

    def get(self, request: Request, booking_id: str) -> Response:
        return Response(
            prescriptions.for_booking(request.user, _booking_full(booking_id), request=request)
        )


class PrescriptionPdfView(_PrescriptionView):
    """The PDF, for the prescription's doctor or client. Never cached, never emailed."""

    permission_classes = [IsSessionParty]

    def get(self, request: Request, prescription_id: str) -> HttpResponse:
        pdf = prescriptions.pdf_for(request.user, prescription_id, request=request)
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="mindcare-prescription.pdf"'
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response
