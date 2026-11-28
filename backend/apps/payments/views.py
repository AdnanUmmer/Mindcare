from __future__ import annotations

import json
import logging

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.parsers import BaseParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import gateway as gw
from . import services

logger = logging.getLogger(__name__)


class _RawParser(BaseParser):
    media_type = "*/*"

    def parse(self, stream, media_type=None, parser_context=None):  # type: ignore[no-untyped-def]
        return stream.read()


@method_decorator(csrf_exempt, name="dispatch")
class RazorpayWebhookView(APIView):
    """Razorpay server-to-server events. Authenticated by the HMAC signature on the raw
    body, not by a session. The body is never logged or stored."""

    permission_classes = [AllowAny]
    authentication_classes: list[type] = []
    parser_classes = [_RawParser]

    def post(self, request: Request) -> Response:
        body: bytes = request.body
        signature = request.headers.get("X-Razorpay-Signature", "")
        event_id = request.headers.get("X-Razorpay-Event-Id", "")[:64]
        if not event_id or not gw.verify_webhook_signature(body, signature):
            return Response({"detail": "Invalid signature."}, status=400)
        try:
            event = json.loads(body)
        except ValueError:
            return Response({"detail": "Invalid body."}, status=400)
        try:
            services.handle_webhook(event_id, event)
        except gw.GatewayError:
            # Not marked processed: Razorpay will retry the delivery.
            return Response({"detail": "Try again."}, status=503)
        return Response({"status": "ok"})
