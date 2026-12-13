"""Starting list of medicines that can't be prescribed by teleconsultation.

Telemedicine Practice Guidelines 2020: drugs in Schedule X of the Drugs and Cosmetics
Rules and narcotic/psychotropic substances under the NDPS Act are prohibited. This list
covers the ones a mental health platform is most likely to meet. It is a STARTING list:
MindCare's lawyer must confirm it, and admins can add or remove entries in Settings.
"""

from django.db import migrations

NDPS = "psychotropic substance under the NDPS Act"
SCHEDULE_X = "Schedule X drug"

SEED = [
    ("alprazolam", NDPS),
    ("bromazepam", NDPS),
    ("chlordiazepoxide", NDPS),
    ("clobazam", NDPS),
    ("clonazepam", NDPS),
    ("diazepam", NDPS),
    ("flunitrazepam", NDPS),
    ("lorazepam", NDPS),
    ("midazolam", NDPS),
    ("nitrazepam", NDPS),
    ("oxazepam", NDPS),
    ("temazepam", NDPS),
    ("phenobarbital", NDPS),
    ("buprenorphine", NDPS),
    ("codeine", "narcotic drug under the NDPS Act"),
    ("tramadol", "controlled under the NDPS Act"),
    ("pentazocine", NDPS),
    ("methylphenidate", SCHEDULE_X),
    ("amphetamine", SCHEDULE_X),
    ("dexamfetamine", SCHEDULE_X),
    ("ketamine", "controlled anaesthetic, not for teleconsultation"),
]


def seed(apps, schema_editor):
    BlockedMedicine = apps.get_model("catalog", "BlockedMedicine")
    for name, reason in SEED:
        BlockedMedicine.objects.get_or_create(name=name, defaults={"reason": reason})


def unseed(apps, schema_editor):
    BlockedMedicine = apps.get_model("catalog", "BlockedMedicine")
    BlockedMedicine.objects.filter(name__in=[n for n, _ in SEED]).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0005_blockedmedicine")]

    operations = [migrations.RunPython(seed, unseed)]
