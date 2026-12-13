"""Three views of a booking. None includes anyone's email or phone number."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from rest_framework import serializers

from apps.scheduling.services import SESSION_TYPES

from .models import Booking, BookingStatus, DoctorCancelReason

ENDED_WITH_FEE = (
    BookingStatus.CANCELLED_CLIENT,
    BookingStatus.CANCELLED_DOCTOR,
    BookingStatus.NO_SHOW_CLIENT,
)


def _refunded(booking: Booking) -> int:
    return sum(r.amount_paise for p in booking.payments.all() for r in p.refunds.all())


class CreateBookingSerializer(serializers.Serializer):
    doctor = serializers.UUIDField()
    session_type = serializers.ChoiceField(choices=SESSION_TYPES)
    start_at = serializers.DateTimeField()


class VerifyPaymentSerializer(serializers.Serializer):
    razorpay_order_id = serializers.RegexField(r"^order_[A-Za-z0-9]{6,32}$")
    razorpay_payment_id = serializers.RegexField(r"^pay_[A-Za-z0-9]{6,32}$")
    razorpay_signature = serializers.RegexField(r"^[a-f0-9]{64}$")


class DoctorCancelSerializer(serializers.Serializer):
    reason_code = serializers.ChoiceField(choices=DoctorCancelReason.choices)


class FeeOverrideSerializer(serializers.Serializer):
    fee_paise = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(max_length=1000)


class OutcomeSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(
        choices=[BookingStatus.COMPLETED, BookingStatus.NO_SHOW_CLIENT]
    )
    reason = serializers.CharField(max_length=1000)


class _Base(serializers.ModelSerializer):
    cancellation_fee_paise = serializers.SerializerMethodField()

    def get_cancellation_fee_paise(self, b: Booking) -> int | None:
        """What the client was charged for a cancellation or no-show. None otherwise."""
        return b.charge_paise if b.status in ENDED_WITH_FEE else None


class ClientBookingSerializer(_Base):
    doctor = serializers.SerializerMethodField()
    refund_paise = serializers.SerializerMethodField()
    checkout = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "doctor",
            "session_type",
            "start_at",
            "end_at",
            "status",
            "fee_paise",
            "cancellation_fee_paise",
            "refund_paise",
            "hold_expires_at",
            "checkout",
            "review",
            "can_review",
            "created_at",
        ]
        read_only_fields = fields

    review = serializers.SerializerMethodField()
    can_review = serializers.SerializerMethodField()

    def get_review(self, b: Booking) -> dict[str, Any] | None:
        from apps.reviews.views import own_review

        return own_review(b)

    def get_can_review(self, b: Booking) -> bool:
        from apps.reviews.views import can_review

        return can_review(b)

    def get_checkout(self, b: Booking) -> dict[str, Any] | None:
        """The open Razorpay order, so an unpaid booking can be paid from any device."""
        if b.status != BookingStatus.PENDING_PAYMENT:
            return None
        payment = max(b.payments.all(), key=lambda p: p.created_at, default=None)
        if payment is None or payment.status not in ("created", "failed"):
            return None
        return {
            "key_id": settings.RAZORPAY_KEY_ID,
            "order_id": payment.razorpay_order_id,
            "amount": payment.amount_paise,
            "currency": payment.currency,
            "demo": settings.MINDCARE_DEMO_PAYMENTS,
        }

    def get_doctor(self, b: Booking) -> dict[str, Any]:
        return {
            "id": str(b.doctor_id),
            "full_name": b.doctor.user.full_name,
            "practitioner_type": b.doctor.practitioner_type,
        }

    def get_refund_paise(self, b: Booking) -> int:
        return _refunded(b)


class DoctorBookingSerializer(_Base):
    """The doctor sees what the client asked to be called, never their full name or
    contact details."""

    client_name = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "client_name",
            "session_type",
            "start_at",
            "end_at",
            "status",
            "fee_paise",
            "cancellation_fee_paise",
        ]
        read_only_fields = fields

    def get_client_name(self, b: Booking) -> str:
        return b.client.display_name or "Client"


class AdminBookingSerializer(_Base):
    doctor_id = serializers.UUIDField(source="doctor.id", read_only=True)
    doctor_name = serializers.CharField(source="doctor.user.full_name", read_only=True)
    client_id = serializers.UUIDField(source="client.id", read_only=True)
    payment_status = serializers.SerializerMethodField()
    refund_paise = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id",
            "doctor_id",
            "doctor_name",
            "client_id",
            "session_type",
            "start_at",
            "end_at",
            "status",
            "fee_paise",
            "commission_bps",
            "cancellation_fee_paise",
            "refund_paise",
            "payment_status",
            "settled_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_payment_status(self, b: Booking) -> str | None:
        latest = max(b.payments.all(), key=lambda p: p.created_at, default=None)
        return latest.status if latest else None

    def get_refund_paise(self, b: Booking) -> int:
        return _refunded(b)


class AdminBookingDetailSerializer(AdminBookingSerializer):
    payments = serializers.SerializerMethodField()
    cancel_reason_code = serializers.CharField(read_only=True)
    fee_override_reason = serializers.CharField(read_only=True)
    outcome_reason = serializers.CharField(read_only=True)

    class Meta(AdminBookingSerializer.Meta):
        fields = [
            *AdminBookingSerializer.Meta.fields,
            "cancel_reason_code",
            "fee_override_reason",
            "outcome_reason",
            "payments",
        ]
        read_only_fields = fields

    def get_payments(self, b: Booking) -> list[dict[str, Any]]:
        out = []
        for p in b.payments.all():
            transfer = getattr(p, "transfer", None)
            out.append(
                {
                    "razorpay_order_id": p.razorpay_order_id,
                    "razorpay_payment_id": p.razorpay_payment_id,
                    "amount_paise": p.amount_paise,
                    "status": p.status,
                    "captured_at": p.captured_at,
                    "refunds": [
                        {
                            "razorpay_refund_id": r.razorpay_refund_id,
                            "amount_paise": r.amount_paise,
                            "reason_code": r.reason_code,
                            "status": r.status,
                            "created_at": r.created_at,
                        }
                        for r in p.refunds.all()
                    ],
                    "transfer": (
                        {
                            "razorpay_transfer_id": transfer.razorpay_transfer_id,
                            "amount_paise": transfer.amount_paise,
                            "reversed_paise": transfer.reversed_paise,
                            "on_hold": transfer.on_hold,
                            "released_at": transfer.released_at,
                        }
                        if transfer
                        else None
                    ),
                }
            )
        return out
