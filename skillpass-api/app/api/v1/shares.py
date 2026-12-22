from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_role
from app.core.config import get_settings
from app.core.security import new_token, sha256_hex
from app.db.session import get_db
from app.models.credential import Credential, Template
from app.models.enums import UserRole
from app.models.share import Share, ShareCredential
from app.models.user import User
from app.schemas.share import ShareCreate, ShareCreated, ShareOut, SharedCredentialBrief
from app.services.audit import log_event
from app.services.credentials import utcnow
from app.services.sharing import load_shareable, resolve_expiry
from app.services.verification import share_status

router = APIRouter(prefix="/shares", tags=["shares"])
student_only = require_role(UserRole.student)


def _share_out(db: Session, share: Share) -> ShareOut:
    rows = db.execute(
        select(ShareCredential, Template.name)
        .join(Credential, Credential.id == ShareCredential.credential_id)
        .join(Template, Template.id == Credential.template_id)
        .where(ShareCredential.share_id == share.id)
    ).all()
    state = share_status(revoked_at=share.revoked_at, expires_at=share.expires_at, now=utcnow())
    return ShareOut(
        id=share.id, label=share.label, status=state.value if state else "active",
        created_at=share.created_at, expires_at=share.expires_at, revoked_at=share.revoked_at,
        view_count=share.view_count,
        credentials=[
            SharedCredentialBrief(
                credential_id=sc.credential_id, template_name=name, shared_fields=sc.disclosed_fields
            )
            for sc, name in rows
        ],
    )


@router.post("", response_model=ShareCreated, status_code=status.HTTP_201_CREATED)
def create_share(
    request: Request,
    body: ShareCreate,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    pairs = load_shareable(db, user, body)
    expires = resolve_expiry(body.expires_at)
    token = new_token()
    share = Share(
        student_id=user.id, token_hash=sha256_hex(token), expires_at=expires,
        label=body.label.strip() if body.label else None,
    )
    db.add(share)
    db.flush()
    for cred, _tpl in pairs:
        db.add(
            ShareCredential(
                share_id=share.id, credential_id=cred.id,
                disclosed_fields=sorted(set(body.disclosed_fields[cred.id])),
            )
        )
    log_event(
        db, action="share.created", entity_type="share", actor_id=user.id, entity_id=share.id,
        metadata={
            "credential_ids": [str(c.id) for c, _ in pairs],
            "expires_at": expires.isoformat(),
            "token_prefix": token[:8], "token_hash": sha256_hex(token),
        },
        ip=client_ip(request),
    )
    db.commit()
    url = f"{get_settings().public_base_url.rstrip('/')}/v/{token}"
    return ShareCreated(id=share.id, url=url, expires_at=expires, label=share.label)


@router.get("", response_model=list[ShareOut])
def list_shares(user: User = Depends(student_only), db: Session = Depends(get_db)):
    shares = db.scalars(
        select(Share).where(Share.student_id == user.id).order_by(Share.created_at.desc())
    ).all()
    return [_share_out(db, s) for s in shares]


@router.delete("/{share_id}", response_model=ShareOut)
def revoke_share(
    request: Request,
    share_id: UUID,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    share = db.get(Share, share_id)
    if share is None or share.student_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Share not found")
    if share.revoked_at is None:
        share.revoked_at = utcnow()
        log_event(
            db, action="share.revoked", entity_type="share", actor_id=user.id,
            entity_id=share.id, ip=client_ip(request),
        )
        db.commit()
    return _share_out(db, share)
