from __future__ import annotations

import datetime
from typing import Any

from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from apps.doctors.models import PractitionerType
from core.crypto import email_index, normalise_email, normalise_phone, phone_index

from .models import Sex, User

MINIMUM_AGE = 18
# The policy versions the user is agreeing to. Bump when the documents change.
TERMS_VERSION = "2026-11-draft"
PRIVACY_VERSION = "2026-11-draft"

_DUPLICATE = "An account with these details already exists."


class _RegisterBase(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    phone = serializers.CharField(max_length=20)
    password = serializers.CharField(write_only=True, max_length=128)
    full_name = serializers.CharField(max_length=150)
    accept_terms = serializers.BooleanField()
    accept_privacy = serializers.BooleanField()

    def validate_email(self, value: str) -> str:
        try:
            value = normalise_email(value)
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid email address.") from exc
        if User.objects.filter(email_bidx=email_index(value)).exists():
            raise serializers.ValidationError(_DUPLICATE)
        return value

    def validate_phone(self, value: str) -> str:
        try:
            value = normalise_phone(value)
        except ValueError as exc:
            raise serializers.ValidationError("Enter a valid Indian mobile number.") from exc
        if User.objects.filter(phone_bidx=phone_index(value)).exists():
            raise serializers.ValidationError(_DUPLICATE)
        return value

    def validate_accept_terms(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("You need to accept the terms to continue.")
        return value

    def validate_accept_privacy(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("You need to accept the privacy policy to continue.")
        return value

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        candidate = User(full_name=attrs["full_name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except Exception as exc:  # django ValidationError → DRF error
            raise serializers.ValidationError(
                {"password": list(getattr(exc, "messages", []))}
            ) from exc
        return attrs


def age_on(born: datetime.date, day: datetime.date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def validate_adult_dob(value: datetime.date) -> datetime.date:
    """Clients must be 18+ (PRD §8). Shared by sign-up and the Account page."""
    age = age_on(value, timezone.localdate())
    if age < 0 or age > 120:
        raise serializers.ValidationError("Enter a valid date of birth.")
    if age < MINIMUM_AGE:
        # PRD §8: minors need guardian consent. That flow isn't built yet.
        raise serializers.ValidationError(
            "MindCare is for adults (18+) for now. If you're under 18 and need to talk to "
            "someone, please call Tele-MANAS on 14416."
        )
    return value


class ClientRegisterSerializer(_RegisterBase):
    display_name = serializers.CharField(max_length=60, required=False, allow_blank=True)
    date_of_birth = serializers.DateField()
    # Age and sex appear on prescriptions (decision of 2026-12-13).
    sex = serializers.ChoiceField(choices=Sex.choices)

    def validate_date_of_birth(self, value: datetime.date) -> datetime.date:
        return validate_adult_dob(value)


class DoctorRegisterSerializer(_RegisterBase):
    practitioner_type = serializers.ChoiceField(choices=PractitionerType.choices)


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, write_only=True)


class TokenSerializer(serializers.Serializer):
    token = serializers.RegexField(r"^[A-Za-z0-9]{6,16}$", max_length=16)


class MeSerializer(serializers.ModelSerializer):
    mfa_required = serializers.BooleanField(source="requires_mfa", read_only=True)
    mfa_enrolled = serializers.BooleanField(source="has_confirmed_mfa", read_only=True)
    mfa_verified = serializers.SerializerMethodField()
    email_verified = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "role",
            "email",
            "phone",
            "full_name",
            "display_name",
            "mfa_required",
            "mfa_enrolled",
            "mfa_verified",
            "email_verified",
            "date_of_birth",
            "sex",
        ]
        read_only_fields = fields

    def get_email_verified(self, user: User) -> bool:
        return user.email_verified_at is not None

    def get_mfa_verified(self, user: User) -> bool:
        return bool(getattr(user, "is_verified", lambda: False)())
