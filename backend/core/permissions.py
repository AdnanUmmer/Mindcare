"""Role and MFA permission classes.

Rules:
- Doctors and admins must pass MFA in the current session before any
  protected endpoint works. A password alone only reaches the MFA endpoints.
- Clients who have enrolled MFA (optional) are held to the same rule.
- Role checks are exact: an admin is not a doctor, a doctor is not a client.
"""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request


def _authenticated(user: Any) -> bool:
    return bool(user and user.is_authenticated and user.is_active and not user.deleted_at)


def mfa_satisfied(user: Any) -> bool:
    if not user.requires_mfa:
        return True
    return bool(getattr(user, "is_verified", lambda: False)())


class IsAuthenticatedPendingMFA(BasePermission):
    """Logged in with a password, whether or not MFA is done yet.

    Use only for MFA setup/verify, logout and "who am I".
    """

    message = "Please sign in."

    def has_permission(self, request: Request, view: Any) -> bool:
        return _authenticated(request.user)


class IsVerified(BasePermission):
    """Logged in and MFA-verified where MFA applies. The default for all endpoints."""

    message = "Please sign in and complete two-factor verification."

    def has_permission(self, request: Request, view: Any) -> bool:
        return _authenticated(request.user) and mfa_satisfied(request.user)


class _HasRole(IsVerified):
    role: str = ""

    def has_permission(self, request: Request, view: Any) -> bool:
        return super().has_permission(request, view) and request.user.role == self.role


class IsClient(_HasRole):
    role = "client"


class IsDoctor(_HasRole):
    role = "doctor"


class IsAdmin(_HasRole):
    role = "admin"


class PublicDirectory(BasePermission):
    """The public doctor directory (decision of 2026-11-28): approved doctors' public
    profiles, open times and reviews, readable by anyone, signed in or not. Views using
    this must serve only public profile data (never contact details) and be throttled."""

    def has_permission(self, request: Request, view: Any) -> bool:
        return request.method in ("GET", "HEAD", "OPTIONS") or getattr(view, "public_post", False)


class IsSessionParty(IsVerified):
    """A verified client or doctor. Whether they belong to *this* booking is checked by
    apps.clinical.services, which also refuses admins outright."""

    def has_permission(self, request: Request, view: Any) -> bool:
        return super().has_permission(request, view) and request.user.role in ("client", "doctor")
