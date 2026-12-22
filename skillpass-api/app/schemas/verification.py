from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.credential import IssuerBrief


class VerifiedClaim(BaseModel):
    key: str
    label: str
    value: Any


class VerifiedCredentialOut(BaseModel):
    type: str
    issuer: IssuerBrief
    issued_at: str
    valid_until: str | None
    status: str  # valid | invalid | expired | revoked
    claims: list[VerifiedClaim]


class VerificationResponse(BaseModel):
    status: str  # valid | invalid | expired | revoked
    verified_at: datetime
    # Set when the link itself is dead (expired or revoked share). No credentials are returned.
    link_state: str | None = None
    credentials: list[VerifiedCredentialOut]
