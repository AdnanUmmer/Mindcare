from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.models import Booking
from apps.clinical import services as clinical
from core.permissions import IsSessionParty

from . import services, video


class MessageSerializer(serializers.Serializer):
    body = serializers.CharField(max_length=settings.CHAT_MESSAGE_MAX_CHARS)


def _booking(booking_id: str) -> Booking:
    booking = Booking.objects.select_related("doctor__user", "client").filter(pk=booking_id).first()
    if booking is None:
        raise Http404
    return booking


class _SessionView(APIView):
    permission_classes = [IsSessionParty]

    def handle_exception(self, exc: Exception) -> Any:
        # Someone else's booking looks exactly like a missing one.
        if isinstance(exc, clinical.ClinicalAccessDenied):
            exc = Http404()
        if isinstance(exc, services.SessionError):
            return Response({"detail": str(exc)}, status=exc.status_code)
        if isinstance(exc, video.VideoError):
            return Response(
                {"detail": "We couldn't start the video right now. Please try again shortly."},
                status=503,
            )
        return super().handle_exception(exc)


class SessionDetailView(_SessionView):
    def get(self, request: Request, booking_id: str) -> Response:
        return Response(services.summary(request.user, _booking(booking_id)))


class SessionJoinView(_SessionView):
    def post(self, request: Request, booking_id: str) -> Response:
        return Response(services.join(request.user, _booking(booking_id), request=request))


class SessionMessagesView(_SessionView):
    def get(self, request: Request, booking_id: str) -> Response:
        return Response(clinical.messages(request.user, _booking(booking_id), request=request))

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _booking(booking_id)
        serializer = MessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        message = services.send_chat(
            request.user, booking, serializer.validated_data["body"], request=request
        )
        return Response(message, status=201)
