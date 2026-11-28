from __future__ import annotations

from django.http import HttpResponseRedirect
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.doctors.models import DoctorProfile
from core.permissions import IsDoctor

from . import google, services


def _doctor(request: Request) -> DoctorProfile:
    return DoctorProfile.objects.get(user=request.user)


class CalendarStatusView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        return Response(services.status(_doctor(request)))


class CalendarConnectView(APIView):
    permission_classes = [IsDoctor]

    def post(self, request: Request) -> Response:
        if not google.configured():
            return Response({"detail": "Calendar sync isn't set up yet."}, status=503)
        return Response({"auth_url": services.start_connect(request._request)})


class CalendarCallbackView(APIView):
    """Google sends the doctor's browser back here after they approve (or decline)."""

    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response | HttpResponseRedirect:
        params = request.query_params
        try:
            ok = services.finish_connect(
                request._request,
                _doctor(request),
                code=params.get("code", ""),
                state=params.get("state", ""),
                error=params.get("error", ""),
            )
        except services.BadState:
            return Response({"detail": "This link has expired. Please try again."}, status=400)
        return HttpResponseRedirect(f"/doctor/calendar?connected={1 if ok else 0}")


class CalendarDisconnectView(APIView):
    permission_classes = [IsDoctor]

    def post(self, request: Request) -> Response:
        doctor = _doctor(request)
        services.disconnect(request._request, doctor)
        return Response(services.status(doctor))
