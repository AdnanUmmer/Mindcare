"""Bookings and money: holds, double-booking, payment, cancellation fees, completion.

Money rules (PRD §5 and decisions of 2026-11-28):
- Client pays the full fee up front. Razorpay Route moves the doctor's share
  (fee minus commission) to their linked account ON HOLD at payment.
- The hold is released when the session completes, or when a cancellation fee is
  kept. MindCare's commission also applies to cancellation fees.
- Refunds come back to the client; the doctor's held share is reversed to match.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

import pytest
from django.core.management import call_command

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus
from apps.payments.models import Payment, Refund, RouteTransfer

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import (
    CHAT_FEE,
    LINKED_ACCOUNT,
    VIDEO_FEE,
    at,
    book,
    checkout_signature,
    pay,
    slot_day,
    webhook_signature,
)

pytestmark = pytest.mark.django_db

COMMISSION = 1500  # platform default, 15%


def doctor_share(charge: int, bps: int = COMMISSION) -> int:
    return charge - charge * bps // 10000


@pytest.fixture
def client_api(as_role: Any) -> Any:
    client, _ = as_role(Role.CLIENT, display_name="Asha")
    return client


@pytest.fixture
def doctor(bookable_doctor: Any) -> Any:
    return bookable_doctor()


@pytest.fixture
def paid(client_api: Any, doctor: Any, gateway: Any) -> dict[str, Any]:
    """A confirmed, paid video booking at 10:00 IST on slot_day()."""
    res = book(client_api, doctor, at(slot_day(), 10))
    assert res.status_code == 201, res.content
    confirmed = pay(client_api, gateway, res)
    assert confirmed.status_code == 200, confirmed.content
    return confirmed.json()


# --- Creating a booking ----------------------------------------------------------------


def test_booking_creates_hold_and_razorpay_order(
    client_api: Any, doctor: Any, gateway: Any
) -> None:
    res = book(client_api, doctor, at(slot_day(), 10))
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["booking"]["status"] == "pending_payment"
    assert body["booking"]["fee_paise"] == VIDEO_FEE
    assert body["checkout"]["amount"] == VIDEO_FEE
    assert body["checkout"]["currency"] == "INR"
    assert body["checkout"]["key_id"].startswith("rzp_test_")
    # Razorpay only ever sees the booking ID: no names, no doctor, no session type.
    [order] = gateway.named("create_order")
    assert order["notes"] == {"booking_id": body["booking"]["id"]}
    assert order["amount"] == VIDEO_FEE
    booking = Booking.objects.get(pk=body["booking"]["id"])
    assert booking.commission_bps == COMMISSION
    assert booking.end_at - booking.start_at == datetime.timedelta(minutes=50)
    assert booking.hold_expires_at is not None
    assert AuditLog.objects.filter(action="booking.create", target_id=str(booking.id)).exists()


def test_unpaid_booking_can_be_paid_later(client_api: Any, doctor: Any, gateway: Any) -> None:
    created = book(client_api, doctor, at(slot_day(), 10)).json()
    detail = client_api.get(f"/api/v1/client/bookings/{created['booking']['id']}/").json()
    assert detail["checkout"] == created["checkout"]
    pay(client_api, gateway, book(client_api, doctor, at(slot_day(), 11)))
    paid = client_api.get("/api/v1/client/bookings/").json()
    assert [b["checkout"] is None for b in paid if b["status"] == "confirmed"] == [True]


def test_chat_booking_uses_chat_fee(client_api: Any, doctor: Any, gateway: Any) -> None:
    res = book(client_api, doctor, at(slot_day(), 11), kind="chat")
    assert res.json()["booking"]["fee_paise"] == CHAT_FEE


def test_fee_and_commission_are_snapshotted(client_api: Any, doctor: Any, gateway: Any) -> None:
    doctor.commission_bps_override = 1000
    doctor.save()
    booking_id = book(client_api, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    doctor.fee_video_paise = 99900
    doctor.save()
    booking = Booking.objects.get(pk=booking_id)
    assert booking.fee_paise == VIDEO_FEE and booking.commission_bps == 1000


@pytest.mark.parametrize(
    "hour,minute,reason",
    [(9, 0, "outside hours"), (10, 30, "off the slot grid"), (13, 0, "window ends at 13:00")],
)
def test_only_real_slots_can_be_booked(
    client_api: Any, doctor: Any, gateway: Any, hour: int, minute: int, reason: str
) -> None:
    res = book(client_api, doctor, at(slot_day(), hour, minute))
    assert res.status_code == 400, reason
    assert gateway.named("create_order") == []


def test_lead_time_is_enforced(client_api: Any, doctor: Any, gateway: Any, clock: Any) -> None:
    clock(at(slot_day(), 9, 30))  # 30 minutes before a 10:00 slot
    assert book(client_api, doctor, at(slot_day(), 10)).status_code == 400
    assert book(client_api, doctor, at(slot_day(), 11)).status_code == 201


def test_unbookable_doctors(client_api: Any, bookable_doctor: Any, gateway: Any) -> None:
    no_account = bookable_doctor(linked_account=None)
    res = book(client_api, no_account, at(slot_day(), 10))
    assert res.status_code == 400
    assert "isn't taking bookings" in res.json()["detail"]
    suspended = bookable_doctor()
    suspended.verification_status = "suspended"
    suspended.save()
    assert book(client_api, suspended, at(slot_day(), 10)).status_code == 400


def test_session_type_must_be_offered(client_api: Any, doctor: Any, gateway: Any) -> None:
    doctor.fee_chat_paise = None
    doctor.save()
    assert book(client_api, doctor, at(slot_day(), 10), kind="chat").status_code == 400


def test_slot_held_during_checkout_cannot_be_double_booked(
    client_api: Any, doctor: Any, gateway: Any, as_role: Any
) -> None:
    assert book(client_api, doctor, at(slot_day(), 10)).status_code == 201
    other, _ = as_role(Role.CLIENT)
    res = book(other, doctor, at(slot_day(), 10))
    assert res.status_code == 409
    # And the held slot disappears from the public slot list.
    slots = other.get(
        f"/api/v1/doctors/{doctor.id}/slots/?session_type=video&from={slot_day()}&days=1"
    ).json()["slots"]
    assert [s[11:16] for s in slots] == ["11:00", "12:00"]


def test_expired_hold_frees_the_slot(
    client_api: Any, doctor: Any, gateway: Any, as_role: Any, clock: Any
) -> None:
    first = book(client_api, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    clock(at(slot_day() - datetime.timedelta(days=6), 9))  # well after the 10-minute hold
    other, _ = as_role(Role.CLIENT)
    assert book(other, doctor, at(slot_day(), 10)).status_code == 201
    assert Booking.objects.get(pk=first).status == BookingStatus.EXPIRED


def test_expire_holds_command(client_api: Any, doctor: Any, gateway: Any, clock: Any) -> None:
    booking_id = book(client_api, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    clock(at(slot_day() - datetime.timedelta(days=6), 9))
    call_command("expire_booking_holds")
    assert Booking.objects.get(pk=booking_id).status == BookingStatus.EXPIRED


def test_overlapping_times_with_different_starts_are_blocked(
    client_api: Any, doctor: Any, gateway: Any, as_role: Any
) -> None:
    """Extra hours can put slots off the usual grid (10:30 overlaps 10:00–10:50). The
    unique index can't see this; the locked overlap check must."""
    from apps.scheduling.models import AvailabilityException

    AvailabilityException.objects.create(
        doctor=doctor,
        date=slot_day(),
        kind="extra",
        start_time=datetime.time(10, 30),
        end_time=datetime.time(11, 20),
        offers_video=True,
        offers_chat=True,
    )
    pay(client_api, gateway, book(client_api, doctor, at(slot_day(), 10)))
    other, _ = as_role(Role.CLIENT)
    assert book(other, doctor, at(slot_day(), 10, 30)).status_code == 409


def test_client_cannot_overlap_their_own_sessions(
    client_api: Any, doctor: Any, bookable_doctor: Any, gateway: Any
) -> None:
    assert book(client_api, doctor, at(slot_day(), 10)).status_code == 201
    other_doctor = bookable_doctor()
    assert book(client_api, other_doctor, at(slot_day(), 10)).status_code == 409
    # Different start time, still overlapping, other doctor: the client lock catches it.
    third = bookable_doctor()
    from apps.scheduling.models import AvailabilityException

    AvailabilityException.objects.create(
        doctor=third,
        date=slot_day(),
        kind="extra",
        start_time=datetime.time(10, 30),
        end_time=datetime.time(11, 20),
        offers_video=True,
        offers_chat=True,
    )
    assert book(client_api, third, at(slot_day(), 10, 30)).status_code == 409


def test_limit_on_unpaid_holds(client_api: Any, doctor: Any, gateway: Any) -> None:
    assert book(client_api, doctor, at(slot_day(), 10)).status_code == 201
    assert book(client_api, doctor, at(slot_day(), 11)).status_code == 201
    res = book(client_api, doctor, at(slot_day(), 12))
    assert res.status_code == 400
    assert "unpaid" in res.json()["detail"]


def test_gateway_outage_leaves_no_hold(client_api: Any, doctor: Any, gateway: Any) -> None:
    gateway.fail_next = "create_order"
    res = book(client_api, doctor, at(slot_day(), 10))
    assert res.status_code == 503
    assert not Booking.objects.exists()


# --- Paying ---------------------------------------------------------------------------


def test_payment_confirms_and_holds_doctor_share(paid: dict[str, Any], gateway: Any) -> None:
    assert paid["status"] == "confirmed"
    booking = Booking.objects.get(pk=paid["id"])
    payment = Payment.objects.get(booking=booking)
    assert payment.status == "captured" and payment.amount_paise == VIDEO_FEE
    [transfer] = gateway.named("create_transfer")
    assert transfer["account"] == LINKED_ACCOUNT
    assert transfer["amount"] == doctor_share(VIDEO_FEE)  # ₹510 of ₹600
    assert transfer["on_hold"] is True
    assert transfer["notes"] == {"booking_id": str(booking.id)}
    rt = RouteTransfer.objects.get(payment=payment)
    assert rt.on_hold and rt.released_at is None


def test_bad_signature_is_rejected(client_api: Any, doctor: Any, gateway: Any) -> None:
    body = book(client_api, doctor, at(slot_day(), 10)).json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, VIDEO_FEE)
    res = client_api.post(
        f"/api/v1/client/bookings/{body['booking']['id']}/pay/",
        {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": checkout_signature(order_id, payment_id, secret="wrong"),
        },
        format="json",
    )
    assert res.status_code == 400
    assert Booking.objects.get(pk=body["booking"]["id"]).status == BookingStatus.PENDING_PAYMENT


def test_payment_for_another_order_is_rejected(client_api: Any, doctor: Any, gateway: Any) -> None:
    first = book(client_api, doctor, at(slot_day(), 10)).json()
    second = book(client_api, doctor, at(slot_day(), 11)).json()
    order_id = second["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, VIDEO_FEE)
    res = client_api.post(
        f"/api/v1/client/bookings/{first['booking']['id']}/pay/",
        {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": checkout_signature(order_id, payment_id),
        },
        format="json",
    )
    assert res.status_code == 400


def test_amount_mismatch_is_rejected(client_api: Any, doctor: Any, gateway: Any) -> None:
    body = book(client_api, doctor, at(slot_day(), 10)).json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, 100)  # ₹1, not ₹600
    res = client_api.post(
        f"/api/v1/client/bookings/{body['booking']['id']}/pay/",
        {
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": checkout_signature(order_id, payment_id),
        },
        format="json",
    )
    assert res.status_code == 400
    assert gateway.named("create_transfer") == []


def test_authorized_payment_is_captured(client_api: Any, doctor: Any, gateway: Any) -> None:
    res = pay(
        client_api, gateway, book(client_api, doctor, at(slot_day(), 10)), status="authorized"
    )
    assert res.json()["status"] == "confirmed"
    assert gateway.named("capture")[0]["amount"] == VIDEO_FEE


def test_paying_twice_is_idempotent(client_api: Any, doctor: Any, gateway: Any) -> None:
    res = book(client_api, doctor, at(slot_day(), 10))
    body = res.json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, VIDEO_FEE)
    data = {
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": checkout_signature(order_id, payment_id),
    }
    url = f"/api/v1/client/bookings/{body['booking']['id']}/pay/"
    assert client_api.post(url, data, format="json").status_code == 200
    assert client_api.post(url, data, format="json").status_code == 200
    assert len(gateway.named("create_transfer")) == 1
    assert Payment.objects.filter(status="captured").count() == 1


def test_late_payment_after_hold_expired_still_confirms_if_slot_free(
    client_api: Any, doctor: Any, gateway: Any, clock: Any
) -> None:
    res = book(client_api, doctor, at(slot_day(), 10))
    clock(at(slot_day() - datetime.timedelta(days=6), 9))
    call_command("expire_booking_holds")
    assert pay(client_api, gateway, res).json()["status"] == "confirmed"


def test_late_payment_for_a_taken_slot_is_refunded_in_full(
    client_api: Any, doctor: Any, gateway: Any, clock: Any, as_role: Any
) -> None:
    res = book(client_api, doctor, at(slot_day(), 10))
    clock(at(slot_day() - datetime.timedelta(days=6), 9))
    other, _ = as_role(Role.CLIENT)
    pay(other, gateway, book(other, doctor, at(slot_day(), 10)))
    late = pay(client_api, gateway, res)
    assert late.status_code == 409
    assert "refund" in late.json()["detail"]
    booking = Booking.objects.get(pk=res.json()["booking"]["id"])
    assert booking.status == BookingStatus.EXPIRED
    refunds = gateway.named("refund")
    assert [r["amount"] for r in refunds] == [VIDEO_FEE]
    # No transfer was ever made for the late payment.
    assert len(gateway.named("create_transfer")) == 1


# --- Webhooks -------------------------------------------------------------------------


def _webhook(api: Any, event: dict[str, Any], event_id: str = "evt_001") -> Any:
    body = json.dumps(event).encode()
    return api.post(
        "/api/v1/payments/razorpay/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=webhook_signature(body),
        HTTP_X_RAZORPAY_EVENT_ID=event_id,
    )


def _captured_event(payment_id: str, order_id: str, amount: int) -> dict[str, Any]:
    return {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": payment_id,
                    "order_id": order_id,
                    "amount": amount,
                    "status": "captured",
                    # Razorpay includes payer contact details; MindCare must not store them.
                    "email": "payer@example.test",
                    "contact": "+919999999999",
                }
            }
        },
    }


def test_webhook_confirms_when_the_browser_never_came_back(
    api: Any, client_api: Any, doctor: Any, gateway: Any
) -> None:
    body = book(client_api, doctor, at(slot_day(), 10)).json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, VIDEO_FEE)
    assert _webhook(api, _captured_event(payment_id, order_id, VIDEO_FEE)).status_code == 200
    booking = Booking.objects.get(pk=body["booking"]["id"])
    assert booking.status == BookingStatus.CONFIRMED
    assert len(gateway.named("create_transfer")) == 1


def test_webhook_is_idempotent_and_stores_no_payload(
    api: Any, client_api: Any, doctor: Any, gateway: Any
) -> None:
    from apps.payments.models import WebhookEvent

    body = book(client_api, doctor, at(slot_day(), 10)).json()
    order_id = body["checkout"]["order_id"]
    payment_id = gateway.pay(order_id, VIDEO_FEE)
    event = _captured_event(payment_id, order_id, VIDEO_FEE)
    assert _webhook(api, event, "evt_same").status_code == 200
    assert _webhook(api, event, "evt_same").status_code == 200
    assert len(gateway.named("create_transfer")) == 1
    stored = WebhookEvent.objects.get(event_id="evt_same")
    assert stored.event_type == "payment.captured" and stored.processed_at is not None
    fields = {f.name for f in WebhookEvent._meta.get_fields()}
    assert not fields & {"payload", "body", "data"}


def test_webhook_for_unknown_order_is_acknowledged(api: Any, gateway: Any) -> None:
    res = _webhook(api, _captured_event("pay_x", "order_unknown", 100))
    assert res.status_code == 200


def test_webhook_payment_failed_marks_payment(
    api: Any, client_api: Any, doctor: Any, gateway: Any
) -> None:
    body = book(client_api, doctor, at(slot_day(), 10)).json()
    event = {
        "event": "payment.failed",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_failed00000001",
                    "order_id": body["checkout"]["order_id"],
                    "amount": VIDEO_FEE,
                    "status": "failed",
                }
            }
        },
    }
    assert _webhook(api, event).status_code == 200
    booking = Booking.objects.get(pk=body["booking"]["id"])
    assert booking.status == BookingStatus.PENDING_PAYMENT  # can still retry until the hold ends
    assert Payment.objects.get(booking=booking).status == "failed"


# --- Client cancellation (CancellationRule v1: 24h free, 1–24h 50%, <1h 100%) ----------


@pytest.mark.parametrize(
    "hours_before,fee_bps",
    [(48, 0), (24.5, 0), (23, 5000), (1.5, 5000), (0.5, 10000)],
)
def test_client_cancellation_fees(
    client_api: Any,
    paid: dict[str, Any],
    gateway: Any,
    clock: Any,
    hours_before: float,
    fee_bps: int,
) -> None:
    start = at(slot_day(), 10)
    clock(start - datetime.timedelta(hours=hours_before))
    quote = client_api.get(f"/api/v1/client/bookings/{paid['id']}/cancel-quote/").json()
    fee = VIDEO_FEE * fee_bps // 10000
    assert quote == {"fee_paise": fee, "refund_paise": VIDEO_FEE - fee}

    res = client_api.post(f"/api/v1/client/bookings/{paid['id']}/cancel/")
    assert res.status_code == 200, res.content
    assert res.json()["status"] == "cancelled_client"
    assert res.json()["cancellation_fee_paise"] == fee

    refunds = [r["amount"] for r in gateway.named("refund")]
    assert refunds == ([VIDEO_FEE - fee] if fee < VIDEO_FEE else [])
    # The doctor's held share is cut to their share of the fee, then released.
    held = doctor_share(VIDEO_FEE)
    keep = doctor_share(fee)
    reversals = [r["amount"] for r in gateway.named("reverse_transfer")]
    assert reversals == ([held - keep] if held > keep else [])
    released = gateway.named("release_transfer")
    assert len(released) == (1 if keep > 0 else 0)
    booking = Booking.objects.get(pk=paid["id"])
    assert booking.settled_at is not None


def test_cancelling_an_unpaid_hold_is_free(client_api: Any, doctor: Any, gateway: Any) -> None:
    booking_id = book(client_api, doctor, at(slot_day(), 10)).json()["booking"]["id"]
    res = client_api.post(f"/api/v1/client/bookings/{booking_id}/cancel/")
    assert res.status_code == 200
    assert res.json()["cancellation_fee_paise"] == 0
    assert gateway.named("refund") == []


def test_cannot_cancel_after_start(client_api: Any, paid: dict[str, Any], clock: Any) -> None:
    clock(at(slot_day(), 10, 5))
    assert client_api.post(f"/api/v1/client/bookings/{paid['id']}/cancel/").status_code == 409


def test_cancellation_uses_rule_in_force_when_booked(
    client_api: Any, paid: dict[str, Any], gateway: Any, clock: Any, as_role: Any
) -> None:
    admin, _ = as_role(Role.ADMIN)
    admin.post("/api/v1/admin/cancellation-rules/", {"partial_fee_bps": 9000}, format="json")
    clock(at(slot_day(), 10) - datetime.timedelta(hours=5))
    res = client_api.post(f"/api/v1/client/bookings/{paid['id']}/cancel/")
    assert res.json()["cancellation_fee_paise"] == VIDEO_FEE // 2  # still 50%


def test_refund_outage_can_be_retried(
    client_api: Any, paid: dict[str, Any], gateway: Any, clock: Any
) -> None:
    clock(at(slot_day(), 10) - datetime.timedelta(days=3))
    gateway.fail_next = "refund"
    res = client_api.post(f"/api/v1/client/bookings/{paid['id']}/cancel/")
    assert res.status_code == 200  # the cancellation itself stands
    booking = Booking.objects.get(pk=paid["id"])
    assert booking.status == BookingStatus.CANCELLED_CLIENT and booking.settled_at is None
    call_command("retry_settlements")
    booking.refresh_from_db()
    assert booking.settled_at is not None
    assert [r["amount"] for r in gateway.named("refund")] == [VIDEO_FEE]
    assert Refund.objects.filter(payment__booking=booking).count() == 1


# --- Doctor actions --------------------------------------------------------------------


def _doctor_client(as_role: Any, doctor: Any) -> Any:
    from rest_framework.test import APIClient

    from .conftest import login

    return login(APIClient(), doctor.user)


def test_doctor_cancellation_refunds_in_full(
    as_role: Any, paid: dict[str, Any], doctor: Any, gateway: Any
) -> None:
    doc = _doctor_client(as_role, doctor)
    res = doc.post(
        f"/api/v1/doctor/bookings/{paid['id']}/cancel/", {"reason_code": "unwell"}, format="json"
    )
    assert res.status_code == 200, res.content
    assert res.json()["status"] == "cancelled_doctor"
    assert [r["amount"] for r in gateway.named("refund")] == [VIDEO_FEE]
    assert [r["amount"] for r in gateway.named("reverse_transfer")] == [doctor_share(VIDEO_FEE)]
    assert gateway.named("release_transfer") == []


def test_doctor_cancel_reason_is_a_code_not_free_text(
    as_role: Any, paid: dict[str, Any], doctor: Any, gateway: Any
) -> None:
    doc = _doctor_client(as_role, doctor)
    res = doc.post(
        f"/api/v1/doctor/bookings/{paid['id']}/cancel/",
        {"reason_code": "client told me about their depression"},
        format="json",
    )
    assert res.status_code == 400


def test_doctor_marks_completed_after_end_releases_share(
    as_role: Any, paid: dict[str, Any], doctor: Any, gateway: Any, clock: Any
) -> None:
    doc = _doctor_client(as_role, doctor)
    url = f"/api/v1/doctor/bookings/{paid['id']}/complete/"
    clock(at(slot_day(), 10, 30))
    assert doc.post(url).status_code == 409  # not over yet
    clock(at(slot_day(), 10, 55))
    res = doc.post(url)
    assert res.status_code == 200
    assert res.json()["status"] == "completed"
    assert len(gateway.named("release_transfer")) == 1
    assert gateway.named("refund") == [] and gateway.named("reverse_transfer") == []


def test_client_no_show_keeps_fee(
    as_role: Any, paid: dict[str, Any], doctor: Any, gateway: Any, clock: Any
) -> None:
    doc = _doctor_client(as_role, doctor)
    clock(at(slot_day(), 11))
    res = doc.post(f"/api/v1/doctor/bookings/{paid['id']}/no-show/")
    assert res.status_code == 200
    assert res.json()["status"] == "no_show_client"
    assert gateway.named("refund") == []
    assert len(gateway.named("release_transfer")) == 1


def test_auto_complete_after_24_hours(paid: dict[str, Any], gateway: Any, clock: Any) -> None:
    clock(at(slot_day(), 11) + datetime.timedelta(hours=23))
    call_command("complete_past_bookings")
    assert Booking.objects.get(pk=paid["id"]).status == BookingStatus.CONFIRMED
    clock(at(slot_day(), 11) + datetime.timedelta(hours=25))
    call_command("complete_past_bookings")
    booking = Booking.objects.get(pk=paid["id"])
    assert booking.status == BookingStatus.COMPLETED
    assert len(gateway.named("release_transfer")) == 1
    assert AuditLog.objects.filter(action="booking.auto_complete", actor__isnull=True).exists()


def test_doctor_list_shows_display_name_only(
    as_role: Any, paid: dict[str, Any], doctor: Any
) -> None:
    doc = _doctor_client(as_role, doctor)
    [item] = doc.get("/api/v1/doctor/bookings/").json()
    assert item["client_name"] == "Asha"
    text = json.dumps(item)
    client = Booking.objects.get(pk=paid["id"]).client
    assert client.email not in text and client.phone not in text and client.full_name not in text
    assert "fee_paise" in item and "payment" not in item


def test_client_view_never_shows_doctor_contact(
    client_api: Any, paid: dict[str, Any], doctor: Any
) -> None:
    text = json.dumps(client_api.get(f"/api/v1/client/bookings/{paid['id']}/").json())
    assert doctor.user.email not in text and doctor.user.phone not in text
    assert doctor.user.full_name in text


# --- Admin ----------------------------------------------------------------------------


def test_admin_client_view_lists_their_sessions_without_session_content(
    as_role: Any, paid: dict[str, Any], make_user: Any, bookable_doctor: Any
) -> None:
    client = Booking.objects.get(pk=paid["id"]).client
    admin, _ = as_role(Role.ADMIN)
    res = admin.get(f"/api/v1/admin/clients/{client.id}/")
    assert res.status_code == 200
    sessions = res.json()["bookings"]
    assert [s["id"] for s in sessions] == [paid["id"]]
    assert set(sessions[0]) == {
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
    }
    other = make_user(Role.CLIENT)  # another client's history stays separate
    assert admin.get(f"/api/v1/admin/clients/{other.id}/").json()["bookings"] == []


def test_admin_fee_override_refunds_the_difference(
    as_role: Any, client_api: Any, paid: dict[str, Any], gateway: Any, clock: Any
) -> None:
    clock(at(slot_day(), 10) - datetime.timedelta(minutes=30))
    client_api.post(f"/api/v1/client/bookings/{paid['id']}/cancel/")  # 100% fee
    admin, _ = as_role(Role.ADMIN)
    url = f"/api/v1/admin/bookings/{paid['id']}/fee-override/"
    assert admin.post(url, {"fee_paise": 20000}, format="json").status_code == 400  # no reason
    assert (
        admin.post(url, {"fee_paise": VIDEO_FEE + 1, "reason": "x"}, format="json").status_code
        == 400
    )
    res = admin.post(url, {"fee_paise": 20000, "reason": "Network outage"}, format="json")
    assert res.status_code == 200, res.content
    assert res.json()["cancellation_fee_paise"] == 20000
    assert [r["amount"] for r in gateway.named("refund")] == [VIDEO_FEE - 20000]
    log = AuditLog.objects.get(action="booking.fee_override")
    assert log.metadata["amount_paise"] == 20000
    assert "Network" not in json.dumps(log.metadata)


def test_admin_override_only_on_charged_bookings(as_role: Any, paid: dict[str, Any]) -> None:
    admin, _ = as_role(Role.ADMIN)
    res = admin.post(
        f"/api/v1/admin/bookings/{paid['id']}/fee-override/",
        {"fee_paise": 0, "reason": "goodwill"},
        format="json",
    )
    assert res.status_code == 409  # still confirmed: nothing has been charged as a fee yet


def test_admin_outcome_for_unmarked_session(
    as_role: Any, paid: dict[str, Any], gateway: Any, clock: Any
) -> None:
    admin, _ = as_role(Role.ADMIN)
    url = f"/api/v1/admin/bookings/{paid['id']}/outcome/"
    clock(at(slot_day(), 9))
    assert (
        admin.post(url, {"outcome": "completed", "reason": "x"}, format="json").status_code == 409
    )
    clock(at(slot_day(), 12))
    assert admin.post(url, {"outcome": "completed"}, format="json").status_code == 400
    res = admin.post(
        url, {"outcome": "completed", "reason": "Doctor confirmed by email"}, format="json"
    )
    assert res.status_code == 200
    assert res.json()["status"] == "completed"


def test_admin_booking_list_has_no_contact_details(
    as_role: Any, paid: dict[str, Any], doctor: Any
) -> None:
    admin, _ = as_role(Role.ADMIN)
    items = admin.get("/api/v1/admin/bookings/?status=confirmed").json()
    assert [i["id"] for i in items] == [paid["id"]]
    text = json.dumps(admin.get(f"/api/v1/admin/bookings/{paid['id']}/").json())
    client = Booking.objects.get(pk=paid["id"]).client
    assert client.email not in text and client.phone not in text
    assert doctor.user.email not in text
    assert AuditLog.objects.filter(action="booking.admin_view").exists()


def test_admin_sets_linked_account_with_validation(as_role: Any, make_user: Any) -> None:
    admin, _ = as_role(Role.ADMIN)
    doc = make_user(Role.DOCTOR).doctor_profile
    url = f"/api/v1/admin/doctors/{doc.id}/practice/"
    assert admin.patch(url, {"razorpay_account_id": "bank 1234"}, format="json").status_code == 400
    res = admin.patch(url, {"razorpay_account_id": LINKED_ACCOUNT}, format="json")
    assert res.status_code == 200
    doc.refresh_from_db()
    assert doc.razorpay_account_id == LINKED_ACCOUNT


def test_public_doctor_says_whether_bookable(client_api: Any, bookable_doctor: Any) -> None:
    yes = bookable_doctor()
    no = bookable_doctor(linked_account=None)
    assert client_api.get(f"/api/v1/doctors/{yes.id}/").json()["accepts_bookings"] is True
    assert client_api.get(f"/api/v1/doctors/{no.id}/").json()["accepts_bookings"] is False
