from __future__ import annotations

from typing import Any

from django.utils import timezone

from .models import LanguageAlert


def match_language_alerts(sender: Any, profile: Any, **kwargs: Any) -> None:
    """Mark open alerts for languages the newly approved doctor speaks.

    Delivery (email/SMS/push) waits for a notification provider. For now the
    client sees the match in-app.
    """
    LanguageAlert.objects.filter(
        matched_at__isnull=True, language__in=profile.languages.all()
    ).update(matched_at=timezone.now())
