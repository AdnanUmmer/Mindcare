from __future__ import annotations

import datetime
from typing import Any

from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from apps.catalog.models import Language
from apps.doctors.models import DoctorProfile
from apps.scheduling import services as scheduling
from core import storage
from core.permissions import IsClient

from .models import ClientProfile, GenderPreference, LanguageAlert
from .serializers import (
    ClientProfileSerializer,
    LanguageAlertSerializer,
    PublicDoctorSerializer,
    SearchSerializer,
    approved_doctors,
)

MAX_RESULTS = 50


def _profile(request: Request) -> ClientProfile:
    profile, _ = ClientProfile.objects.get_or_create(user=request.user)
    return profile


def _directory() -> Any:
    return (
        approved_doctors()
        .select_related("user")
        .prefetch_related(
            "languages", "specialties", "documents", "availability_rules", "availability_exceptions"
        )
    )


class ClientProfileView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request) -> Response:
        return Response(ClientProfileSerializer(_profile(request)).data)

    def patch(self, request: Request) -> Response:
        profile = _profile(request)
        serializer = ClientProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(
            "client_profile.update",
            request=request,
            target=profile,
            metadata={"fields_changed": sorted(serializer.validated_data.keys())},
        )
        return Response(ClientProfileSerializer(profile).data)


class LanguageAlertListView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request) -> Response:
        alerts = LanguageAlert.objects.filter(client=request.user).order_by("-created_at")
        return Response(LanguageAlertSerializer(alerts, many=True).data)

    def post(self, request: Request) -> Response:
        serializer = LanguageAlertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        existing = LanguageAlert.objects.filter(
            client=request.user,
            language=serializer.validated_data["language"],
            matched_at__isnull=True,
        ).first()
        if existing:
            return Response(LanguageAlertSerializer(existing).data)
        serializer.save(client=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class LanguageAlertDetailView(APIView):
    permission_classes = [IsClient]

    def delete(self, request: Request, alert_id: str) -> Response:
        deleted, _ = LanguageAlert.objects.filter(pk=alert_id, client=request.user).delete()
        if not deleted:
            raise Http404
        return Response(status=status.HTTP_204_NO_CONTENT)


class DoctorSearchView(APIView):
    """Language-matched doctor search (PRD §3, §4). Never shows language mismatches."""

    permission_classes = [IsClient]

    def post(self, request: Request) -> Response:
        serializer = SearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        f = serializer.validated_data
        profile = _profile(request)

        languages = f.get("languages") or list(
            profile.preferred_languages.filter(is_active=True).values_list("code", flat=True)
        )
        if not languages:
            return Response({"languages": ["Choose at least one language."]}, status=400)

        session_type = f["session_type"]
        fee_field = f"fee_{session_type}_paise"
        qs = _directory().filter(languages__code__in=languages, **{f"{fee_field}__isnull": False})
        if "max_fee_paise" in f:
            qs = qs.filter(**{f"{fee_field}__lte": f["max_fee_paise"]})
        if f.get("specialty"):
            qs = qs.filter(specialties__slug=f["specialty"], specialties__is_active=True)
        gender = f.get("gender") or profile.gender_preference
        if gender != GenderPreference.ANY:
            qs = qs.filter(gender=gender)

        next_available: dict[Any, datetime.datetime | None] = {}
        results = []
        for doctor in qs.distinct():
            if f.get("available_on"):
                day_slots = scheduling.slots(doctor, session_type, f["available_on"], 1)
                if not day_slots:
                    continue
                next_available[doctor.id] = day_slots[0]
            else:
                next_available[doctor.id] = scheduling.first_available(doctor, session_type)
            results.append(doctor)

        far = datetime.datetime.max.replace(tzinfo=datetime.UTC)
        results.sort(
            key=lambda d: (d.id != profile.my_doctor_id, next_available[d.id] or far, str(d.id))
        )
        results = results[:MAX_RESULTS]

        message, can_notify = None, []
        if not results:
            spoken = set(
                approved_doctors()
                .filter(languages__code__in=languages)
                .values_list("languages__code", flat=True)
            )
            can_notify = [code for code in languages if code not in spoken]
            if can_notify:
                names = ", ".join(
                    Language.objects.filter(code__in=can_notify).values_list("name", flat=True)
                )
                message = (
                    f"We don't have doctors who speak {names} yet. "
                    "We can let you know as soon as one joins."
                )
            else:
                message = "No doctors match all of these filters. Try removing one or two."

        context = {"my_doctor_id": profile.my_doctor_id, "next_available": next_available}
        return Response(
            {
                "results": PublicDoctorSerializer(results, many=True, context=context).data,
                "message": message,
                "can_notify_languages": can_notify,
            }
        )


def _approved_or_404(doctor_id: str) -> DoctorProfile:
    doctor = _directory().filter(pk=doctor_id).first()
    if doctor is None:
        raise Http404
    return doctor


class PublicDoctorDetailView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request, doctor_id: str) -> Response:
        doctor = _approved_or_404(doctor_id)
        profile = _profile(request)
        context = {
            "my_doctor_id": profile.my_doctor_id,
            "next_available": {doctor.id: scheduling.first_available(doctor, "video")},
        }
        return Response(PublicDoctorSerializer(doctor, context=context).data)


class DoctorSlotsView(APIView):
    permission_classes = [IsClient]

    def get(self, request: Request, doctor_id: str) -> Response:
        doctor = _approved_or_404(doctor_id)
        session_type = request.query_params.get("session_type", "video")
        if session_type not in scheduling.SESSION_TYPES:
            return Response({"session_type": ["Choose video or chat."]}, status=400)
        try:
            start = datetime.date.fromisoformat(
                request.query_params.get("from") or timezone.localdate().isoformat()
            )
            days = int(request.query_params.get("days", 7))
        except ValueError:
            return Response({"detail": "Invalid date or number of days."}, status=400)
        start = max(start, timezone.localdate())
        found = scheduling.slots(doctor, session_type, start, days)
        return Response({"slots": [s.isoformat() for s in found]})


class DoctorPhotoView(APIView):
    """Serves only the current profile photo of an approved doctor."""

    permission_classes = [IsClient]

    def get(self, request: Request, doctor_id: str) -> HttpResponse:
        doctor = _approved_or_404(doctor_id)
        photo = doctor.documents.filter(doc_type="photo", is_current=True).first()
        if photo is None:
            raise Http404
        response = HttpResponse(
            storage.read_decrypted(photo.storage_name, photo.aad), content_type=photo.content_type
        )
        response["Cache-Control"] = "private, max-age=300"
        response["X-Content-Type-Options"] = "nosniff"
        return response
