from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.catalog.models import Language, PlatformSettings, Specialty

from .models import (
    ALLOWED_BODIES,
    DoctorDocument,
    DoctorProfile,
    DoctorVerificationEvent,
    DocumentType,
    RegistrationBody,
    VerificationStatus,
)
from .services import CREDENTIAL_FIELDS, register_lookup_url


def _rupees(paise: int) -> str:
    return f"₹{paise / 100:,.0f}"


def fee_limits() -> dict[str, tuple[int, int]]:
    s = PlatformSettings.current()
    return {
        "fee_video_paise": (s.video_fee_floor_paise, s.video_fee_ceiling_paise),
        "fee_chat_paise": (s.chat_fee_floor_paise, s.chat_fee_ceiling_paise),
    }


def fee_errors(attrs: dict[str, Any]) -> dict[str, str]:
    """Fees must sit within the admin-set floor and ceiling (PRD §5)."""
    errors: dict[str, str] = {}
    for field, (floor, ceiling) in fee_limits().items():
        value = attrs.get(field)
        if value is not None and not floor <= value <= ceiling:
            errors[field] = f"Fee must be between {_rupees(floor)} and {_rupees(ceiling)}."
    return errors


class AdminPracticeSerializer(serializers.ModelSerializer):
    """PRD §6: admins edit fees (within limits), commission and languages. Nothing else."""

    languages = serializers.SlugRelatedField(
        many=True,
        slug_field="code",
        queryset=Language.objects.filter(is_active=True),
        required=False,
    )
    fee_video_paise = serializers.IntegerField(required=False, allow_null=True)
    fee_chat_paise = serializers.IntegerField(required=False, allow_null=True)
    commission_bps_override = serializers.IntegerField(
        required=False, allow_null=True, min_value=0, max_value=10000
    )
    # Razorpay Route linked account, created by the doctor's own KYC with Razorpay.
    razorpay_account_id = serializers.RegexField(
        r"^acc_[A-Za-z0-9]{14}$",
        required=False,
        allow_blank=True,
        error_messages={"invalid": "Enter a Razorpay linked account ID, like acc_XXXXXXXXXXXXXX."},
    )

    class Meta:
        model = DoctorProfile
        fields = [
            "fee_video_paise",
            "fee_chat_paise",
            "commission_bps_override",
            "languages",
            "razorpay_account_id",
        ]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        errors = fee_errors(attrs)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = DoctorVerificationEvent
        fields = ["action", "from_status", "to_status", "reason", "at"]
        read_only_fields = fields


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DoctorDocument
        fields = ["id", "doc_type", "content_type", "size_bytes", "uploaded_at", "is_current"]
        read_only_fields = fields


class DocumentUploadSerializer(serializers.Serializer):
    doc_type = serializers.ChoiceField(choices=DocumentType.choices)
    file = serializers.FileField()


class DoctorProfileSerializer(serializers.ModelSerializer):
    """The doctor's view and edit form for their own profile."""

    full_name = serializers.CharField(source="user.full_name", read_only=True)
    languages = serializers.SlugRelatedField(
        many=True,
        slug_field="code",
        queryset=Language.objects.filter(is_active=True),
        required=False,
    )
    specialties = serializers.SlugRelatedField(
        many=True,
        slug_field="slug",
        queryset=Specialty.objects.filter(is_active=True),
        required=False,
    )
    fee_video_paise = serializers.IntegerField(required=False, allow_null=True)
    fee_chat_paise = serializers.IntegerField(required=False, allow_null=True)
    events = EventSerializer(many=True, read_only=True)

    class Meta:
        model = DoctorProfile
        fields = [
            "id",
            "full_name",
            "practitioner_type",
            "gender",
            "qualification",
            "bio",
            "registration_number",
            "registration_body",
            "registration_state",
            "languages",
            "specialties",
            "fee_video_paise",
            "fee_chat_paise",
            "verification_status",
            "submitted_at",
            "verified_at",
            "events",
        ]
        read_only_fields = ["id", "verification_status", "submitted_at", "verified_at"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        profile: DoctorProfile = self.instance
        if profile.verification_status == VerificationStatus.APPROVED:
            changed = {
                f for f in CREDENTIAL_FIELDS if f in attrs and attrs[f] != getattr(profile, f)
            }
            if changed:
                raise serializers.ValidationError(
                    {f: "This can't be changed after approval. Contact support." for f in changed}
                )

        errors = fee_errors(attrs)
        p_type = attrs.get("practitioner_type", profile.practitioner_type)
        body = attrs.get("registration_body", profile.registration_body)
        state = attrs.get("registration_state", profile.registration_state)
        if body and body not in ALLOWED_BODIES[p_type]:
            errors["registration_body"] = "That registration body doesn't match your profession."
        elif body == RegistrationBody.STATE_COUNCIL and not state:
            errors["registration_state"] = "Tell us which state council you're registered with."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class AdminDoctorListSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = DoctorProfile
        fields = [
            "id",
            "full_name",
            "practitioner_type",
            "registration_body",
            "registration_number",
            "verification_status",
            "submitted_at",
        ]
        read_only_fields = fields


class AdminDoctorDetailSerializer(serializers.ModelSerializer):
    """What an admin sees during verification. Deliberately no email or phone."""

    full_name = serializers.CharField(source="user.full_name", read_only=True)
    languages = serializers.SlugRelatedField(many=True, slug_field="code", read_only=True)
    specialties = serializers.SlugRelatedField(many=True, slug_field="slug", read_only=True)
    register_lookup_url = serializers.SerializerMethodField()
    documents = serializers.SerializerMethodField()
    events = EventSerializer(many=True, read_only=True)

    class Meta:
        model = DoctorProfile
        fields = [
            "id",
            "full_name",
            "practitioner_type",
            "gender",
            "qualification",
            "bio",
            "registration_number",
            "registration_body",
            "registration_state",
            "register_lookup_url",
            "languages",
            "specialties",
            "fee_video_paise",
            "fee_chat_paise",
            "commission_bps_override",
            "razorpay_account_id",
            "verification_status",
            "submitted_at",
            "verified_at",
            "documents",
            "events",
        ]
        read_only_fields = fields

    def get_register_lookup_url(self, profile: DoctorProfile) -> str | None:
        return register_lookup_url(profile)

    def get_documents(self, profile: DoctorProfile) -> list[dict[str, Any]]:
        return DocumentSerializer(profile.documents.filter(is_current=True), many=True).data
