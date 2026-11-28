"""Fake Razorpay for the browser tests (never used outside tests/e2e_server.py).

The browser's stubbed Checkout "pays" order_N as pay_N, so fetch_payment can derive the
order and amount from the payment ID without a shared store.
"""

from __future__ import annotations

from typing import Any

from .fake_gateway import FakeRazorpay


class E2ERazorpay(FakeRazorpay):
    def __init__(self) -> None:
        super().__init__()
        self.orders: dict[str, int] = {}

    def create_order(self, *, amount: int, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
        order = super().create_order(amount=amount, receipt=receipt, notes=notes)
        self.orders[order["id"]] = amount
        return order

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        order_id = "order_" + payment_id.removeprefix("pay_")
        if order_id not in self.orders:
            return super().fetch_payment(payment_id)
        return {
            "id": payment_id,
            "order_id": order_id,
            "amount": self.orders[order_id],
            "currency": "INR",
            "status": "captured",
        }
