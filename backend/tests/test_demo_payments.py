"""Demo payments (MINDCARE_DEMO_PAYMENTS): the full booking flow with no money moving."""

from __future__ import annotations

import datetime
from typing import Any

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.bookings.models import Booking, BookingStatus
from apps.payments.demo_gateway import DEMO_SIGNATURE, demo_payment_id

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, book, slot_day
from .conftest import login

pytestmark = pytest.mark.django_db


@pytest.fixture
def demo(settings: Any) -> None:
    settings.MINDCARE_DEMO_PAYMENTS = True


def pay_demo(client: APIClient, res: Any) -> Any:
    body = res.json()
    order = body["checkout"]["order_id"]
    return client.post(
        f"/api/v1/client/bookings/{body['booking']['id']}/pay/",
        {
            "razorpay_order_id": order,
            "razorpay_payment_id": demo_payment_id(order),
            "razorpay_signature": DEMO_SIGNATURE,
        },
        format="json",
    )


def test_demo_booking_confirms_without_razorpay(
    demo: None, make_user: Any, bookable_doctor: Any
) -> None:
    doctor = bookable_doctor()
    client = login(APIClient(), make_user(Role.CLIENT))
    res = book(client, doctor, at(slot_day(), 10))
    assert res.status_code == 201 and res.json()["checkout"]["demo"] is True
    paid = pay_demo(client, res)
    assert paid.status_code == 200, paid.content
    assert Booking.objects.get().status == BookingStatus.CONFIRMED
    # It can be cancelled and "refunded" too.
    booking = Booking.objects.get()
    cancel = client.post(f"/api/v1/client/bookings/{booking.id}/cancel/")
    assert cancel.status_code == 200


def test_demo_signature_is_refused_when_demo_payments_are_off(
    settings: Any, make_user: Any, bookable_doctor: Any, gateway: Any
) -> None:
    settings.MINDCARE_DEMO_PAYMENTS = False
    doctor = bookable_doctor()
    client = login(APIClient(), make_user(Role.CLIENT))
    res = book(client, doctor, at(slot_day(), 10))
    assert res.json()["checkout"]["demo"] is False
    assert pay_demo(client, res).status_code == 400
    assert Booking.objects.get().status == BookingStatus.PENDING_PAYMENT


def test_slots_show_taken_times(demo: None, make_user: Any, bookable_doctor: Any) -> None:
    doctor = bookable_doctor()
    client = login(APIClient(), make_user(Role.CLIENT))
    pay_demo(client, book(client, doctor, at(slot_day(), 11)))
    day = slot_day()
    res = (
        APIClient()
        .get(
            f"/api/v1/doctors/{doctor.id}/slots/",
            {"session_type": "video", "from": day.isoformat(), "days": 1},
        )
        .json()
    )
    taken = [datetime.datetime.fromisoformat(s) for s in res["taken"]]
    free = [datetime.datetime.fromisoformat(s) for s in res["slots"]]
    assert taken == [at(day, 11)]
    assert at(day, 10) in free and at(day, 11) not in free
