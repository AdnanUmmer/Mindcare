"""Admin-editable platform settings (PRD §6). Every change is versioned and audited."""

from __future__ import annotations

import re
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from core.permissions import IsAdmin

from .models import BlockedMedicine, CancellationRule, Language, PlatformSettings, Specialty

BPS = {"min_value": 0, "max_value": 10000, "required": False}
NON_NEGATIVE = {"min_value": 0, "required": False}


class PlatformSettingsSerializer(serializers.Serializer):
    commission_bps = serializers.IntegerField(**BPS)
    video_fee_floor_paise = serializers.IntegerField(**NON_NEGATIVE)
    video_fee_ceiling_paise = serializers.IntegerField(**NON_NEGATIVE)
    video_fee_default_paise = serializers.IntegerField(**NON_NEGATIVE)
    chat_fee_floor_paise = serializers.IntegerField(**NON_NEGATIVE)
    chat_fee_ceiling_paise = serializers.IntegerField(**NON_NEGATIVE)
    chat_fee_default_paise = serializers.IntegerField(**NON_NEGATIVE)
    lead_time_minutes = serializers.IntegerField(min_value=0, max_value=7 * 24 * 60, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        merged = {**self.context["current"], **attrs}
        for kind in ("video", "chat"):
            floor = merged[f"{kind}_fee_floor_paise"]
            default = merged[f"{kind}_fee_default_paise"]
            ceiling = merged[f"{kind}_fee_ceiling_paise"]
            if not floor <= default <= ceiling:
                raise serializers.ValidationError(
                    {f"{kind}_fee_default_paise": "Needs floor ≤ default ≤ ceiling."}
                )
        return attrs


class CancellationRuleSerializer(serializers.Serializer):
    free_before_hours = serializers.IntegerField(min_value=1, max_value=24 * 14, required=False)
    partial_from_hours = serializers.IntegerField(min_value=0, max_value=24 * 14, required=False)
    partial_fee_bps = serializers.IntegerField(**BPS)
    late_fee_bps = serializers.IntegerField(**BPS)
    no_show_fee_bps = serializers.IntegerField(**BPS)
    doctor_cancel_refund_bps = serializers.IntegerField(**BPS)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        merged = {**self.context["current"], **attrs}
        if merged["partial_from_hours"] >= merged["free_before_hours"]:
            raise serializers.ValidationError(
                {"partial_from_hours": "Must be less than the free-cancellation window."}
            )
        return attrs


def _snapshot(obj: Any, fields: list[str]) -> dict[str, Any]:
    return {f: getattr(obj, f) for f in fields}


class _VersionedSettingsView(APIView):
    """GET the current version; POST a partial change to create the next version."""

    permission_classes = [IsAdmin]
    model: Any = None
    serializer_class: Any = None
    setting_name = ""

    @property
    def fields(self) -> list[str]:
        return list(self.serializer_class().fields)

    def _payload(self, obj: Any) -> dict[str, Any]:
        return {
            "version": obj.version,
            "effective_from": obj.effective_from,
            **_snapshot(obj, self.fields),
        }

    def get(self, request: Request) -> Response:
        return Response(self._payload(self.model.current()))

    def post(self, request: Request) -> Response:
        with transaction.atomic():
            latest = self.model.objects.select_for_update().order_by("-version").first()
            current = _snapshot(latest, self.fields)
            serializer = self.serializer_class(data=request.data, context={"current": current})
            serializer.is_valid(raise_exception=True)
            changes = {k: v for k, v in serializer.validated_data.items() if current[k] != v}
            carried = {f: getattr(latest, f) for f in self._carried_fields(latest)}
            new = self.model.objects.create(
                **{**carried, **current, **changes},
                version=latest.version + 1,
                effective_from=timezone.now(),
                created_by=request.user,
            )
            audit(
                "settings.update",
                request=request,
                target=new,
                metadata={
                    "setting": self.setting_name,
                    "version": new.version,
                    "fields_changed": sorted(changes),
                },
            )
        return Response(self._response(new), status=status.HTTP_201_CREATED)

    def _carried_fields(self, latest: Any) -> list[str]:
        return []

    def _response(self, new: Any) -> dict[str, Any]:
        return self._payload(new)


class PlatformSettingsView(_VersionedSettingsView):
    model = PlatformSettings
    serializer_class = PlatformSettingsSerializer
    setting_name = "platform"

    def _carried_fields(self, latest: Any) -> list[str]:
        return ["session_minutes"]  # not admin-editable (not in PRD §6)

    def _payload(self, obj: Any) -> dict[str, Any]:
        return {**super()._payload(obj), "session_minutes": obj.session_minutes}

    def _response(self, new: Any) -> dict[str, Any]:
        from apps.doctors.models import DoctorProfile, VerificationStatus

        outside = (
            DoctorProfile.objects.exclude(verification_status=VerificationStatus.REJECTED)
            .filter(
                Q(fee_video_paise__lt=new.video_fee_floor_paise)
                | Q(fee_video_paise__gt=new.video_fee_ceiling_paise)
                | Q(fee_chat_paise__lt=new.chat_fee_floor_paise)
                | Q(fee_chat_paise__gt=new.chat_fee_ceiling_paise)
            )
            .count()
        )
        return {"settings": self._payload(new), "doctors_outside_limits": outside}


class CancellationRuleView(_VersionedSettingsView):
    model = CancellationRule
    serializer_class = CancellationRuleSerializer
    setting_name = "cancellation"


# --- Languages and specialties -----------------------------------------------


class AdminLanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = ["code", "name", "is_active", "sort_order"]


class AdminSpecialtySerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = ["slug", "name", "is_active"]


class _CatalogListView(APIView):
    permission_classes = [IsAdmin]
    model: Any = None
    serializer_class: Any = None
    action_prefix = ""

    def get(self, request: Request) -> Response:
        return Response(self.serializer_class(self.model.objects.all(), many=True).data)

    def post(self, request: Request) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        audit(f"{self.action_prefix}.create", request=request, target=obj)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class _CatalogDetailView(APIView):
    """Edit name/active/order. No delete: old bookings and profiles reference these."""

    permission_classes = [IsAdmin]
    model: Any = None
    serializer_class: Any = None
    key = ""
    action_prefix = ""

    def patch(self, request: Request, key: str) -> Response:
        obj = self.model.objects.filter(**{self.key: key}).first()
        if obj is None:
            raise Http404
        data = {k: v for k, v in request.data.items() if k != self.key}
        serializer = self.serializer_class(obj, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(
            f"{self.action_prefix}.update",
            request=request,
            target=obj,
            metadata={"fields_changed": sorted(serializer.validated_data)},
        )
        return Response(serializer.data)


class LanguageListView(_CatalogListView):
    model, serializer_class, action_prefix = Language, AdminLanguageSerializer, "catalog.language"


class LanguageDetailView(_CatalogDetailView):
    model, serializer_class, key = Language, AdminLanguageSerializer, "code"
    action_prefix = "catalog.language"


class SpecialtyListView(_CatalogListView):
    model, serializer_class = Specialty, AdminSpecialtySerializer
    action_prefix = "catalog.specialty"


class SpecialtyDetailView(_CatalogDetailView):
    model, serializer_class, key = Specialty, AdminSpecialtySerializer, "slug"
    action_prefix = "catalog.specialty"


# --- Blocked medicines (prescriptions, decision of 2026-12-13) ------------------------


class AdminBlockedMedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = BlockedMedicine
        fields = ["id", "name", "reason", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9 \-]{1,79}", value):
            raise serializers.ValidationError("Use the generic name, letters and numbers only.")
        if BlockedMedicine.objects.filter(name=value).exists():
            raise serializers.ValidationError("That medicine is already blocked.")
        return value


class BlockedMedicineListView(_CatalogListView):
    model, serializer_class = BlockedMedicine, AdminBlockedMedicineSerializer
    action_prefix = "catalog.blocked_medicine"


class BlockedMedicineDetailView(APIView):
    """Unblocking is allowed (lists change), and audited."""

    permission_classes = [IsAdmin]

    def delete(self, request: Request, key: str) -> Response:
        obj = BlockedMedicine.objects.filter(pk=key).first()
        if obj is None:
            raise Http404
        audit("catalog.blocked_medicine.delete", request=request, target=obj)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
