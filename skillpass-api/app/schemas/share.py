from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ShareCreate(BaseModel):
    credential_ids: list[UUID] = Field(min_length=1, max_length=20)
    # credential id -> claim keys to display. Every credential needs an explicit list
    # (it may be empty) so nothing is shared by accident.
    disclosed_fields: dict[UUID, list[str]]
    # Defaults to 30 days. Maximum 365 days.
    expires_at: datetime | None = None
    label: str | None = Field(default=None, max_length=120)


class ShareCreated(BaseModel):
    id: UUID
    # The only time the full link is returned. Only a hash of the token is stored.
    url: str
    expires_at: datetime
    label: str | None


class SharedCredentialBrief(BaseModel):
    credential_id: UUID
    template_name: str
    shared_fields: list[str]


class ShareOut(BaseModel):
    id: UUID
    label: str | None
    status: str  # active | expired | revoked
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    view_count: int
    credentials: list[SharedCredentialBrief]
