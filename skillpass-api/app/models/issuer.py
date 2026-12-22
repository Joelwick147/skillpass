import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at_col, uuid_pk
from app.models.enums import IssuerStatus, values


class Issuer(Base):
    __tablename__ = "issuers"
    __table_args__ = (
        CheckConstraint(f"status IN ({values(IssuerStatus)})", name="status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # did:web:<api host>:issuers:<slug>, resolved at /issuers/<slug>/did.json
    did: Mapped[str] = mapped_column(String(400), unique=True, nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=IssuerStatus.pending.value
    )
    domain_verification_token: Mapped[str | None] = mapped_column(String(64))
    domain_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()


class IssuerKey(Base):
    __tablename__ = "issuer_keys"

    id: Mapped[uuid.UUID] = uuid_pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Public identifier, e.g. "<slug>#key-1". Credentials reference this value.
    key_id: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(16), nullable=False, default="Ed25519")
    public_key: Mapped[str] = mapped_column(Text, nullable=False)
    # AES-GCM blob. Never returned by any API.
    private_key_enc: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at_col()
    # Set when a newer key replaces this one. Retired keys still verify old credentials.
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
