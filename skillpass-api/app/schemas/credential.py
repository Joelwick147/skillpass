from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class CredentialIssue(BaseModel):
    student_email: EmailStr
    template_id: UUID
    claims: dict[str, Any] = Field(min_length=1, max_length=30)
    evidence_url: str | None = Field(default=None, max_length=500)
    valid_until: datetime | None = None

    @field_validator("evidence_url")
    @classmethod
    def _https(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith("https://"):
            raise ValueError("evidence_url must start with https://")
        return v


class CredentialRevoke(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class IssuedCredentialOut(BaseModel):
    """Issuer's view of a credential they issued."""

    id: UUID
    template_name: str
    student_email: str
    status: str
    issued_at: datetime
    valid_until: str | None
    accepted_at: datetime | None
    declined_at: datetime | None
    revoked_at: datetime | None
    revocation_reason: str | None
    # Present only in the response that creates or re-issues the link. Never stored or logged.
    claim_link: str | None = None


class IssuerBrief(BaseModel):
    name: str
    slug: str
    domain: str
    verified: bool


class FieldInfo(BaseModel):
    key: str
    label: str
    # False means the template never allows this claim on a share link.
    shareable: bool


class WalletCredentialOut(BaseModel):
    id: UUID
    issuer: IssuerBrief
    template_name: str
    vc_type: str
    claims: dict[str, Any]
    claim_fields: list[FieldInfo]
    evidence_url: str | None
    issued_at: datetime
    valid_until: str | None
    accepted_at: datetime | None
    # valid | invalid | expired | revoked, computed on every request
    status: str
    revoked_at: datetime | None
    revocation_reason: str | None


class IncomingCredentialOut(BaseModel):
    id: UUID
    issuer: IssuerBrief
    template_name: str
    claims: dict[str, Any]
    claim_fields: list[FieldInfo]
    evidence_url: str | None
    issued_at: datetime
    offer_expires_at: datetime | None
