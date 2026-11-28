from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from channels.security.websocket import WebsocketDenier
from django.conf import settings


class SameSiteOriginValidator:
    """Only accept WebSockets opened by our own site (blocks cross-site WebSocket
    hijacking). Allowed: CSRF_TRUSTED_ORIGINS (exact) and ALLOWED_HOSTS (by host)."""

    def __init__(self, application: Any) -> None:
        self.application = application

    def allowed(self, origin: str) -> bool:
        if not origin:
            return False
        if origin in settings.CSRF_TRUSTED_ORIGINS:
            return True
        host = urlparse(origin).hostname or ""
        return host in settings.ALLOWED_HOSTS

    async def __call__(self, scope: Any, receive: Any, send: Any) -> Any:
        origin = ""
        for name, value in scope.get("headers", []):
            if name == b"origin":
                origin = value.decode("latin1")
        if not self.allowed(origin):
            return await WebsocketDenier()(scope, receive, send)
        return await self.application(scope, receive, send)
