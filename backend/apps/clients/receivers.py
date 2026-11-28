from __future__ import annotations

from typing import Any

from django.utils import timezone

from .models import LanguageAlert


def match_language_alerts(sender: Any, profile: Any, **kwargs: Any) -> None:
    """Mark open alerts for languages the newly approved doctor speaks, and tell the
    clients who asked (in-app, and by email/SMS where those are switched on)."""
    from apps.notifications.services import notify_language_match

    matched = list(
        LanguageAlert.objects.select_related("client", "language").filter(
            matched_at__isnull=True, language__in=profile.languages.all()
        )
    )
    LanguageAlert.objects.filter(pk__in=[a.pk for a in matched]).update(matched_at=timezone.now())
    for alert in matched:
        notify_language_match(alert)
