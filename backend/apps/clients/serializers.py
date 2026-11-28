from __future__ import annotations

from typing import Any

from django.utils import timezone
from rest_framework import serializers

from apps.catalog.models import Language
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.scheduling.services import MAX_DAYS, SESSION_TYPES

from .models import ClientProfile, GenderPreference, LanguageAlert


def approved_doctors() -> Any:
    return DoctorProfile.objects.filter(
        verification_status=VerificationStatus.APPROVED,
        user__is_active=True,
        user__deleted_at__isnull=True,
    )


class ClientProfileSerializer(serializers.ModelSerializer):
    preferred_languages = serializers.SlugRelatedField(
        many=True,
        slug_field="code",
        queryset=Language.objects.filter(is_active=True),
        required=False,
    )
    my_doctor = serializers.PrimaryKeyRelatedField(
        queryset=approved_doctors(), allow_null=True, required=False
    )

    class Meta:
        model = ClientProfile
        fields = ["preferred_languages", "gender_preference", "my_doctor"]


class LanguageAlertSerializer(serializers.ModelSerializer):
    language = serializers.SlugRelatedField(
        slug_field="code", queryset=Language.objects.filter(is_active=True)
    )

    class Meta:
        model = LanguageAlert
        fields = ["id", "language", "created_at", "matched_at"]
        read_only_fields = ["id", "created_at", "matched_at"]


class SearchSerializer(serializers.Serializer):
    """Search filters. Sent as a POST body so that filters (e.g. a specialty that
    hints at a condition) never land in URLs, proxies or access logs."""

    languages = serializers.ListField(
        child=serializers.SlugField(max_length=16), required=False, max_length=10
    )
    specialty = serializers.SlugField(max_length=64, required=False)
    gender = serializers.ChoiceField(choices=GenderPreference.choices, required=False)
    session_type = serializers.ChoiceField(choices=(*SESSION_TYPES, "any"), default="video")
    sort = serializers.ChoiceField(
        choices=("soonest", "rating", "price_low", "price_high"), default="soonest"
    )
    max_fee_paise = serializers.IntegerField(min_value=0, required=False)
    available_on = serializers.DateField(required=False)

    def validate_languages(self, value: list[str]) -> list[str]:
        known = set(
            Language.objects.filter(is_active=True, code__in=value).values_list("code", flat=True)
        )
        unknown = sorted(set(value) - known)
        if unknown:
            raise serializers.ValidationError(f"Unknown language: {', '.join(unknown)}")
        return value

    def validate_available_on(self, value: Any) -> Any:
        today = timezone.localdate()
        if value < today or (value - today).days >= MAX_DAYS:
            raise serializers.ValidationError(f"Pick a date within the next {MAX_DAYS} days.")
        return value


class PublicDoctorSerializer(serializers.ModelSerializer):
    """What clients see. Never contact details."""

    full_name = serializers.CharField(source="user.full_name", read_only=True)
    languages = serializers.SerializerMethodField()
    specialties = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    is_my_doctor = serializers.SerializerMethodField()
    next_available_at = serializers.SerializerMethodField()
    accepts_bookings = serializers.SerializerMethodField()

    class Meta:
        model = DoctorProfile
        fields = [
            "id",
            "full_name",
            "practitioner_type",
            "qualification",
            "bio",
            "gender",
            "registration_body",
            "registration_number",
            "languages",
            "specialties",
            "fee_video_paise",
            "fee_chat_paise",
            "photo_url",
            "is_my_doctor",
            "next_available_at",
            "accepts_bookings",
            "rating_average",
            "review_count",
        ]
        read_only_fields = fields

    rating_average = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    def _summary(self, p: DoctorProfile) -> dict[str, Any]:
        cached = self.context.get("summaries", {}).get(p.id)
        if cached is not None:
            return cached
        from apps.reviews.views import rating_summary

        return rating_summary(p)

    def get_rating_average(self, p: DoctorProfile) -> float | None:
        return self._summary(p)["rating_average"]

    def get_review_count(self, p: DoctorProfile) -> int:
        return int(self._summary(p)["review_count"])

    def get_accepts_bookings(self, p: DoctorProfile) -> bool:
        return bool(p.razorpay_account_id)

    def get_languages(self, p: DoctorProfile) -> list[str]:
        return [lang.code for lang in p.languages.all() if lang.is_active]

    def get_specialties(self, p: DoctorProfile) -> list[str]:
        return [s.slug for s in p.specialties.all() if s.is_active]

    def get_photo_url(self, p: DoctorProfile) -> str | None:
        has_photo = any(d.doc_type == "photo" and d.is_current for d in p.documents.all())
        return f"/api/v1/doctors/{p.id}/photo/" if has_photo else None

    def get_is_my_doctor(self, p: DoctorProfile) -> bool:
        return self.context.get("my_doctor_id") == p.id

    def get_next_available_at(self, p: DoctorProfile) -> str | None:
        value = self.context.get("next_available", {}).get(p.id)
        return value.isoformat() if value else None
