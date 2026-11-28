"""Reviews (PRD §3). Defaults: one per completed session, within 30 days of the end, no
editing. Public view is anonymous and shows the month only, so a review can't be matched
to a session time."""

from __future__ import annotations

import datetime
from typing import Any

from django.db.models import Avg, Count
from django.http import Http404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.bookings.models import Booking, BookingStatus
from apps.doctors.models import DoctorProfile
from apps.scheduling import services as scheduling
from core.permissions import IsAdmin, IsClient, IsDoctor, PublicDirectory

from .models import Review

REVIEW_WINDOW = datetime.timedelta(days=30)


class ReviewInput(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    text = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class HideInput(serializers.Serializer):
    reason = serializers.CharField(max_length=1000)


def public_view(r: Review) -> dict[str, Any]:
    return {
        "author": "Verified client",
        "rating": r.rating,
        "text": r.text,
        "month": r.created_at.strftime("%Y-%m"),
    }


def visible(qs: Any) -> Any:
    return qs.filter(hidden_at__isnull=True)


def rating_summary(doctor: DoctorProfile) -> dict[str, Any]:
    agg = visible(doctor.reviews.all()).aggregate(avg=Avg("rating"), n=Count("id"))
    return {
        "rating_average": round(float(agg["avg"]), 1) if agg["avg"] is not None else None,
        "review_count": agg["n"],
    }


def can_review(booking: Booking) -> bool:
    return (
        booking.status == BookingStatus.COMPLETED
        and scheduling._now() <= booking.end_at + REVIEW_WINDOW
        and not Review.objects.filter(booking=booking).exists()
    )


def own_review(booking: Booking) -> dict[str, Any] | None:
    r = Review.objects.filter(booking=booking).first()
    if r is None:
        return None
    return {
        "rating": r.rating,
        "text": r.text,
        "hidden": r.hidden_at is not None,
        "created_at": r.created_at,
    }


class ClientReviewView(APIView):
    permission_classes = [IsClient]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = Booking.objects.filter(pk=booking_id, client=request.user).first()
        if booking is None:
            raise Http404
        data = ReviewInput(data=request.data)
        data.is_valid(raise_exception=True)
        if Review.objects.filter(booking=booking).exists():
            return Response({"detail": "You've already reviewed this session."}, status=409)
        if booking.status != BookingStatus.COMPLETED:
            return Response({"detail": "Only completed sessions can be reviewed."}, status=409)
        if scheduling._now() > booking.end_at + REVIEW_WINDOW:
            return Response(
                {"detail": "Reviews can be left up to 30 days after a session."}, status=409
            )
        review = Review.objects.create(
            booking=booking,
            client=request.user,
            doctor=booking.doctor,
            rating=data.validated_data["rating"],
            text=data.validated_data["text"].strip(),
        )
        audit("review.create", request=request, target=review)
        return Response(own_review(booking), status=201)


class PublicDoctorReviewsView(APIView):
    """Open to visitors (decision of 2026-11-28). Reviews show 'Verified client' and a
    month only, never who wrote them."""

    permission_classes = [PublicDirectory]
    throttle_scope = "directory"

    def get(self, request: Request, doctor_id: str) -> Response:
        from apps.clients.views import _approved_or_404

        doctor = _approved_or_404(doctor_id)
        items = visible(doctor.reviews.all())[:50]
        return Response({**rating_summary(doctor), "results": [public_view(r) for r in items]})


class DoctorOwnReviewsView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        items = visible(Review.objects.filter(doctor__user=request.user))[:200]
        return Response([public_view(r) for r in items])


class AdminReviewListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        qs = Review.objects.select_related("doctor__user")
        hidden = request.query_params.get("hidden")
        if hidden in ("true", "false"):
            qs = qs.filter(hidden_at__isnull=hidden == "false")
        items = list(qs[:200])
        audit("review.admin_list", request=request, metadata={"count": len(items)})
        return Response(
            [
                {
                    "booking_id": str(r.booking_id),
                    "doctor_id": str(r.doctor_id),
                    "doctor_name": r.doctor.user.full_name,
                    "rating": r.rating,
                    "text": r.text,
                    "created_at": r.created_at,
                    "hidden": r.hidden_at is not None,
                    "hidden_reason": r.hidden_reason,
                }
                for r in items
            ]
        )


def _review(booking_id: str) -> Review:
    r = Review.objects.filter(booking_id=booking_id).first()
    if r is None:
        raise Http404
    return r


class AdminHideReviewView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, booking_id: str) -> Response:
        review = _review(booking_id)
        data = HideInput(data=request.data)
        data.is_valid(raise_exception=True)
        Review.objects.filter(pk=review.pk).update(
            hidden_at=scheduling._now(),
            hidden_by=request.user,
            hidden_reason=data.validated_data["reason"],
        )
        audit("review.hide", request=request, target=review)
        return Response({"hidden": True})


class AdminUnhideReviewView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, booking_id: str) -> Response:
        review = _review(booking_id)
        Review.objects.filter(pk=review.pk).update(hidden_at=None, hidden_by=None, hidden_reason="")
        audit("review.unhide", request=request, target=review)
        return Response({"hidden": False})
