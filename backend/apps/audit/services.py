from __future__ import annotations

import hashlib
import json
from typing import Any

from django.db import connection, transaction
from django.http import HttpRequest

from .models import AuditLog

# Only these metadata keys may be recorded. Values must be simple scalars or
# lists of them. Anything else is a bug and is rejected loudly.
ALLOWED_METADATA_KEYS = frozenset(
    {
        "from_status",
        "to_status",
        "doc_type",
        "document_id",
        "fields_changed",
        "role",
        "mfa_method",
        "setting",
        "version",
        "count",
        "amount_paise",
        "reason_code",
        "outcome",
        "result",
    }
)
_SCALARS = (str, int, bool, type(None))
_LOCK_KEY = 0x4D43_4155  # "MCAU": serialises hash-chain appends


def _check_metadata(metadata: dict[str, Any]) -> None:
    for key, value in metadata.items():
        if key not in ALLOWED_METADATA_KEYS:
            raise ValueError(f"Audit metadata key {key!r} is not allow-listed")
        values = value if isinstance(value, list) else [value]
        if not all(isinstance(v, _SCALARS) for v in values):
            raise ValueError(f"Audit metadata {key!r} must be scalar")


def _digest(entry: AuditLog) -> str:
    payload = json.dumps(
        {
            "seq": entry.seq,
            "actor": str(entry.actor_id) if entry.actor_id else None,
            "actor_role": entry.actor_role,
            "action": entry.action,
            "target_type": entry.target_type,
            "target_id": entry.target_id,
            "ip": entry.ip,
            "metadata": entry.metadata,
            "prev_hash": entry.prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _client_ip(request: HttpRequest | None) -> str | None:
    if request is None:
        return None
    return getattr(request, "axes_ip_address", None) or request.META.get("REMOTE_ADDR")


def audit(
    action: str,
    *,
    request: HttpRequest | None = None,
    actor: Any = None,
    target: Any = None,
    target_type: str = "",
    target_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    metadata = metadata or {}
    _check_metadata(metadata)
    if actor is None and request is not None and getattr(request, "user", None):
        actor = request.user if request.user.is_authenticated else None
    if target is not None:
        target_type = target_type or target._meta.label_lower
        target_id = target_id or str(target.pk)

    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_KEY])
        last = AuditLog.objects.order_by("-seq").only("seq", "hash").first()
        entry = AuditLog(
            seq=(last.seq + 1) if last else 1,
            actor=actor,
            actor_role=getattr(actor, "role", "") if actor else "system",
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=_client_ip(request),
            user_agent=(request.META.get("HTTP_USER_AGENT", "")[:256] if request else ""),
            metadata=metadata,
            prev_hash=last.hash if last else "",
        )
        entry.hash = _digest(entry)
        entry.save()
    return entry


def verify_chain() -> int | None:
    """Return the seq of the first broken entry, or None if the chain is intact."""
    prev = ""
    for entry in AuditLog.objects.order_by("seq").iterator():
        if entry.prev_hash != prev or entry.hash != _digest(entry):
            return entry.seq
        prev = entry.hash
    return None
