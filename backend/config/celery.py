"""Celery: background work and the beat schedule (see CELERY_BEAT_SCHEDULE in settings).

Run locally (Windows needs the solo pool):
    celery -A config worker --pool=solo -l info
    celery -A config beat -l info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

app = Celery("mindcare")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
