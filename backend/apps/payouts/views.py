from __future__ import annotations

import csv
import datetime
import io
from typing import Any

from django.http import Http404, HttpResponse
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import audit
from core.permissions import IsAdmin, IsDoctor

from . import services
from .models import Payout


def _statement(p: Payout) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "period_start": p.period_start.isoformat(),
        "period_end": p.period_end.isoformat(),
        "gross_paise": p.gross_paise,
        "commission_paise": p.commission_paise,
        "net_paise": p.net_paise,
        "item_count": p.item_count,
    }


def _week(request: Request) -> datetime.date:
    try:
        return services.week_start(datetime.date.fromisoformat(request.query_params["week"]))
    except (KeyError, ValueError):
        return services.last_completed_week()


# --- Doctor -----------------------------------------------------------------------------


class DoctorPayoutListView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        doctor = request.user.doctor_profile
        return Response(
            {
                "on_hold_paise": services.on_hold_paise(doctor.id),
                "statements": [_statement(p) for p in Payout.objects.filter(doctor=doctor)[:104]],
            }
        )


class DoctorPayoutDetailView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request, payout_id: str) -> Response:
        p = Payout.objects.filter(pk=payout_id, doctor__user=request.user).first()
        if p is None:
            raise Http404
        items = [
            {
                # The session's date and type only: never who it was with.
                "date": i.booking.start_at.astimezone(services.IST).date().isoformat(),
                "session_type": i.booking.session_type,
                "kind": i.kind,
                "charge_paise": i.charge_paise,
                "commission_paise": i.commission_paise,
                "net_paise": i.net_paise,
            }
            for i in p.items.select_related("booking")
        ]
        return Response({**_statement(p), "items": items})


# --- Admin ------------------------------------------------------------------------------


def _admin_rows(week: datetime.date) -> list[dict[str, Any]]:
    return [
        {
            **_statement(p),
            "doctor_id": str(p.doctor_id),
            "doctor_name": p.doctor.user.full_name,
            "razorpay_account_id": p.doctor.razorpay_account_id,
        }
        for p in Payout.objects.filter(period_start=week).select_related("doctor__user")
    ]


class AdminPayoutListView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        week = _week(request)
        rows = _admin_rows(week)
        audit("payouts.view", request=request, metadata={"count": len(rows)})
        return Response(rows)


def _cell(value: Any) -> str:
    """Stop spreadsheet apps running a cell as a formula (CSV injection)."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


class AdminPayoutCsvView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> HttpResponse:
        week = _week(request)
        rows = _admin_rows(week)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            [
                "Week starting",
                "Doctor",
                "Razorpay linked account",
                "Sessions",
                "Charged (INR)",
                "Commission (INR)",
                "Doctor net (INR)",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    r["period_start"],
                    _cell(r["doctor_name"]),
                    _cell(r["razorpay_account_id"]),
                    r["item_count"],
                    _rupees(r["gross_paise"]),
                    _rupees(r["commission_paise"]),
                    _rupees(r["net_paise"]),
                ]
            )
        audit("payouts.export", request=request, metadata={"count": len(rows)})
        response = HttpResponse(out.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="mindcare-payouts-{week.isoformat()}.csv"'
        )
        response["Cache-Control"] = "no-store"
        return response


class AdminSummaryView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request: Request) -> Response:
        try:
            start = datetime.date.fromisoformat(request.query_params.get("from", ""))
            end = datetime.date.fromisoformat(request.query_params.get("to", ""))
        except ValueError:
            return Response({"detail": "Choose a start and end date."}, status=400)
        if end < start or (end - start).days >= services.MAX_REPORT_DAYS:
            return Response(
                {"detail": "Choose a range of up to one year, ending after it starts."},
                status=400,
            )
        audit("report.view", request=request)
        return Response(services.summary(start, end))
