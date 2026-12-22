import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, created_at_col, uuid_pk
from app.models.enums import CredentialState, values


class Template(Base):
    """issuer_id is NULL for the four system templates."""

    __tablename__ = "templates"
    __table_args__ = (
        Index(
            "uq_templates_issuer_name",
            "issuer_id",
            "name",
            unique=True,
            postgresql_where=text("issuer_id IS NOT NULL"),
        ),
        Index(
            "uq_templates_system_name",
            "name",
            unique=True,
            postgresql_where=text("issuer_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    issuer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issuers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # VC type added to the credential, e.g. "BootcampCompletionCredential".
    vc_type: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # {"fields": [{"key","label","type","required","shareable"}], "evidence_required": bool}
    schema_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = created_at_col()


class Credential(Base):
    __tablename__ = "credentials"
    __table_args__ = (
        CheckConstraint(f"status IN ({values(CredentialState)})", name="status"),
        # FR-4.5: same student, template and evidence cannot be issued twice.
        Index(
            "uq_credentials_dedup",
            "student_email",
            "template_id",
            "evidence_hash",
            unique=True,
        ),
        Index("ix_credentials_claim_token_hash", "claim_token_hash"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issuers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    key_id: Mapped[str] = mapped_column(
        String(200), ForeignKey("issuer_keys.key_id"), nullable=False
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("templates.id", ondelete="RESTRICT"), nullable=False
    )
    # NULL until the student claims the credential.
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    student_email: Mapped[str] = mapped_column(String(320), nullable=False)
    claim_token_hash: Mapped[str | None] = mapped_column(String(64))
    claim_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # The exact object that was signed. Verification never rebuilds it from other columns.
    payload_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    signature: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_url: Mapped[str | None] = mapped_column(Text)
    evidence_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=CredentialState.pending.value, index=True
    )
    issued_at: Mapped[datetime] = created_at_col()
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    declined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(Text)
