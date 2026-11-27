"""Encrypted model fields.

Values are encrypted on write and decrypted on read, bound to
"<app_label>.<Model>.<field>" as associated data.

Encryption is non-deterministic: you cannot filter, order or index on these
fields. Use a blind-index column for lookups.
"""

from __future__ import annotations

import datetime
from typing import Any

from django.db import models

from core.crypto import pii_keyring


class EncryptedTextField(models.TextField):
    description = "Text encrypted at rest with the PII keyring"

    def contribute_to_class(self, cls: type[models.Model], name: str, **kwargs: Any) -> None:
        super().contribute_to_class(cls, name, **kwargs)
        self.aad = f"{cls._meta.app_label}.{cls.__name__}.{name}"

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> Any:
        if value is None or value == "":
            return value
        return self._decode(pii_keyring().decrypt_text(value, self.aad))

    def get_prep_value(self, value: Any) -> str | None:
        if value is None:
            return None
        encoded = self._encode(value)
        if encoded == "":
            return ""
        return pii_keyring().encrypt_text(encoded, self.aad)

    def get_lookup(self, lookup_name: str) -> Any:
        if lookup_name not in ("isnull",):
            raise TypeError(f"Encrypted field {self.aad} cannot be queried with {lookup_name!r}")
        return super().get_lookup(lookup_name)

    def _encode(self, value: Any) -> str:
        return str(value)

    def _decode(self, value: str) -> Any:
        return value


class EncryptedDateField(EncryptedTextField):
    description = "Date encrypted at rest with the PII keyring"

    def _encode(self, value: Any) -> str:
        if isinstance(value, str):
            value = datetime.date.fromisoformat(value)
        return value.isoformat() if value else ""

    def _decode(self, value: str) -> Any:
        return datetime.date.fromisoformat(value)

    def to_python(self, value: Any) -> Any:
        if isinstance(value, str) and value:
            return datetime.date.fromisoformat(value)
        return value
