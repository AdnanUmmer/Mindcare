"""Production settings must load (they're used by the Docker image, never by tests).

Loaded in a separate Python process so they can't disturb the test settings.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="  # 32 zero bytes, test-only


def _load(**overrides: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": "test-only-" + "x" * 50,
        "DATABASE_URL": "postgres://u:p@localhost/db",
        "REDIS_URL": "redis://localhost:6379/0",
        "DJANGO_ALLOWED_HOSTS": "mindcare.example.in",
        "MINDCARE_PII_KEYS": f"v1:{KEY}",
        "MINDCARE_DOCUMENT_KEYS": f"v1:{KEY}",
        "MINDCARE_BLIND_INDEX_KEY": KEY,
        "MINDCARE_CLINICAL_KEYS": f"v1:{KEY}",
        **overrides,
    }
    code = (
        "import django; django.setup(); from django.conf import settings as s; "
        "assert not s.DEBUG and s.SESSION_COOKIE_SECURE and s.SECURE_SSL_REDIRECT; "
        "assert not s.MINDCARE_ALLOW_DEMO_ACCOUNTS; print('ok')"
    )
    return subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code], cwd=BACKEND, env=env, capture_output=True, text=True
    )


def test_production_settings_load_and_are_locked_down() -> None:
    res = _load()
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == "ok"


def test_production_refuses_to_start_without_redis() -> None:
    res = _load(REDIS_URL="")
    assert res.returncode != 0
    assert "REDIS_URL is required" in res.stderr


def test_demo_payments_are_refused_with_live_razorpay_keys() -> None:
    res = _load(MINDCARE_DEMO_PAYMENTS="true", RAZORPAY_KEY_ID="rzp_live_ABCDEFGHIJ")
    assert res.returncode != 0
    assert "MINDCARE_DEMO_PAYMENTS can't be used with live" in res.stderr
