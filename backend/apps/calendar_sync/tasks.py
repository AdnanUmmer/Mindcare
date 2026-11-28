from __future__ import annotations

from celery import shared_task

from . import services


@shared_task
def sync_booking(booking_id: str) -> bool:
    return services.sync_booking(booking_id)


@shared_task
def retry_unsynced() -> int:
    return services.retry_unsynced()
