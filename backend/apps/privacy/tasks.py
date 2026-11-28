from __future__ import annotations

from celery import shared_task

from . import services


@shared_task
def purge_expired_clinical_records() -> int:
    return services.purge_expired_clinical_records()


@shared_task
def purge_expired_exports() -> int:
    return services.purge_expired_exports()
