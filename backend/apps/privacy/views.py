from __future__ import annotations

import datetime
from typing import Any

from django.http import Http404, HttpResponse
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsAdmin, IsSessionParty

from . import services
from .models import DataRequest

RESPONSE_TARGET = datetime.timedelta(days=30)  # internal target; confirm with the lawyer


class CreateInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=DataRequest.Kind.choices)
    details = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    password = serializers.CharField(max_length=128, required=False, default="", write_only=True)


class NoteInput(serializers.Serializer):
    note = serializers.CharField(max_length=1000)


class OptionalNoteInput(serializers.Serializer):
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")


class CorrectionInput(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    email = serializers.CharField(max_length=254, required=False)
    phone = serializers.CharField(max_length=20, required=False)
    date_of_birth = serializers.DateField(required=False)
    sex = serializers.CharField(max_length=16, required=False)


def _mine(req: DataRequest) -> dict[str, Any]:
    return {
        "id": str(req.id),
        "kind": req.kind,
        "status": req.status,
        "response_note": req.response_note,
        "created_at": req.created_at,
        "completed_at": req.completed_at,
        "export_available": bool(
            req.export_name and req.export_expires_at and services._now() <= req.export_expires_at
        ),
        "export_expires_at": req.export_expires_at,
    }


def _error(exc: services.RequestError) -> Response:
    return Response({"detail": str(exc)}, status=exc.status_code)


class MyDataRequestsView(APIView):
    permission_classes = [IsSessionParty]

    def get(self, request: Request) -> Response:
        return Response([_mine(r) for r in DataRequest.objects.filter(user=request.user)])

    def post(self, request: Request) -> Response:
        data = CreateInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            req = services.create(request.user, request=request, **data.validated_data)
        except services.RequestError as exc:
            return _error(exc)
        req.refresh_from_db()
        return Response(_mine(req), status=201)


class MyExportView(APIView):
    permission_classes = [IsSessionParty]

    def get(self, request: Request, request_id: str) -> HttpResponse:
        try:
            content = services.read_export(request.user, request_id, request=request)
        except DataRequest.DoesNotExist as exc:
            raise Http404 from exc
        except services.RequestExpired:
            return Response(
                {"detail": "This download has expired. Please ask for a new copy."}, status=410
            )
        response = HttpResponse(content, content_type="application/json")
        response["Content-Disposition"] = 'attachment; filename="mindcare-my-data.json"'
        response["Cache-Control"] = "no-store"
        return response


class AdminDataRequestListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        qs = DataRequest.objects.select_related("user")
        wanted = request.query_params.get("status")
        if wanted in DataRequest.Status.values:
            qs = qs.filter(status=wanted)
        items = list(qs[:200])
        return Response(
            [
                {
                    "id": str(r.id),
                    "user_id": str(r.user_id),
                    "role": r.user.role,
                    "kind": r.kind,
                    "status": r.status,
                    # Only corrections carry details an admin needs to act on.
                    "details": r.details if r.kind == DataRequest.Kind.CORRECTION else "",
                    "response_note": r.response_note,
                    "created_at": r.created_at,
                    "due_by": r.created_at + RESPONSE_TARGET,
                    "completed_at": r.completed_at,
                }
                for r in items
            ]
        )


def _request(request_id: str) -> DataRequest:
    req = DataRequest.objects.select_related("user").filter(pk=request_id).first()
    if req is None:
        raise Http404
    return req


class AdminCompleteView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, request_id: str) -> Response:
        req = _request(request_id)
        data = OptionalNoteInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.close(
                req,
                admin=request.user,
                status=DataRequest.Status.COMPLETED,
                note=data.validated_data["note"],
                request=request,
            )
        except services.RequestError as exc:
            return _error(exc)
        return Response({"status": "completed"})


class AdminRejectView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, request_id: str) -> Response:
        req = _request(request_id)
        data = NoteInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.close(
                req,
                admin=request.user,
                status=DataRequest.Status.REJECTED,
                note=data.validated_data["note"],
                request=request,
            )
        except services.RequestError as exc:
            return _error(exc)
        return Response({"status": "rejected"})


class AdminCorrectView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request, request_id: str) -> Response:
        req = _request(request_id)
        data = CorrectionInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.apply_correction(
                req, dict(data.validated_data), admin=request.user, request=request
            )
        except services.RequestError as exc:
            return _error(exc)
        return Response({"status": "completed"})
