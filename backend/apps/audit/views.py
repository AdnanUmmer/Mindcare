from __future__ import annotations

import uuid

from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import IsAdmin

from .models import AuditLog
from .services import audit

MAX_LIMIT = 200


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "seq",
            "at",
            "actor",
            "actor_role",
            "action",
            "target_type",
            "target_id",
            "metadata",
        ]
        read_only_fields = fields


class AuditLogView(APIView):
    """Read-only audit trail, newest first, paged by sequence number."""

    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        params = request.query_params
        qs = AuditLog.objects.order_by("-seq")
        if params.get("action"):
            qs = qs.filter(action=params["action"])
        if params.get("target_id"):
            qs = qs.filter(target_id=params["target_id"])
        try:
            if params.get("actor"):
                qs = qs.filter(actor_id=uuid.UUID(params["actor"]))
            if params.get("before_seq"):
                qs = qs.filter(seq__lt=int(params["before_seq"]))
            limit = max(1, min(int(params.get("limit", 50)), MAX_LIMIT))
        except ValueError:
            return Response({"detail": "Invalid filter."}, status=400)
        items = list(qs[:limit])
        audit("audit_log.view", request=request, metadata={"count": len(items)})
        return Response(
            {
                "results": AuditLogSerializer(items, many=True).data,
                "next_before_seq": items[-1].seq if len(items) == limit else None,
            }
        )
