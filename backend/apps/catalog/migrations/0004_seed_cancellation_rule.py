"""Seed the PRD §5 cancellation policy (all values [CONFIRM])."""

from django.db import migrations
from django.utils import timezone


def seed(apps, schema_editor):
    CancellationRule = apps.get_model("catalog", "CancellationRule")
    if not CancellationRule.objects.exists():
        CancellationRule.objects.create(
            version=1,
            effective_from=timezone.now(),
            free_before_hours=24,
            partial_from_hours=1,
            partial_fee_bps=5000,
            late_fee_bps=10000,
            no_show_fee_bps=10000,
            doctor_cancel_refund_bps=10000,
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_cancellationrule")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
