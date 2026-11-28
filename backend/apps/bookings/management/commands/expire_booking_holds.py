"""Release checkout holds that weren't paid in time. Run every few minutes."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.bookings.services import expire_stale_holds


class Command(BaseCommand):
    help = "Expire unpaid booking holds."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Expired {expire_stale_holds()} holds.")
