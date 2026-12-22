"""Pure verification logic. No database access, so it is easy to test.

Callers load rows and pass plain values in.
"""
from datetime import datetime, timezone
from enum import Enum

from app.services.signing import verify_signature


class Status(str, Enum):
    valid = "valid"
    invalid = "invalid"
    expired = "expired"
    revoked = "revoked"


# Higher number = worse. The overall status of a share is its worst credential.
_SEVERITY = {Status.valid: 0, Status.expired: 1, Status.revoked: 2, Status.invalid: 3}


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def credential_status(
    *,
    payload: dict,
    signature: str,
    public_key: str | None,
    revoked_at: datetime | None,
    declined_at: datetime | None = None,
    issuer_suspended: bool,
    now: datetime,
) -> Status:
    """Order matters: a bad signature beats everything, then revocation, then expiry."""
    if public_key is None or not verify_signature(payload, signature, public_key):
        return Status.invalid
    if issuer_suspended or revoked_at is not None or declined_at is not None:
        return Status.revoked
    valid_until = payload.get("validUntil")
    if valid_until and parse_time(valid_until) <= now:
        return Status.expired
    return Status.valid


def share_status(
    *, revoked_at: datetime | None, expires_at: datetime | None, now: datetime
) -> Status | None:
    """Return a terminal status if the share link itself is no longer usable."""
    if revoked_at is not None:
        return Status.revoked
    if expires_at is not None and expires_at <= now:
        return Status.expired
    return None


def overall_status(statuses: list[Status]) -> Status:
    if not statuses:
        return Status.invalid
    return max(statuses, key=lambda s: _SEVERITY[s])


def filter_claims(claims: dict, disclosed: list[str]) -> dict:
    """Server-side disclosure: return only the chosen claim keys that exist."""
    return {k: v for k, v in claims.items() if k in set(disclosed)}
