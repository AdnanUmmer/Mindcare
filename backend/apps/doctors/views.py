from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import Http404, HttpResponse
from rest_framework import status
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from core import storage
from core.permissions import IsAdmin, IsDoctor

from . import services
from .models import DoctorDocument, DoctorProfile, VerificationAction, VerificationStatus
from .serializers import (
    AdminDoctorDetailSerializer,
    AdminDoctorListSerializer,
    AdminPracticeSerializer,
    DoctorProfileSerializer,
    DocumentSerializer,
    DocumentUploadSerializer,
)


def _conflict(exc: Exception) -> Response:
    return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)


def _own_profile(request: Request) -> DoctorProfile:
    profile = DoctorProfile.objects.filter(user=request.user).first()
    if profile is None:
        raise Http404
    return profile


# --- Doctor: own profile and documents ---------------------------------------


class DoctorProfileView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        return Response(DoctorProfileSerializer(_own_profile(request)).data)

    def patch(self, request: Request) -> Response:
        profile = _own_profile(request)
        editable = services.FULLY_EDITABLE | services.PRACTICE_EDITABLE
        if profile.verification_status not in editable:
            return _conflict(Exception("Your profile can't be edited right now."))
        serializer = DoctorProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(
            "doctor_profile.update",
            request=request,
            target=profile,
            metadata={"fields_changed": sorted(serializer.validated_data.keys())},
        )
        return Response(DoctorProfileSerializer(profile).data)


class DoctorSubmitView(APIView):
    permission_classes = [IsDoctor]

    def post(self, request: Request) -> Response:
        profile = _own_profile(request)
        if profile.verification_status not in services.FULLY_EDITABLE:
            return _conflict(Exception("This profile can't be submitted right now."))
        missing = services.missing_for_submission(profile)
        if missing:
            return Response(
                {"detail": "Some details are still missing.", "missing": missing}, status=400
            )
        try:
            profile = services.transition(
                profile, VerificationAction.SUBMIT, actor=request.user, request=request
            )
        except services.TransitionError as exc:
            return _conflict(exc)
        return Response(DoctorProfileSerializer(profile).data)


class DoctorDocumentListView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        docs = _own_profile(request).documents.filter(is_current=True)
        return Response(DocumentSerializer(docs, many=True).data)

    def post(self, request: Request) -> Response:
        profile = _own_profile(request)
        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data["file"]
        content = upload.read(settings.DOCUMENT_MAX_BYTES + 1)
        try:
            doc = services.store_document(
                profile, serializer.validated_data["doc_type"], content, request=request
            )
        except services.TransitionError as exc:
            return _conflict(exc)
        except services.UploadError as exc:
            return Response({"file": [str(exc)]}, status=400)
        return Response(DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)


class DoctorDocumentDetailView(APIView):
    permission_classes = [IsDoctor]

    def delete(self, request: Request, doc_id: str) -> Response:
        doc = DoctorDocument.objects.filter(
            pk=doc_id, doctor=_own_profile(request), is_current=True
        ).first()
        if doc is None:
            raise Http404
        try:
            services.remove_document(doc, request=request)
        except services.TransitionError as exc:
            return _conflict(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Admin: verification queue ------------------------------------------------


class AdminDoctorListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AdminDoctorListSerializer

    def get_queryset(self) -> Any:
        qs = DoctorProfile.objects.select_related("user").order_by("submitted_at", "created_at")
        wanted = self.request.query_params.get("status")
        if wanted in VerificationStatus.values:
            qs = qs.filter(verification_status=wanted)
        return qs


class AdminDoctorDetailView(RetrieveAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AdminDoctorDetailSerializer
    queryset = DoctorProfile.objects.select_related("user")
    lookup_url_kwarg = "doctor_id"

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        response = super().retrieve(request, *args, **kwargs)
        audit(
            "doctor_profile.view",
            request=request,
            target_type="doctors.doctorprofile",
            target_id=str(kwargs["doctor_id"]),
        )
        return response


class AdminDocumentFileView(APIView):
    """Stream a decrypted credential document to an admin. Every view is audited."""

    permission_classes = [IsAdmin]
    _EXT = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}

    def get(self, request: Request, doctor_id: str, doc_id: str) -> HttpResponse:
        doc = DoctorDocument.objects.filter(pk=doc_id, doctor_id=doctor_id).first()
        if doc is None:
            raise Http404
        content = storage.read_decrypted(doc.storage_name, doc.aad)
        audit(
            "doctor_document.view", request=request, target=doc, metadata={"doc_type": doc.doc_type}
        )
        response = HttpResponse(content, content_type=doc.content_type)
        filename = f"{doc.doc_type}{self._EXT.get(doc.content_type, '')}"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store, private"
        response["X-Content-Type-Options"] = "nosniff"
        return response


ACTION_SLUGS = {
    "approve": VerificationAction.APPROVE,
    "reject": VerificationAction.REJECT,
    "request-reupload": VerificationAction.REQUEST_REUPLOAD,
    "suspend": VerificationAction.SUSPEND,
    "reinstate": VerificationAction.REINSTATE,
}


class AdminDoctorActionView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, doctor_id: str, action: str) -> Response:
        if action not in ACTION_SLUGS:
            raise Http404
        profile = DoctorProfile.objects.filter(pk=doctor_id).first()
        if profile is None:
            raise Http404
        reason = request.data.get("reason", "") if hasattr(request.data, "get") else ""
        if not isinstance(reason, str) or len(reason) > 2000:
            return Response({"reason": ["Enter a reason under 2000 characters."]}, status=400)
        try:
            profile = services.transition(
                profile, ACTION_SLUGS[action], actor=request.user, request=request, reason=reason
            )
        except ValueError as exc:
            return Response({"reason": [str(exc)]}, status=400)
        except services.TransitionError as exc:
            return _conflict(exc)
        return Response(AdminDoctorDetailSerializer(profile).data)


class AdminDoctorPracticeView(APIView):
    """Admin edits a doctor's fees, commission override and languages."""

    permission_classes = [IsAdmin]

    def patch(self, request: Request, doctor_id: str) -> Response:
        profile = DoctorProfile.objects.filter(pk=doctor_id).first()
        if profile is None:
            raise Http404
        serializer = AdminPracticeSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        audit(
            "doctor.admin_update",
            request=request,
            target=profile,
            metadata={"fields_changed": sorted(serializer.validated_data.keys())},
        )
        return Response(AdminDoctorDetailSerializer(profile).data)
