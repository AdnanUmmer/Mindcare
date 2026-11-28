"""Doctors' private notes. Only the writing doctor can read them; admins never can."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking
from core.permissions import IsDoctor

from . import services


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
