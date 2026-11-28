"""Minimal Google OAuth and Calendar client (standard library only).

Scope: calendar.events only, the narrowest scope that can create and delete events.
Tokens and response bodies are never logged. Tests replace get_google() with a fake.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/calendar.events"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - public endpoint, not a secret
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/{calendar}/events"
TIMEOUT_SECONDS = 15


class GoogleError(Exception):
    """Google was unreachable or refused. Retried later."""


class GoogleAuthRevoked(GoogleError):
    """The doctor removed MindCare's access in their Google account."""


def configured() -> bool:
    return bool(
        settings.GOOGLE_OAUTH_CLIENT_ID
        and settings.GOOGLE_OAUTH_CLIENT_SECRET
        and settings.GOOGLE_OAUTH_REDIRECT_URI
    )


def auth_url(state: str) -> str:
    query = urllib.parse.urlencode(
        {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "response_type": "code",
            "scope": SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "false",
            "state": state,
        }
    )
    return f"{AUTH_URL}?{query}"


class GoogleClient:
    def _call(
        self,
        method: str,
        url: str,
        *,
        form: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        token: str | None = None,
    ) -> Any:
        headers: dict[str, str] = {}
        data: bytes | None = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(  # noqa: S310 - fixed https Google endpoints
            url, data=data, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:  # noqa: S310
                raw = res.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 400 and url == TOKEN_URL:
                try:
                    reason = json.loads(exc.read() or b"{}").get("error", "")
                except ValueError:
                    reason = ""
                if reason == "invalid_grant":
                    raise GoogleAuthRevoked("invalid_grant") from exc
            if exc.code in (404, 410) and method == "DELETE":
                return {}  # already gone
            logger.warning("Google %s failed with HTTP %s", method, exc.code)
            raise GoogleError(f"Google returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            logger.warning("Google %s failed: %s", method, type(exc).__name__)
            raise GoogleError("Google unreachable") from exc

    def _client_form(self) -> dict[str, str]:
        return {
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
        }

    def exchange_code(self, code: str) -> dict[str, Any]:
        return self._call(
            "POST",
            TOKEN_URL,
            form={
                **self._client_form(),
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            },
        )

    def access_token(self, refresh_token: str) -> str:
        res = self._call(
            "POST",
            TOKEN_URL,
            form={
                **self._client_form(),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        return str(res["access_token"])

    def insert_event(self, access_token: str, calendar_id: str, body: dict[str, Any]) -> str:
        url = EVENTS_URL.format(calendar=urllib.parse.quote(calendar_id, safe=""))
        return str(self._call("POST", url, body=body, token=access_token)["id"])

    def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None:
        url = EVENTS_URL.format(calendar=urllib.parse.quote(calendar_id, safe=""))
        self._call("DELETE", f"{url}/{urllib.parse.quote(event_id, safe='')}", token=access_token)

    def revoke(self, token: str) -> None:
        self._call("POST", REVOKE_URL, form={"token": token})


def get_google() -> Any:
    return GoogleClient()
