"""Finish refunds, transfer reversals and releases that a Razorpay outage interrupted.
Safe to run any time; run every 15 minutes."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.payments.services import retry_pending


class Command(BaseCommand):
    help = "Retry deferred settlements and transfers."

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(f"Finished {retry_pending()} deferred steps.")
