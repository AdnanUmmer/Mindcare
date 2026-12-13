"""User accounts.

One role per account. Contact and identity fields are encrypted at rest.
Email and phone are found through HMAC blind indexes, never by plaintext.
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django_otp.plugins.otp_totp.models import TOTPDevice

from core.crypto import email_index, normalise_email, normalise_phone, phone_index
from core.fields import EncryptedDateField, EncryptedTextField


class Role(models.TextChoices):
    CLIENT = "client", "Client"
    DOCTOR = "doctor", "Doctor"
    ADMIN = "admin", "Admin"


MFA_MANDATORY_ROLES = frozenset({Role.DOCTOR, Role.ADMIN})


class Sex(models.TextChoices):
    """Sex as recorded on prescriptions (Telemedicine Practice Guidelines). Clients only."""

    FEMALE = "female", "Female"
    MALE = "male", "Male"
    OTHER = "other", "Other"


class UserManager(BaseUserManager["User"]):
    def create_user(
        self,
        *,
        email: str,
        phone: str,
        password: str | None,
        role: str,
        full_name: str,
        display_name: str = "",
        date_of_birth: datetime.date | None = None,
        sex: str = "",
    ) -> User:
        if role not in Role.values:
            raise ValueError("invalid role")
        user = self.model(
            role=role, full_name=full_name.strip(), date_of_birth=date_of_birth, sex=sex
        )
        user.display_name = (display_name or full_name).strip()
        user.set_email(email)
        user.set_phone(phone)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, *args: Any, **kwargs: Any) -> User:
        raise NotImplementedError("Use `manage.py create_admin`. There are no superusers.")

    def get_by_identifier(self, identifier: str) -> User | None:
        """Find a user by email or Indian mobile number. Returns None if invalid/unknown."""
        identifier = identifier.strip()
        try:
            if "@" in identifier:
                return self.filter(email_bidx=email_index(identifier)).first()
            return self.filter(phone_bidx=phone_index(identifier)).first()
        except ValueError:
            return None


class User(AbstractBaseUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=16, choices=Role.choices)

    email = EncryptedTextField()
    email_bidx = models.CharField(max_length=64, unique=True)
    phone = EncryptedTextField()
    phone_bidx = models.CharField(max_length=64, unique=True)
    full_name = EncryptedTextField()
    display_name = EncryptedTextField(blank=True)
    date_of_birth = EncryptedDateField(null=True, blank=True)
    # Needed on prescriptions with age (decision of 2026-12-13). One of Sex; encrypted.
    sex = EncryptedTextField(blank=True)

    is_active = models.BooleanField(default=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email_bidx"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        indexes = [models.Index(fields=["role"])]

    def __str__(self) -> str:
        # Never include names or contact details: this can end up in logs.
        return f"User {self.pk} ({self.role})"

    def set_email(self, value: str) -> None:
        self.email = normalise_email(value)
        self.email_bidx = email_index(value)

    def set_phone(self, value: str) -> None:
        self.phone = normalise_phone(value)
        self.phone_bidx = phone_index(value)

    @property
    def has_confirmed_mfa(self) -> bool:
        return TOTPDevice.objects.devices_for_user(self, confirmed=True).exists()

    @property
    def requires_mfa(self) -> bool:
        return self.role in MFA_MANDATORY_ROLES or self.has_confirmed_mfa


class ConsentRecord(models.Model):
    """DPDP Act consent record. Append a new row for each grant or withdrawal."""

    class ConsentType(models.TextChoices):
        TERMS = "terms", "Terms of service"
        PRIVACY = "privacy", "Privacy policy and data processing"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="consents")
    consent_type = models.CharField(max_length=16, choices=ConsentType.choices)
    policy_version = models.CharField(max_length=32)
    granted_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "consent_type"])]

    def __str__(self) -> str:
        return f"{self.consent_type} v{self.policy_version}"
