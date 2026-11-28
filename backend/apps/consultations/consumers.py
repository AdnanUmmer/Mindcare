"""Chat push over WebSocket. Messages are *sent* through the REST endpoint (CSRF and
the normal permission checks apply); this socket only delivers them live to the
booking's doctor and client. It never logs message content."""

from __future__ import annotations

from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django_otp import DEVICE_ID_SESSION_KEY
from django_otp.models import Device

from apps.audit.services import audit
from apps.bookings.models import Booking
from apps.clinical import services as clinical

from . import services


def _mfa_ok(user: Any, session: Any) -> bool:
    if not user.requires_mfa:
        return True
    persistent_id = session.get(DEVICE_ID_SESSION_KEY) if session is not None else None
    device = Device.from_persistent_id(persistent_id) if persistent_id else None
    return bool(device and device.user_id == user.pk and device.confirmed)


class SessionChatConsumer(AsyncJsonWebsocketConsumer):
    group: str = ""

    async def connect(self) -> None:
        booking_id = str(self.scope["url_route"]["kwargs"]["booking_id"])
        if not await self._authorise(booking_id):
            await self.close(code=4403)
            return
        self.group = services.group_name(booking_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    @database_sync_to_async
    def _authorise(self, booking_id: str) -> bool:
        user = self.scope.get("user")
        if not (user and user.is_authenticated and user.is_active and not user.deleted_at):
            return False
        if not _mfa_ok(user, self.scope.get("session")):
            return False
        booking = Booking.objects.select_related("doctor__user").filter(pk=booking_id).first()
        if booking is None:
            return False
        try:
            clinical.check_chat_party(user, booking)
        except clinical.ClinicalAccessDenied:
            return False
        if services.state(booking) == "closed":
            return False
        audit("chat.connect", actor=user, target=booking)
        return True

    async def disconnect(self, code: int) -> None:
        if self.group:
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive_json(self, content: Any, **kwargs: Any) -> None:
        # Sending goes through POST .../messages/ so it gets CSRF and permission checks.
        return None

    async def chat_message(self, event: dict[str, Any]) -> None:
        await self.send_json({"type": "message", "message": event["message"]})
