"""An in-memory stand-in for Razorpay, used only by tests.

It records every call so tests can assert exactly what would be sent to Razorpay
(amounts, on_hold flags, and that notes carry nothing but booking IDs).
"""

from __future__ import annotations

import itertools
from typing import Any

from apps.payments.gateway import GatewayError


class FakeRazorpay:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.payments: dict[str, dict[str, Any]] = {}
        self.fail_next: str | None = None
        self._ids = itertools.count(1)

    def _id(self, prefix: str) -> str:
        return f"{prefix}_{next(self._ids):014d}"

    def _record(self, name: str, **kwargs: Any) -> None:
        if self.fail_next == name:
            self.fail_next = None
            raise GatewayError("simulated Razorpay outage")
        self.calls.append((name, kwargs))

    def named(self, name: str) -> list[dict[str, Any]]:
        return [kw for n, kw in self.calls if n == name]

    # --- the gateway interface -----------------------------------------------------

    def create_order(self, *, amount: int, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
        self._record("create_order", amount=amount, receipt=receipt, notes=notes)
        return {"id": self._id("order"), "amount": amount, "currency": "INR", "status": "created"}

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        self._record("fetch_payment", payment_id=payment_id)
        if payment_id not in self.payments:
            raise GatewayError("unknown payment")
        return dict(self.payments[payment_id])

    def capture(self, payment_id: str, amount: int) -> dict[str, Any]:
        self._record("capture", payment_id=payment_id, amount=amount)
        self.payments[payment_id]["status"] = "captured"
        return dict(self.payments[payment_id])

    def refund(self, payment_id: str, amount: int, notes: dict[str, str]) -> dict[str, Any]:
        self._record("refund", payment_id=payment_id, amount=amount, notes=notes)
        return {"id": self._id("rfnd"), "amount": amount, "status": "processed"}

    def create_transfer(
        self, payment_id: str, *, account: str, amount: int, on_hold: bool, notes: dict[str, str]
    ) -> dict[str, Any]:
        self._record(
            "create_transfer",
            payment_id=payment_id,
            account=account,
            amount=amount,
            on_hold=on_hold,
            notes=notes,
        )
        return {"id": self._id("trf"), "amount": amount, "on_hold": on_hold}

    def release_transfer(self, transfer_id: str) -> dict[str, Any]:
        self._record("release_transfer", transfer_id=transfer_id)
        return {"id": transfer_id, "on_hold": False}

    def reverse_transfer(self, transfer_id: str, amount: int) -> dict[str, Any]:
        self._record("reverse_transfer", transfer_id=transfer_id, amount=amount)
        return {"id": self._id("rvrsl"), "amount": amount}

    # --- helpers for tests ---------------------------------------------------------

    def pay(self, order_id: str, amount: int, status: str = "captured") -> str:
        """Simulate the client paying an order in Razorpay Checkout."""
        payment_id = self._id("pay")
        self.payments[payment_id] = {
            "id": payment_id,
            "order_id": order_id,
            "amount": amount,
            "currency": "INR",
            "status": status,
        }
        return payment_id
