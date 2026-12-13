"""Thin Razorpay client (Orders, Payments, Refunds, Route transfers).

Uses only the standard library. Request and response bodies are never logged: payment
entities include the payer's email and phone. Tests swap get_gateway() for a fake.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 15


class GatewayError(Exception):
    """Razorpay was unreachable or refused the request. Safe to show as a generic error."""


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    if settings.MINDCARE_DEMO_PAYMENTS:
        from .demo_gateway import DEMO_SIGNATURE, demo_payment_id

        expected = demo_payment_id(order_id)
        return bool(expected) and signature == DEMO_SIGNATURE and payment_id == expected
    secret = settings.RAZORPAY_KEY_SECRET
    if not secret or not signature:
        return False
    expected = hmac.new(
        secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(body: bytes, signature: str) -> bool:
    secret = settings.RAZORPAY_WEBHOOK_SECRET
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


class RazorpayGateway:
    def __init__(self) -> None:
        self.base = settings.RAZORPAY_API_BASE
        key = f"{settings.RAZORPAY_KEY_ID}:{settings.RAZORPAY_KEY_SECRET}".encode()
        self._auth = "Basic " + base64.b64encode(key).decode()

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
            raise GatewayError("Razorpay keys are not configured")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(  # noqa: S310 - fixed https base URL from settings
            self.base + path,
            data=data,
            method=method,
            headers={"Authorization": self._auth, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:  # noqa: S310
                return json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            # Log the status only. The body can echo payer details.
            logger.warning(
                "Razorpay %s %s failed with HTTP %s", method, path.split("/")[1], exc.code
            )
            raise GatewayError(f"Razorpay returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            logger.warning(
                "Razorpay %s %s failed: %s", method, path.split("/")[1], type(exc).__name__
            )
            raise GatewayError("Razorpay unreachable") from exc

    def create_order(self, *, amount: int, receipt: str, notes: dict[str, str]) -> dict[str, Any]:
        return self._request(
            "POST",
            "/orders",
            {"amount": amount, "currency": "INR", "receipt": receipt, "notes": notes},
        )

    def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        return self._request("GET", f"/payments/{payment_id}")

    def capture(self, payment_id: str, amount: int) -> dict[str, Any]:
        return self._request(
            "POST", f"/payments/{payment_id}/capture", {"amount": amount, "currency": "INR"}
        )

    def refund(self, payment_id: str, amount: int, notes: dict[str, str]) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/payments/{payment_id}/refund",
            {"amount": amount, "speed": "normal", "notes": notes},
        )

    def create_transfer(
        self, payment_id: str, *, account: str, amount: int, on_hold: bool, notes: dict[str, str]
    ) -> dict[str, Any]:
        res = self._request(
            "POST",
            f"/payments/{payment_id}/transfers",
            {
                "transfers": [
                    {
                        "account": account,
                        "amount": amount,
                        "currency": "INR",
                        "notes": notes,
                        "on_hold": 1 if on_hold else 0,
                    }
                ]
            },
        )
        items = res.get("items") or []
        if not items:
            raise GatewayError("Razorpay returned no transfer")
        return items[0]

    def release_transfer(self, transfer_id: str) -> dict[str, Any]:
        return self._request("PATCH", f"/transfers/{transfer_id}", {"on_hold": 0})

    def reverse_transfer(self, transfer_id: str, amount: int) -> dict[str, Any]:
        return self._request("POST", f"/transfers/{transfer_id}/reversals", {"amount": amount})


def get_gateway() -> Any:
    if settings.MINDCARE_DEMO_PAYMENTS:
        from .demo_gateway import DemoGateway

        return DemoGateway()
    return RazorpayGateway()
