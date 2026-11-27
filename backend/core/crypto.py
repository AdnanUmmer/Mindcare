"""Field-level encryption and blind indexes.

Every ciphertext is AES-256-GCM with a random 96-bit nonce and associated data
(AAD) that names its purpose (e.g. "accounts.User.email"). Ciphertext copied
into another column or row will not decrypt.

Keyrings are versioned ("v1:<b64>,v2:<b64>"). The last key encrypts; any key
decrypts, so keys can be rotated without downtime. In production the key
material will come from KMS (envelope encryption). This module never logs
plaintext or key material.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

NONCE_BYTES = 12


class DecryptionError(Exception):
    """Raised when ciphertext can't be decrypted. Message never includes data."""


class Keyring:
    def __init__(self, spec: str, name: str) -> None:
        self.name = name
        self._keys: dict[str, bytes] = {}
        self._current: str | None = None
        for entry in (part.strip() for part in spec.split(",") if part.strip()):
            version, _, encoded = entry.partition(":")
            try:
                key = base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ImproperlyConfigured(f"{name}: key {version} is not valid base64") from exc
            if len(key) != 32 or not version:
                raise ImproperlyConfigured(f"{name}: key {version!r} must be 32 bytes")
            self._keys[version] = key
            self._current = version
        if self._current is None:
            raise ImproperlyConfigured(f"{name}: no keys configured")

    def encrypt(self, plaintext: bytes, aad: str) -> bytes:
        assert self._current is not None
        nonce = os.urandom(NONCE_BYTES)
        sealed = AESGCM(self._keys[self._current]).encrypt(nonce, plaintext, aad.encode())
        return self._current.encode() + b":" + nonce + sealed

    def decrypt(self, blob: bytes, aad: str) -> bytes:
        version, sep, rest = blob.partition(b":")
        key = self._keys.get(version.decode(errors="replace"))
        if not sep or key is None or len(rest) <= NONCE_BYTES:
            raise DecryptionError(f"{self.name}: unknown key version or malformed ciphertext")
        try:
            return AESGCM(key).decrypt(rest[:NONCE_BYTES], rest[NONCE_BYTES:], aad.encode())
        except Exception as exc:  # InvalidTag and friends
            raise DecryptionError(f"{self.name}: authentication failed") from exc

    def encrypt_text(self, plaintext: str, aad: str) -> str:
        return base64.b64encode(self.encrypt(plaintext.encode(), aad)).decode()

    def decrypt_text(self, token: str, aad: str) -> str:
        return self.decrypt(base64.b64decode(token), aad).decode()


@lru_cache(maxsize=8)
def _keyring(spec: str, name: str) -> Keyring:
    return Keyring(spec, name)


def pii_keyring() -> Keyring:
    return _keyring(settings.MINDCARE_PII_KEYS, "pii")


def document_keyring() -> Keyring:
    return _keyring(settings.MINDCARE_DOCUMENT_KEYS, "documents")


# --- Blind indexes ----------------------------------------------------------


def blind_index(value: str, purpose: str) -> str:
    key = base64.b64decode(settings.MINDCARE_BLIND_INDEX_KEY)
    message = purpose.encode() + b"\x00" + value.encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def normalise_email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("invalid email")
    return value


_INDIAN_MOBILE = re.compile(r"[6-9]\d{9}")


def normalise_phone(value: str) -> str:
    """Normalise an Indian mobile number to E.164 (+91XXXXXXXXXX)."""
    digits = re.sub(r"[\s\-()]", "", value.strip())
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if not _INDIAN_MOBILE.fullmatch(digits):
        raise ValueError("invalid Indian mobile number")
    return "+91" + digits


def email_index(value: str) -> str:
    return blind_index(normalise_email(value), "user.email")


def phone_index(value: str) -> str:
    return blind_index(normalise_phone(value), "user.phone")
