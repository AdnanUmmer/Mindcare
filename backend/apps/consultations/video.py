"""100ms video (decision 2026-11-28). Standard library only.

- Rooms are created in the India region, one per booking, named by booking ID only.
- Each participant gets a short-lived app token (HS256 JWT) for that room and a role
  ("doctor" or "client") defined in the 100ms template. The template must have
  recording turned off.
- Nothing personal is sent: no names, no user IDs. Peers are labelled by role.
Tests replace get_video_gateway() with a fake.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)
TIMEOUT_SECONDS = 15


class VideoError(Exception):
    """100ms was unreachable or isn't configured."""


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign_jwt(claims: dict[str, Any], secret: str) -> str:
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url(json.dumps(claims, separators=(",", ":")).encode())
    signature = hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url(signature)}"


class HundredMsGateway:
    def _check(self) -> None:
        if not (settings.HMS_ACCESS_KEY and settings.HMS_APP_SECRET and settings.HMS_TEMPLATE_ID):
            raise VideoError("100ms is not configured")

    def _claims(self, kind: str, ttl: int, **extra: Any) -> dict[str, Any]:
        now = int(time.time())
        return {
            "access_key": settings.HMS_ACCESS_KEY,
            "type": kind,
            "version": 2,
            "iat": now,
            "nbf": now,
            "exp": now + ttl,
            "jti": str(uuid.uuid4()),
            **extra,
        }

    def create_room(self, name: str) -> str:
        self._check()
        token = sign_jwt(self._claims("management", 300), settings.HMS_APP_SECRET)
        body = json.dumps(
            {
                "name": name,
                "template_id": settings.HMS_TEMPLATE_ID,
                "region": settings.HMS_REGION,
            }
        ).encode()
        req = urllib.request.Request(  # noqa: S310 - fixed https base URL from settings
            f"{settings.HMS_API_BASE}/rooms",
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:  # noqa: S310
                return str(json.loads(res.read())["id"])
        except urllib.error.HTTPError as exc:
            logger.warning("100ms create room failed with HTTP %s", exc.code)
            raise VideoError(f"100ms returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as exc:
            logger.warning("100ms create room failed: %s", type(exc).__name__)
            raise VideoError("100ms unreachable") from exc

    def auth_token(self, *, room_id: str, role: str, peer_id: str, expires_in: int) -> str:
        self._check()
        claims = self._claims("app", expires_in, room_id=room_id, role=role, user_id=peer_id)
        return sign_jwt(claims, settings.HMS_APP_SECRET)


def get_video_gateway() -> Any:
    return HundredMsGateway()
