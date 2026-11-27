"""Seed PRD v1 defaults. Languages and money values are still [CONFIRM] in the PRD.

Admins change these later by adding new versions, never by editing this file.
"""

from django.db import migrations
from django.utils import timezone

LANGUAGES = [
    ("en", "English"),
    ("hi", "Hindi"),
    ("ml", "Malayalam"),
    ("ta", "Tamil"),
    ("kn", "Kannada"),
    ("ur", "Urdu"),
]


def seed(apps, schema_editor):
    Language = apps.get_model("catalog", "Language")
    PlatformSettings = apps.get_model("catalog", "PlatformSettings")
    for order, (code, name) in enumerate(LANGUAGES):
        Language.objects.get_or_create(code=code, defaults={"name": name, "sort_order": order})
    if not PlatformSettings.objects.exists():
        PlatformSettings.objects.create(
            version=1,
            effective_from=timezone.now(),
            commission_bps=1500,
            video_fee_floor_paise=39900,
            video_fee_ceiling_paise=200000,
            video_fee_default_paise=59900,
            chat_fee_floor_paise=29900,
            chat_fee_ceiling_paise=150000,
            chat_fee_default_paise=39900,
            lead_time_minutes=60,
            session_minutes=50,
        )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
