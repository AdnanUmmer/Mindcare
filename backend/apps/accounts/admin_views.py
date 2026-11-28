"""Admin client management (PRD §6): search and view accounts.

Admins see account and contact details, never notes or chat (those live in the
clinical app, which has no admin code path). Search queries go in the POST
body and are never logged or audited; only the result count is.
"""

from __future__ import annotations

from django.http import Http404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from core.permissions import IsAdmin

from .models import ConsentRecord, Role, User


class AdminClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "full_name", "display_name", "email", "phone", "is_active", "created_at"]
        read_only_fields = fields


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentRecord
        fields = ["consent_type", "policy_version", "granted_at", "withdrawn_at"]
        read_only_fields = fields


class ClientSearchView(APIView):
    permission_classes = [IsAdmin]

    def post(self, request: Request) -> Response:
        query = request.data.get("query", "") if hasattr(request.data, "get") else ""
        user = User.objects.get_by_identifier(str(query)[:254]) if query else None
        results = [user] if user is not None and user.role == Role.CLIENT else []
        audit("client_account.search", request=request, metadata={"count": len(results)})
        return Response({"results": AdminClientSerializer(results, many=True).data})


class ClientDetailView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request, user_id: str) -> Response:
        user = User.objects.filter(pk=user_id, role=Role.CLIENT).first()
        if user is None:
            raise Http404
        # Imported here: bookings depends on accounts, not the other way round.
        from apps.bookings.serializers import AdminBookingSerializer

        bookings = (
            user.bookings.select_related("doctor__user", "client")
            .prefetch_related("payments__refunds", "payments__transfer")
            .order_by("-start_at")[:200]
        )
        audit("client_account.view", request=request, target=user)
        return Response(
            {
                **AdminClientSerializer(user).data,
                "consents": ConsentSerializer(user.consents.order_by("granted_at"), many=True).data,
                # Dates, doctor, status and amounts only: the same fields as the admin
                # sessions list. Never notes, chat or anything said in a session.
                "bookings": AdminBookingSerializer(bookings, many=True).data,
            }
        )
