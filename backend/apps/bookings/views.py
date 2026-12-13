from __future__ import annotations

from django.conf import settings
from django.db.models import QuerySet
from django.http import Http404
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.payments import gateway as gw
from apps.payments import services as payments
from core.permissions import IsAdmin, IsClient, IsDoctor

from . import services
from .models import Booking, BookingStatus
from .serializers import (
    AdminBookingDetailSerializer,
    AdminBookingSerializer,
    ClientBookingSerializer,
    CreateBookingSerializer,
    DoctorBookingSerializer,
    DoctorCancelSerializer,
    FeeOverrideSerializer,
    OutcomeSerializer,
    VerifyPaymentSerializer,
)


def _error(exc: services.BookingError) -> Response:
    return Response({"detail": str(exc)}, status=exc.status_code)


def _with_money(qs: QuerySet[Booking]) -> QuerySet[Booking]:
    return qs.select_related("doctor__user", "client").prefetch_related(
        "payments__refunds", "payments__transfer"
    )


# --- Client --------------------------------------------------------------------------


def _own(request: Request, booking_id: str) -> Booking:
    booking = _with_money(Booking.objects.filter(pk=booking_id, client=request.user)).first()
    if booking is None:
        raise Http404
    return booking


class ClientBookingListView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request) -> Response:
        services.expire_stale_holds(Booking.objects.filter(client=request.user))
        qs = _with_money(Booking.objects.filter(client=request.user)).order_by("-start_at")
        return Response(ClientBookingSerializer(qs, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = CreateBookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            booking, payment = services.create_booking(
                client=request.user,
                doctor_id=data["doctor"],
                session_type=data["session_type"],
                start_at=data["start_at"],
                request=request,
            )
        except services.BookingError as exc:
            return _error(exc)
        return Response(
            {
                "booking": ClientBookingSerializer(_own(request, booking.pk)).data,
                "checkout": {
                    "key_id": settings.RAZORPAY_KEY_ID,
                    "order_id": payment.razorpay_order_id,
                    "amount": payment.amount_paise,
                    "currency": payment.currency,
                    "demo": settings.MINDCARE_DEMO_PAYMENTS,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class ClientBookingDetailView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request, booking_id: str) -> Response:
        return Response(ClientBookingSerializer(_own(request, booking_id)).data)


class ClientPayView(APIView):
    """Razorpay Checkout's success handler posts here. The webhook is the backup."""

    permission_classes = [IsClient]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _own(request, booking_id)
        serializer = VerifyPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        try:
            result = payments.verify_and_capture(
                booking, d["razorpay_order_id"], d["razorpay_payment_id"], d["razorpay_signature"]
            )
        except payments.PaymentRejected as exc:
            return Response({"detail": str(exc)}, status=400)
        except gw.GatewayError:
            return Response(
                {
                    "detail": "We're checking your payment with the bank. This page will update "
                    "shortly. Please don't pay again."
                },
                status=503,
            )
        if result == "refunded":
            return Response(
                {
                    "detail": "Sorry, this time was booked by someone else before your payment "
                    "arrived. We've started a full refund."
                },
                status=409,
            )
        return Response(ClientBookingSerializer(_own(request, booking_id)).data)


class ClientCancelQuoteView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request, booking_id: str) -> Response:
        booking = _own(request, booking_id)
        try:
            fee = services.cancellation_fee(booking)
        except services.BookingError as exc:
            return _error(exc)
        paid = booking.fee_paise if booking.status == BookingStatus.CONFIRMED else 0
        return Response({"fee_paise": fee, "refund_paise": paid - fee})


class ClientCancelView(APIView):
    permission_classes = [IsClient]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _own(request, booking_id)
        try:
            services.cancel_by_client(booking, request=request)
        except services.BookingError as exc:
            return _error(exc)
        return Response(ClientBookingSerializer(_own(request, booking_id)).data)


# --- Doctor --------------------------------------------------------------------------


def _doctor_booking(request: Request, booking_id: str) -> Booking:
    booking = (
        Booking.objects.select_related("client", "doctor__user", "cancellation_rule")
        .filter(pk=booking_id, doctor__user=request.user)
        .exclude(status__in=[BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED])
        .first()
    )
    if booking is None:
        raise Http404
    return booking


class DoctorBookingListView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        # Unpaid holds and expired holds aren't the doctor's concern.
        qs = (
            Booking.objects.select_related("client")
            .filter(doctor__user=request.user)
            .exclude(status__in=[BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED])
            .order_by("start_at")
        )
        return Response(DoctorBookingSerializer(qs, many=True).data)


class DoctorCancelView(APIView):
    permission_classes = [IsDoctor]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _doctor_booking(request, booking_id)
        serializer = DoctorCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            booking = services.cancel_by_doctor(
                booking, reason_code=serializer.validated_data["reason_code"], request=request
            )
        except services.BookingError as exc:
            return _error(exc)
        return Response(DoctorBookingSerializer(booking).data)


class _DoctorOutcomeView(APIView):
    permission_classes = [IsDoctor]
    outcome = ""

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _doctor_booking(request, booking_id)
        try:
            booking = services.mark_outcome(
                booking, outcome=self.outcome, actor=request.user, request=request
            )
        except services.BookingError as exc:
            return _error(exc)
        return Response(DoctorBookingSerializer(booking).data)


class DoctorCompleteView(_DoctorOutcomeView):
    outcome = BookingStatus.COMPLETED


class DoctorNoShowView(_DoctorOutcomeView):
    outcome = BookingStatus.NO_SHOW_CLIENT


# --- Admin ---------------------------------------------------------------------------


def _admin_booking(booking_id: str) -> Booking:
    booking = _with_money(Booking.objects.filter(pk=booking_id)).first()
    if booking is None:
        raise Http404
    return booking


class AdminBookingListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        qs = _with_money(Booking.objects.all()).order_by("-start_at")
        wanted = request.query_params.get("status")
        if wanted in BookingStatus.values:
            qs = qs.filter(status=wanted)
        items = list(qs[:200])
        audit("booking.admin_list", request=request, metadata={"count": len(items)})
        return Response(AdminBookingSerializer(items, many=True).data)


class AdminBookingDetailView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request, booking_id: str) -> Response:
        booking = _admin_booking(booking_id)
        audit("booking.admin_view", request=request, target=booking)
        return Response(AdminBookingDetailSerializer(booking).data)


class AdminFeeOverrideView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _admin_booking(booking_id)
        serializer = FeeOverrideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.override_fee(
                booking,
                fee_paise=serializer.validated_data["fee_paise"],
                reason=serializer.validated_data["reason"],
                admin=request.user,
                request=request,
            )
        except services.BookingError as exc:
            return _error(exc)
        return Response(AdminBookingDetailSerializer(_admin_booking(booking_id)).data)


class AdminOutcomeView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, booking_id: str) -> Response:
        booking = _admin_booking(booking_id)
        serializer = OutcomeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            services.mark_outcome(
                booking,
                outcome=serializer.validated_data["outcome"],
                actor=request.user,
                reason=serializer.validated_data["reason"],
                action="booking.admin_outcome",
                request=request,
            )
        except services.BookingError as exc:
            return _error(exc)
        return Response(AdminBookingDetailSerializer(_admin_booking(booking_id)).data)
