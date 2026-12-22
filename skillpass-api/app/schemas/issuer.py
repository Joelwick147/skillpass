import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

_DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9-]{1,63}\.)+[a-z]{2,63}$")


class IssuerApply(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    domain: str = Field(min_length=3, max_length=255)
    logo_url: str | None = Field(default=None, max_length=500)

    @field_validator("domain")
    @classmethod
    def _normalize_domain(cls, v: str) -> str:
        v = v.strip().lower()
        v = re.sub(r"^https?://", "", v).split("/")[0]
        if not _DOMAIN_RE.match(v):
            raise ValueError("enter a valid domain such as unilag.edu.ng")
        return v

    @field_validator("logo_url")
    @classmethod
    def _https_logo(cls, v: str | None) -> str | None:
        if v and not v.startswith("https://"):
            raise ValueError("logo_url must start with https://")
        return v


class IssuerOut(BaseModel):
    id: UUID
    name: str
    slug: str
    domain: str
    did: str
    logo_url: str | None
    status: str
    domain_verified: bool
    # DNS TXT record the issuer can publish so the admin can confirm domain ownership.
    dns_record_name: str
    dns_record_value: str | None
    approved_at: datetime | None
    created_at: datetime


class AdminIssuerOut(IssuerOut):
    owner_email: str


class IssuerPublic(BaseModel):
    name: str
    slug: str
    domain: str
    did: str
    verified: bool
    logo_url: str | None = None


class ApproveRequest(BaseModel):
    # True only after the admin has confirmed the domain (DNS TXT or email on the domain).
    domain_verified: bool = False


class ReasonRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
