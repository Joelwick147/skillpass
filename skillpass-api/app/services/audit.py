from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.security import hmac_hex
from app.models.audit import AuditLog

# Exact key names that must never be stored in audit metadata.
# Hashed or prefixed forms such as "claim_token_hash" are allowed.
FORBIDDEN_KEYS = {
    "password", "password_hash", "token", "access_token", "claim_token", "claim_link",
    "link", "url", "secret", "private_key", "private_key_enc", "authorization",
    "email", "student_email", "phone", "signature",
}


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: "[redacted]" if str(k).lower() in FORBIDDEN_KEYS else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


def log_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    actor_id: UUID | None = None,
    entity_id: UUID | None = None,
    metadata: dict | None = None,
    ip: str | None = None,
) -> AuditLog:
    """Adds an audit row to the caller's transaction. The caller commits."""
    row = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata_=redact(metadata or {}),
        ip_hash=hmac_hex(ip) if ip else None,
    )
    db.add(row)
    return row
