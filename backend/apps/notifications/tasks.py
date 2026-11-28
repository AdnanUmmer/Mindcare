"""Notification jobs (Celery). Scheduled ones are in CELERY_BEAT_SCHEDULE."""

from __future__ import annotations

from celery import shared_task

from . import services


@shared_task
def deliver_notification(notification_id: str) -> str:
    return services.deliver(notification_id)


@shared_task
def queue_reminders() -> int:
    return services.queue_reminders()


@shared_task
def retry_notifications() -> int:
    return services.retry_pending()
