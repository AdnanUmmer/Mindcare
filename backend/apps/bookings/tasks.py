"""Scheduled booking jobs (run by Celery beat; see CELERY_BEAT_SCHEDULE)."""

from __future__ import annotations

from celery import shared_task

from apps.bookings.services import auto_complete_past, expire_stale_holds
from apps.consultations.services import mark_completed_if_both_joined
from apps.payments.services import retry_pending


@shared_task
def expire_holds() -> int:
    return expire_stale_holds()


@shared_task
def complete_sessions() -> int:
    return mark_completed_if_both_joined() + auto_complete_past()


@shared_task
def retry_settlements() -> int:
    return retry_pending()
