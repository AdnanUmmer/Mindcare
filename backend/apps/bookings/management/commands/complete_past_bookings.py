"""Mark sessions completed if nobody marked them within the grace period. Run hourly."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.bookings.services import auto_complete_past


class Command(BaseCommand):
    help = "Auto-complete confirmed sessions that ended more than 24 hours ago."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Completed {auto_complete_past()} sessions.")
