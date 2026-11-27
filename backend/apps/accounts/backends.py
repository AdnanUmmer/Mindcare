from __future__ import annotations

from typing import Any

from django.contrib.auth.backends import BaseBackend
from django.http import HttpRequest

from core.crypto import blind_index

from .models import User


class IdentifierBackend(BaseBackend):
    """Authenticate with email or Indian mobile number plus password."""

    def authenticate(
        self,
        request: HttpRequest | None,
        username: str | None = None,
        password: str | None = None,
        **kwargs: Any,
    ) -> User | None:
        if not username or not password:
            return None
        user = User.objects.get_by_identifier(username)
        if user is None:
            # Spend the same hashing time as a real check to blunt user enumeration.
            User().set_password(password)
            return None
        if user.check_password(password) and user.is_active and user.deleted_at is None:
            return user
        return None

    def get_user(self, user_id: Any) -> User | None:
        user = User.objects.filter(pk=user_id).first()
        if user and user.is_active and user.deleted_at is None:
            return user
        return None


def axes_username(request: HttpRequest, credentials: dict[str, Any] | None) -> str | None:
    """What django-axes records for lockouts: a keyed hash, never the identifier."""
    if not credentials or not credentials.get("username"):
        return None
    return blind_index(str(credentials["username"]).strip().lower(), "axes.username")
