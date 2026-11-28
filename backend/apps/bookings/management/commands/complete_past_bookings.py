"""Complete sessions: at the end time if both people joined, otherwise once the
24-hour grace period passes. Run every 10 minutes."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.bookings.services import auto_complete_past
from apps.consultations.services import mark_completed_if_both_joined


class Command(BaseCommand):
    help = "Auto-complete confirmed sessions that ended more than 24 hours ago."

    def handle(self, *args: Any, **options: Any) -> None:
        joined = mark_completed_if_both_joined()
        unmarked = auto_complete_past()
        self.stdout.write(f"Completed {joined} attended and {unmarked} unmarked sessions.")
