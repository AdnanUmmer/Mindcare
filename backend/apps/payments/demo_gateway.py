"""A stand-in for Razorpay on demo sites (MINDCARE_DEMO_PAYMENTS=true).

No money moves and nothing is sent anywhere. The browser shows a "confirm demo booking"
button instead of Razorpay Checkout, and posts a fixed demo signature with a payment ID
derived from the order, which verify_checkout_signature accepts only in demo mode.
"""

from __future__ import annotations

import uuid
from typing import Any

from .gateway import GatewayError

# Shaped like Razorpay's values so the normal payment endpoint accepts them.
DEMO_SIGNATURE = "0" * 64
_ORDER = "order_demo"
_PAYMENT = "pay_demo"


def demo_payment_id(order_id: str) -> str:
    """order_demoXXXX -> pay_demoXXXX. Empty for anything that isn't a demo order."""
    if not order_id.startswith(_ORDER):
        return ""
    return _PAYMENT + order_id.removeprefix(_ORDER)


class DemoGateway:
    def _new(self, prefix: str) -> str:
        return f"{prefix}_demo{uuid.uuid4().hex[:16]}"  # e.g. order_demo3f9a...

    def create_order(self, *, amount: int, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
        return {"id": self._new("order"), "amount": amount, "currency": "INR", "status": "created"}

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        from .models import Payment

        if not payment_id.startswith(_PAYMENT):
            raise GatewayError("not a demo payment")
        order_id = _ORDER + payment_id.removeprefix(_PAYMENT)
        payment = Payment.objects.filter(razorpay_order_id=order_id).first()
        if payment is None:
            raise GatewayError("unknown demo order")
        return {
            "id": payment_id,
            "order_id": order_id,
            "amount": payment.amount_paise,
            "currency": "INR",
            "status": "captured",
        }

    def capture(self, payment_id: str, amount: int) -> dict[str, Any]:
        return {**self.fetch_payment(payment_id), "status": "captured"}

    def refund(self, payment_id: str, amount: int, notes: dict[str, str]) -> dict[str, Any]:
        return {"id": self._new("rfnd"), "amount": amount, "status": "processed"}

    def create_transfer(
        self, payment_id: str, *, account: str, amount: int, on_hold: bool, notes: dict[str, str]
    ) -> dict[str, Any]:
        return {"id": self._new("trf"), "amount": amount, "on_hold": 1 if on_hold else 0}

    def release_transfer(self, transfer_id: str) -> dict[str, Any]:
        return {"id": transfer_id, "on_hold": 0}

    def reverse_transfer(self, transfer_id: str, amount: int) -> dict[str, Any]:
        return {"id": self._new("rvrsl"), "amount": amount}
