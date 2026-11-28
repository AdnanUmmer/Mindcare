"""Test settings.

Keys below are fixed, publicly known TEST values. They never protect real data.
If TEST_DATABASE_URL is not set, an embedded Postgres (pgserver) is started
outside the OneDrive-synced folder.
"""

import base64
import os
from pathlib import Path


def _test_key(byte: int) -> str:
    return base64.b64encode(bytes([byte]) * 32).decode()


os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-not-for-real-use")
os.environ.setdefault("MINDCARE_PII_KEYS", f"v1:{_test_key(1)}")
os.environ.setdefault("MINDCARE_DOCUMENT_KEYS", f"v1:{_test_key(2)}")
os.environ.setdefault("MINDCARE_BLIND_INDEX_KEY", _test_key(3))
os.environ.setdefault("MINDCARE_CLINICAL_KEYS", f"v1:{_test_key(4)}")

_local = Path.home() / ".mindcare"
os.environ.setdefault("PRIVATE_MEDIA_ROOT", str(_local / "test-media"))

if "TEST_DATABASE_URL" in os.environ:
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else:
    import shutil

    import pgserver
    import tzdata

    # The Windows pgserver build ships without timezone files, so Postgres rejects
    # "UTC". Python's tzdata package has the same TZif files: copy them in once.
    _pg_tz = Path(pgserver.__file__).parent / "pginstall" / "share" / "postgresql" / "timezone"
    if not _pg_tz.exists():
        shutil.copytree(Path(tzdata.__file__).parent / "zoneinfo", _pg_tz)

    _pgdata = _local / "pgdata"
    _pgdata.mkdir(parents=True, exist_ok=True)
    os.environ["DATABASE_URL"] = pgserver.get_server(str(_pgdata), cleanup_mode=None).get_uri()

from .base import *  # noqa: E402, F403

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
NOTIFY_EMAIL_ENABLED = True
SITE_URL = "https://mindcare.test"

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_STORE_EAGER_RESULT = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher"]
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
REST_FRAMEWORK = {**REST_FRAMEWORK}  # noqa: F405
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "login": "1000/min",
    "mfa": "1000/min",
    "register": "1000/min",
    "directory": "10000/min",
    "password_reset": "10000/min",
    "email_verify": "10000/min",
}

# pgserver logs at interpreter exit, after pytest has closed the streams.
import logging as _logging  # noqa: E402

_logging.getLogger("pgserver").setLevel(_logging.WARNING)
_logging.getLogger("pgserver").propagate = False
