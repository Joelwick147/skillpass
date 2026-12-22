from enum import Enum


class UserRole(str, Enum):
    student = "student"
    issuer = "issuer"
    admin = "admin"


class IssuerStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    suspended = "suspended"


class CredentialState(str, Enum):
    """Stored states. Expiry is computed from validUntil, never stored."""

    pending = "pending"
    accepted = "accepted"
    declined = "declined"
    revoked = "revoked"


def values(enum_cls: type[Enum]) -> str:
    """SQL list for CHECK constraints, e.g. 'a','b'."""
    return ",".join(f"'{e.value}'" for e in enum_cls)
