"""Milestone 9: weekly payout statements and admin reports (PRD §5, §6).

Money moves through Razorpay Route when each session settles (decision 2026-11-28). A
weekly statement (Monday to Sunday, India time) lists what each doctor earned: charge,
MindCare's commission and the doctor's net, with no client details. Changes after a
statement (an admin lowering a fee) appear as an adjustment the following week.
"""

from __future__ import annotations

import csv
import datetime
import io
import json
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import CancellationRule, PlatformSettings
from apps.payments.models import Payment, Refund, RouteTransfer
from apps.payouts.models import Payout

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .conftest import login

pytestmark = pytest.mark.django_db
IST = ZoneInfo("Asia/Kolkata")

# A fixed past week: Monday 5 Jan 2026 to Sunday 11 Jan 2026 (India time).
WEEK = datetime.date(2026, 1, 5)


def ist(day: datetime.date, hour: int = 10) -> datetime.datetime:
    return datetime.datetime.combine(day, datetime.time(hour), tzinfo=IST)


def settled(
    client_user: Any,
    doctor: Any,
    *,
    day: datetime.date,
    status: str = BookingStatus.COMPLETED,
    fee: int = 60000,
    charge: int | None = None,
    bps: int = 1500,
    kind: str = "video",
    hour: int = 10,
) -> Booking:
    start = ist(day, hour)
    return Booking.objects.create(
        client=client_user,
        doctor=doctor,
        session_type=kind,
        start_at=start,
        end_at=start + datetime.timedelta(minutes=50),
        status=status,
        fee_paise=fee,
        commission_bps=bps,
        charge_paise=fee if charge is None else charge,
        settled_at=start + datetime.timedelta(hours=1),
        platform_settings=PlatformSettings.current(),
        cancellation_rule=CancellationRule.current(),
    )


@pytest.fixture
def people(make_user: Any, bookable_doctor: Any) -> dict[str, Any]:
    return {
        "client": make_user(Role.CLIENT, full_name="Asha Kumari", display_name="Asha"),
        "doctor": bookable_doctor(full_name="Dr Meera Nair"),
        "other_doctor": bookable_doctor(full_name="Dr Ravi Rao"),
    }


def build(week: datetime.date) -> int:
    from apps.payouts import services

    return services.build_statements(week)


# --- Statements ------------------------------------------------------------------------------


def test_weekly_statement_lists_each_doctors_earnings(people: dict[str, Any]) -> None:
    c, d = people["client"], people["doctor"]
    settled(c, d, day=WEEK)  # ₹600 completed
    settled(c, d, day=WEEK + datetime.timedelta(days=2), kind="chat", fee=40000)
    settled(
        c,
        d,
        day=WEEK + datetime.timedelta(days=3),
        status=BookingStatus.CANCELLED_CLIENT,
        charge=30000,
    )
    settled(
        c, d, day=WEEK + datetime.timedelta(days=4), status=BookingStatus.CANCELLED_DOCTOR, charge=0
    )
    settled(c, d, day=WEEK + datetime.timedelta(days=7))  # next week: not in this statement
    settled(c, people["other_doctor"], day=WEEK, bps=1000, hour=11)

    assert build(WEEK) == 2
    p = Payout.objects.get(doctor=d, period_start=WEEK)
    assert p.period_end == WEEK + datetime.timedelta(days=7)
    # Charges 60000 + 40000 + 30000 (half fee kept) = 130000; 15% commission each.
    assert p.gross_paise == 130000
    assert p.commission_paise == 9000 + 6000 + 4500
    assert p.net_paise == 130000 - 19500
    assert p.item_count == 3  # the doctor's own cancellation earns nothing, so no line
    other = Payout.objects.get(doctor=people["other_doctor"], period_start=WEEK)
    assert other.commission_paise == 6000 and other.net_paise == 54000


def test_building_twice_changes_nothing(people: dict[str, Any]) -> None:
    settled(people["client"], people["doctor"], day=WEEK)
    assert build(WEEK) == 1
    assert build(WEEK) == 0
    assert Payout.objects.count() == 1


def test_rebuilding_a_week_after_a_later_change_leaves_it_alone(people: dict[str, Any]) -> None:
    b = settled(people["client"], people["doctor"], day=WEEK, status=BookingStatus.NO_SHOW_CLIENT)
    build(WEEK)
    Booking.objects.filter(pk=b.pk).update(charge_paise=20000)
    assert build(WEEK) == 0  # the change belongs to a later week's statement
    assert Payout.objects.get().net_paise == 51000


def test_later_fee_change_is_an_adjustment_next_week(people: dict[str, Any]) -> None:
    b = settled(people["client"], people["doctor"], day=WEEK, status=BookingStatus.NO_SHOW_CLIENT)
    build(WEEK)
    # An admin lowers the no-show fee to ₹200 the following week.
    Booking.objects.filter(pk=b.pk).update(
        charge_paise=20000, settled_at=ist(WEEK + datetime.timedelta(days=8))
    )
    build(WEEK + datetime.timedelta(days=7))
    nxt = Payout.objects.get(period_start=WEEK + datetime.timedelta(days=7))
    [item] = nxt.items.all()
    assert item.kind == "adjustment"
    assert item.charge_paise == -40000
    assert item.net_paise == -(51000 - 17000)
    assert nxt.net_paise == -34000


def test_weeks_use_india_time(people: dict[str, Any]) -> None:
    # Sunday 11 Jan 23:30 IST is still in the week, though it's Sunday 18:00 UTC.
    b = settled(people["client"], people["doctor"], day=WEEK + datetime.timedelta(days=6), hour=22)
    Booking.objects.filter(pk=b.pk).update(
        settled_at=datetime.datetime(2026, 1, 11, 23, 30, tzinfo=IST)
    )
    # Monday 12 Jan 02:00 IST belongs to the next week, though it's still Sunday in UTC.
    late = settled(
        people["client"], people["doctor"], day=WEEK + datetime.timedelta(days=7), hour=1
    )
    Booking.objects.filter(pk=late.pk).update(
        settled_at=datetime.datetime(2026, 1, 12, 2, 0, tzinfo=IST)
    )
    build(WEEK)
    assert Payout.objects.get().item_count == 1


def test_weekly_job_builds_last_completed_week(people: dict[str, Any], clock: Any) -> None:
    from apps.payouts import tasks

    settled(people["client"], people["doctor"], day=WEEK)
    clock(ist(WEEK + datetime.timedelta(days=8), 3))  # Tuesday of the next week
    assert tasks.build_weekly_statements.delay().get() == 1
    assert Payout.objects.get().period_start == WEEK


def test_statement_job_is_scheduled_weekly() -> None:
    from celery.schedules import crontab
    from django.conf import settings

    entry = next(
        v
        for v in settings.CELERY_BEAT_SCHEDULE.values()
        if v["task"] == "apps.payouts.tasks.build_weekly_statements"
    )
    assert isinstance(entry["schedule"], crontab)
    # Monday 03:00 India time is Sunday 21:30 UTC.
    assert entry["schedule"].day_of_week == {0} and entry["schedule"].hour == {21}


# --- Doctor view -------------------------------------------------------------------------------


def test_doctor_sees_own_statements_without_client_details(
    people: dict[str, Any], gateway: Any
) -> None:
    c, d = people["client"], people["doctor"]
    settled(c, d, day=WEEK)
    settled(c, people["other_doctor"], day=WEEK, hour=11)
    build(WEEK)
    api = login(APIClient(), d.user)
    res = api.get("/api/v1/doctor/payouts/").json()
    [statement] = res["statements"]
    assert statement["net_paise"] == 51000 and statement["period_start"] == "2026-01-05"
    detail = api.get(f"/api/v1/doctor/payouts/{statement['id']}/").json()
    [item] = detail["items"]
    assert item == {
        "date": "2026-01-05",
        "session_type": "video",
        "kind": "session",
        "charge_paise": 60000,
        "commission_paise": 9000,
        "net_paise": 51000,
    }
    text = json.dumps(detail)
    for private in (c.full_name, "Asha", c.email, str(c.id)):
        assert private not in text
    other = Payout.objects.get(doctor=people["other_doctor"])
    assert api.get(f"/api/v1/doctor/payouts/{other.id}/").status_code == 404


def test_doctor_sees_money_on_hold(people: dict[str, Any]) -> None:
    c, d = people["client"], people["doctor"]
    b = settled(c, d, day=WEEK, status=BookingStatus.CONFIRMED, charge=None)
    Booking.objects.filter(pk=b.pk).update(charge_paise=None, settled_at=None)
    p = Payment.objects.create(
        booking=b, razorpay_order_id="order_hold00000001", amount_paise=60000, status="captured"
    )
    RouteTransfer.objects.create(
        payment=p,
        doctor=d,
        account_id="acc_X",
        razorpay_transfer_id="trf_hold000000001",
        amount_paise=51000,
        on_hold=True,
    )
    res = login(APIClient(), d.user).get("/api/v1/doctor/payouts/").json()
    assert res["on_hold_paise"] == 51000


# --- Admin reports -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,url",
    [
        ("get", "/api/v1/admin/payouts/?week=2026-01-05"),
        ("get", "/api/v1/admin/payouts/export.csv?week=2026-01-05"),
        ("get", "/api/v1/admin/reports/summary/?from=2026-01-01&to=2026-01-31"),
        ("get", "/api/v1/doctor/payouts/"),
    ],
)
def test_role_matrix(api: APIClient, as_role: Any, method: str, url: str) -> None:
    allowed = "doctor" if url.startswith("/api/v1/doctor/") else "admin"
    assert getattr(api, method)(url).status_code == 403
    for role in ("client", "doctor", "admin"):
        status = getattr(as_role(role)[0], method)(url).status_code
        assert (status == 200) if role == allowed else (status == 403), (role, url, status)
    assert getattr(as_role(allowed, verified=False)[0], method)(url).status_code == 403


def test_admin_summary_report(people: dict[str, Any], as_role: Any) -> None:
    c, d = people["client"], people["doctor"]
    settled(c, d, day=WEEK)
    settled(c, d, day=WEEK, kind="chat", fee=40000, hour=11)
    settled(c, d, day=WEEK + datetime.timedelta(days=1), status=BookingStatus.NO_SHOW_CLIENT)
    cancelled = settled(
        c, d, day=WEEK + datetime.timedelta(days=2), status=BookingStatus.CANCELLED_DOCTOR, charge=0
    )
    settled(c, d, day=datetime.date(2026, 3, 2))  # outside the range
    pay = Payment.objects.create(
        booking=cancelled,
        razorpay_order_id="order_r0000000001",
        amount_paise=60000,
        status="refunded",
    )
    Refund.objects.create(
        payment=pay,
        razorpay_refund_id="rfnd_r0000000001",
        amount_paise=60000,
        reason_code="doctor_cancelled",
    )
    admin, _ = as_role(Role.ADMIN)
    res = admin.get("/api/v1/admin/reports/summary/?from=2026-01-01&to=2026-01-31")
    assert res.status_code == 200, res.content
    r = res.json()
    assert r["sessions"] == {
        "completed": 2,
        "no_show_client": 1,
        "cancelled_client": 0,
        "cancelled_doctor": 1,
        "completed_video": 1,
        "completed_chat": 1,
    }
    assert r["money"]["charged_paise"] == 60000 + 40000 + 60000
    assert r["money"]["commission_paise"] == 9000 + 6000 + 9000
    assert r["money"]["doctor_share_paise"] == 160000 - 24000
    # Refunds made in the range (created now) aren't in January; check a range that includes today.
    assert r["money"]["refunds_paise"] == 0
    assert "on_hold_paise" in r["money"]
    assert AuditLog.objects.filter(action="report.view").exists()


def test_summary_validates_dates(as_role: Any) -> None:
    admin, _ = as_role(Role.ADMIN)
    assert admin.get("/api/v1/admin/reports/summary/?from=bad&to=2026-01-31").status_code == 400
    assert (
        admin.get("/api/v1/admin/reports/summary/?from=2026-02-01&to=2026-01-01").status_code == 400
    )
    assert (
        admin.get("/api/v1/admin/reports/summary/?from=2024-01-01&to=2026-01-31").status_code == 400
    )


def test_admin_payout_list_and_csv(people: dict[str, Any], as_role: Any) -> None:
    settled(people["client"], people["doctor"], day=WEEK)
    settled(people["client"], people["other_doctor"], day=WEEK, hour=11)
    build(WEEK)
    admin, _ = as_role(Role.ADMIN)
    items = admin.get("/api/v1/admin/payouts/?week=2026-01-05").json()
    assert {i["doctor_name"] for i in items} == {"Dr Meera Nair", "Dr Ravi Rao"}
    res = admin.get("/api/v1/admin/payouts/export.csv?week=2026-01-05")
    assert res["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(res.content.decode())))
    assert rows[0] == [
        "Week starting",
        "Doctor",
        "Razorpay linked account",
        "Sessions",
        "Charged (INR)",
        "Commission (INR)",
        "Doctor net (INR)",
    ]
    assert [
        "2026-01-05",
        "Dr Meera Nair",
        "acc_TESTLINKED0001",
        "1",
        "600.00",
        "90.00",
        "510.00",
    ] in rows
    assert "Asha" not in res.content.decode()
    assert AuditLog.objects.filter(action="payouts.export").exists()


def test_csv_cells_cannot_run_as_formulas(
    people: dict[str, Any], as_role: Any, make_user: Any
) -> None:
    doctor = people["doctor"]
    doctor.user.full_name = '=HYPERLINK("http://evil")'
    doctor.user.save()
    settled(people["client"], doctor, day=WEEK)
    build(WEEK)
    admin, _ = as_role(Role.ADMIN)
    body = admin.get("/api/v1/admin/payouts/export.csv?week=2026-01-05").content.decode()
    assert "'=HYPERLINK" in body
