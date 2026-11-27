"""Cross-cutting safeguards: encryption at rest, audit integrity, log redaction."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from django.db import connection

from apps.accounts.models import Role, User
from apps.audit.models import AuditLog
from apps.audit.services import audit, verify_chain
from core.crypto import DecryptionError, Keyring, normalise_phone
from core.logging import RedactSensitiveFilter, redact

pytestmark = pytest.mark.django_db


def test_pii_is_encrypted_in_the_database(make_user: Any) -> None:
    user = make_user(Role.CLIENT, email="secret@example.test", full_name="Priya Sharma")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT email, phone, full_name, date_of_birth FROM accounts_user WHERE id = %s",
            [user.id],
        )
        row = cursor.fetchone()
    blob = " ".join(str(v) for v in row)
    assert "secret@example.test" not in blob
    assert "Priya" not in blob
    assert user.phone[3:] not in blob
    assert "1990" not in blob
    fresh = User.objects.get(pk=user.pk)
    assert fresh.email == "secret@example.test"
    assert fresh.full_name == "Priya Sharma"


def test_ciphertext_cannot_be_moved_between_columns(make_user: Any) -> None:
    user = make_user(Role.CLIENT)
    with connection.cursor() as cursor:
        cursor.execute("UPDATE accounts_user SET full_name = email WHERE id = %s", [user.id])
    with pytest.raises(DecryptionError):
        User.objects.get(pk=user.pk).full_name  # noqa: B018


def test_encrypted_fields_cannot_be_filtered() -> None:
    with pytest.raises(TypeError):
        list(User.objects.filter(email="x@example.test"))


def test_keyring_rotation_decrypts_old_values() -> None:
    old = Keyring("v1:" + "A" * 43 + "=", "t")
    token = old.encrypt_text("hello", "aad")
    rotated = Keyring("v1:" + "A" * 43 + "=,v2:" + "B" * 43 + "=", "t")
    assert rotated.decrypt_text(token, "aad") == "hello"
    assert rotated.encrypt_text("hi", "aad").startswith("djI6")  # base64 of "v2:"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("9876543210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("09876543210", "+919876543210"),
        ("919876543210", "+919876543210"),
    ],
)
def test_phone_normalisation(raw: str, expected: str) -> None:
    assert normalise_phone(raw) == expected


def test_audit_log_is_append_only(make_user: Any) -> None:
    entry = audit("test.event", actor=make_user(Role.ADMIN))
    with pytest.raises(PermissionError):
        entry.save()
    with pytest.raises(PermissionError):
        entry.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.update(action="x")


def test_audit_chain_detects_tampering(make_user: Any) -> None:
    admin = make_user(Role.ADMIN)
    for i in range(3):
        audit("test.event", actor=admin, metadata={"count": i})
    assert verify_chain() is None
    with connection.cursor() as cursor:
        cursor.execute("UPDATE audit_auditlog SET action = 'forged' WHERE seq = 2")
    assert verify_chain() == 2


def test_audit_rejects_unlisted_or_complex_metadata() -> None:
    with pytest.raises(ValueError):
        audit("test.event", metadata={"note_text": "anything"})
    with pytest.raises(ValueError):
        audit("test.event", metadata={"role": {"nested": "dict"}})


def test_redaction_scrubs_email_and_phone() -> None:
    text = redact("user priya@example.com called from +91 98765 43210 and 9876543210")
    assert "priya@example.com" not in text
    assert "98765" not in text
    assert "[redacted-email]" in text and "[redacted-phone]" in text


def test_redaction_filter_applies_to_args_and_tracebacks() -> None:
    record = logging.LogRecord(
        "x", logging.ERROR, __file__, 1, "login for %s", ("a@b.example",), None
    )
    try:
        raise ValueError("bad phone 9876543210")
    except ValueError:
        import sys

        record.exc_info = sys.exc_info()
    RedactSensitiveFilter().filter(record)
    assert "a@b.example" not in record.getMessage()
    assert "9876543210" not in (record.exc_text or "")


def test_user_str_has_no_personal_data(make_user: Any) -> None:
    user = make_user(Role.CLIENT, full_name="Priya Sharma", email="p@example.test")
    assert "Priya" not in str(user) and "p@example.test" not in str(user)


def test_create_superuser_is_disabled() -> None:
    with pytest.raises(NotImplementedError):
        User.objects.create_superuser()
