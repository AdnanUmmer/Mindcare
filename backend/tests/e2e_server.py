"""Run the API for the frontend's Playwright tests.

Starts a fresh embedded Postgres (outside OneDrive), migrates, seeds one admin and one
specialty, then serves on 127.0.0.1:8001. Every run starts from an empty database.
All keys and passwords here are fixed, publicly known TEST values.

    python tests/e2e_server.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

PORT = os.environ.get("E2E_API_PORT", "8001")
FRONTEND_ORIGINS = os.environ.get(
    "E2E_FRONTEND_ORIGINS", "http://127.0.0.1:3100,http://localhost:3100"
)
ADMIN_EMAIL = "admin@e2e.test"
ADMIN_PHONE = "9000000001"
ADMIN_PASSWORD = "e2e admin password"  # noqa: S105 - test-only credential
# Must match tests/e2e/helpers.ts. Razorpay itself is faked (tests/e2e_razorpay.py).
RAZORPAY_KEY_ID = "rzp_test_E2E000000000000"
RAZORPAY_KEY_SECRET = "e2e-razorpay-secret-not-real"  # noqa: S105 - test-only value

STATE = Path.home() / ".mindcare"


def _remove(path: Path) -> None:
    """Delete a folder, waiting a little for the last run's Postgres to release its log."""
    for _ in range(20):
        if not path.exists():
            return
        try:
            shutil.rmtree(path)
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(path)  # raise the real error


def start_database() -> None:
    if "TEST_DATABASE_URL" in os.environ:  # CI provides a throwaway Postgres
        return
    import pgserver
    import tzdata

    pg_tz = Path(pgserver.__file__).parent / "pginstall" / "share" / "postgresql" / "timezone"
    if not pg_tz.exists():
        shutil.copytree(Path(tzdata.__file__).parent / "zoneinfo", pg_tz)
    pg_ctl = Path(pgserver.__file__).parent / "pginstall" / "bin" / "pg_ctl"
    pid_file = STATE / "e2e-postgres.pid"
    # Playwright kills this script abruptly, so the previous run's Postgres may still be
    # running. It was started detached; shut it down cleanly before reusing the folder.
    if pid_file.exists():
        pid = pid_file.read_text().strip()
        if pid.isdigit():
            # Fixed binary, numeric PID from our own file: no untrusted input.
            subprocess.run(  # noqa: S603
                [str(pg_ctl), "kill", "INT", pid], capture_output=True, check=False
            )
        pid_file.unlink()
    pgdata = STATE / "e2e-pgdata"
    _remove(pgdata)
    pgdata.mkdir(parents=True)
    server = pgserver.get_server(str(pgdata), cleanup_mode="stop")
    pid_file.write_text((pgdata / "postmaster.pid").read_text().splitlines()[0])
    os.environ["TEST_DATABASE_URL"] = server.get_uri()


def main() -> None:
    start_database()
    media = STATE / "e2e-media"
    _remove(media)
    os.environ.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.test",
            "PRIVATE_MEDIA_ROOT": str(media),
            "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost",
            "CSRF_TRUSTED_ORIGINS": FRONTEND_ORIGINS,
            "RAZORPAY_KEY_ID": RAZORPAY_KEY_ID,
            "RAZORPAY_KEY_SECRET": RAZORPAY_KEY_SECRET,
            "RAZORPAY_WEBHOOK_SECRET": "e2e-webhook-secret-not-real",
        }
    )

    import django
    from django.core.management import call_command

    django.setup()
    call_command("migrate", verbosity=0)

    # Never talk to the real Razorpay from tests.
    from apps.payments import gateway
    from tests.e2e_razorpay import E2ERazorpay

    fake = E2ERazorpay()
    gateway.get_gateway = lambda: fake

    from apps.accounts.models import Role, User
    from apps.catalog.models import Specialty

    User.objects.create_user(
        email=ADMIN_EMAIL,
        phone=ADMIN_PHONE,
        password=ADMIN_PASSWORD,
        role=Role.ADMIN,
        full_name="E2E Admin",
    )
    Specialty.objects.get_or_create(slug="anxiety", defaults={"name": "Anxiety and stress"})

    print(f"E2E API ready on http://127.0.0.1:{PORT}", flush=True)
    call_command("runserver", f"127.0.0.1:{PORT}", "--noreload", "--skip-checks")


if __name__ == "__main__":
    main()
