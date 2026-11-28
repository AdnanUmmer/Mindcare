"""Build weekly statements by hand, e.g. to backfill: --week 2026-01-05."""

import datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.payouts import services


class Command(BaseCommand):
    help = "Build payout statements for a week (default: the last completed week)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--week", help="Any date in the week (YYYY-MM-DD)")

    def handle(self, *args: Any, **options: Any) -> None:
        week = (
            datetime.date.fromisoformat(options["week"])
            if options["week"]
            else services.last_completed_week()
        )
        made = services.build_statements(week)
        self.stdout.write(f"Built {made} statements for the week of {services.week_start(week)}.")
