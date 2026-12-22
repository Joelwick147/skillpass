from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.credential import Credential, Template
from app.models.enums import CredentialState
from app.models.user import User
from app.schemas.share import ShareCreate
from app.services.credentials import utcnow

DEFAULT_EXPIRY_DAYS = 30
MAX_EXPIRY_DAYS = 365


def shareable_keys(template: Template) -> set[str]:
    fields = (template.schema_json or {}).get("fields", [])
    return {f["key"] for f in fields if f.get("shareable", True)}


def resolve_expiry(requested):
    now = utcnow()
    if requested is None:
        return now + timedelta(days=DEFAULT_EXPIRY_DAYS)
    if requested.tzinfo is None:
        from datetime import timezone

        requested = requested.replace(tzinfo=timezone.utc)
    requested = requested.replace(microsecond=0)
    if requested <= now:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "expires_at must be in the future")
    if requested > now + timedelta(days=MAX_EXPIRY_DAYS):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"expires_at can be at most {MAX_EXPIRY_DAYS} days away"
        )
    return requested


def load_shareable(db: Session, user: User, body: ShareCreate) -> list[tuple[Credential, Template]]:
    """Return the student's accepted credentials, after checking every disclosure choice."""
    ids = set(body.credential_ids)
    if set(body.disclosed_fields) != ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "disclosed_fields must list exactly the credentials being shared",
        )
    rows = db.execute(
        select(Credential, Template)
        .join(Template, Credential.template_id == Template.id)
        .where(
            Credential.id.in_(ids),
            Credential.student_id == user.id,
            Credential.status == CredentialState.accepted.value,
        )
    ).all()
    if len(rows) != len(ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credential not found or not shareable")
    for cred, tpl in rows:
        allowed = shareable_keys(tpl) & set(cred.payload_json.get("credentialSubject", {}))
        bad = set(body.disclosed_fields[cred.id]) - allowed
        if bad:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"These fields cannot be shared: {', '.join(sorted(bad))}",
            )
    return [(c, t) for c, t in rows]
