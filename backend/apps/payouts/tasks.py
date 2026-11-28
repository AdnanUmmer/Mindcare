from __future__ import annotations

from celery import shared_task

from . import services


@shared_task
def build_weekly_statements() -> int:
    return services.build_statements(services.last_completed_week())
