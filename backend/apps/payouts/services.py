"""Weekly statements and reports.

Each booking's doctor share is charge minus commission (payments.services.doctor_share).
A week's statement adds, for every booking settled before the week ended, the difference
between its current share and what earlier statements already listed. So a first
settlement shows up as a "session" line, and a later change (an admin lowering a fee) as
an "adjustment" line in the week it happened. Building a week twice does nothing.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from typing import Any
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Sum

from apps.bookings.models import Booking, BookingStatus
from apps.payments.models import Refund, RouteTransfer
from apps.payments.services import commission, doctor_share
from apps.scheduling import services as scheduling

from .models import Payout, PayoutItem

IST = ZoneInfo("Asia/Kolkata")
MAX_REPORT_DAYS = 366


def ist_midnight(day: datetime.date) -> datetime.datetime:
    return datetime.datetime.combine(day, datetime.time.min, tzinfo=IST)


def week_start(day: datetime.date) -> datetime.date:
    return day - datetime.timedelta(days=day.weekday())


def last_completed_week() -> datetime.date:
    today = scheduling._now().astimezone(IST).date()
    return week_start(today) - datetime.timedelta(days=7)


def build_statements(start: datetime.date) -> int:
    """Create statements for the week starting `start` (a Monday). Returns how many."""
    start = week_start(start)
    end = start + datetime.timedelta(days=7)
    cutoff = ist_midnight(end)
    settled = Booking.objects.filter(charge_paise__isnull=False, settled_at__lt=cutoff)
    stated: dict[Any, int] = defaultdict(int)
    stated_charge: dict[Any, int] = defaultdict(int)
    for row in PayoutItem.objects.values("booking_id").annotate(
        net=Sum("net_paise"), charge=Sum("charge_paise")
    ):
        stated[row["booking_id"]] = row["net"]
        stated_charge[row["booking_id"]] = row["charge"]
    listed = set(stated)  # read before the defaultdict lookups below can add keys
    done_doctors = set(
        Payout.objects.filter(period_start=start).values_list("doctor_id", flat=True)
    )

    lines: dict[Any, list[PayoutItem]] = defaultdict(list)
    for b in settled.exclude(doctor_id__in=done_doctors).order_by("start_at"):
        net_delta = doctor_share(b.charge_paise, b.commission_bps) - stated[b.id]
        charge_delta = b.charge_paise - stated_charge[b.id]
        if net_delta == 0 and charge_delta == 0:
            continue
        lines[b.doctor_id].append(
            PayoutItem(
                booking=b,
                kind=PayoutItem.Kind.ADJUSTMENT if b.id in listed else PayoutItem.Kind.SESSION,
                charge_paise=charge_delta,
                commission_paise=charge_delta - net_delta,
                net_paise=net_delta,
            )
        )

    created = 0
    for doctor_id, items in lines.items():
        with transaction.atomic():
            payout = Payout.objects.create(
                doctor_id=doctor_id,
                period_start=start,
                period_end=end,
                gross_paise=sum(i.charge_paise for i in items),
                commission_paise=sum(i.commission_paise for i in items),
                net_paise=sum(i.net_paise for i in items),
                item_count=len(items),
            )
            for item in items:
                item.payout = payout
            PayoutItem.objects.bulk_create(items)
        created += 1
    return created


def on_hold_paise(doctor_id: Any | None = None) -> int:
    qs = RouteTransfer.objects.filter(on_hold=True)
    if doctor_id is not None:
        qs = qs.filter(doctor_id=doctor_id)
    return sum(t.net_paise for t in qs)


def summary(start: datetime.date, end: datetime.date) -> dict[str, Any]:
    """Sessions by start time and money by settlement time, for India dates start..end."""
    lo, hi = ist_midnight(start), ist_midnight(end + datetime.timedelta(days=1))
    by_start = Booking.objects.filter(start_at__gte=lo, start_at__lt=hi)

    def count(**f: Any) -> int:
        return by_start.filter(**f).count()

    charged = commission_total = 0
    for charge, bps in Booking.objects.filter(
        settled_at__gte=lo, settled_at__lt=hi, charge_paise__isnull=False
    ).values_list("charge_paise", "commission_bps"):
        charged += charge
        commission_total += commission(charge, bps)
    refunds = (
        Refund.objects.filter(created_at__gte=lo, created_at__lt=hi).aggregate(
            total=Sum("amount_paise")
        )["total"]
        or 0
    )
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "sessions": {
            "completed": count(status=BookingStatus.COMPLETED),
            "no_show_client": count(status=BookingStatus.NO_SHOW_CLIENT),
            "cancelled_client": count(status=BookingStatus.CANCELLED_CLIENT),
            "cancelled_doctor": count(status=BookingStatus.CANCELLED_DOCTOR),
            "completed_video": count(status=BookingStatus.COMPLETED, session_type="video"),
            "completed_chat": count(status=BookingStatus.COMPLETED, session_type="chat"),
        },
        "money": {
            "charged_paise": charged,
            "commission_paise": commission_total,
            "doctor_share_paise": charged - commission_total,
            "refunds_paise": refunds,
            "on_hold_paise": on_hold_paise(),
        },
    }
