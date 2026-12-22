from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_role
from app.db.session import get_db
from app.models.credential import Credential, Template
from app.models.enums import CredentialState, UserRole
from app.models.issuer import Issuer
from app.models.user import User
from app.schemas.credential import IncomingCredentialOut, WalletCredentialOut
from app.services.credentials import incoming_item, load_keys, utcnow, wallet_item

router = APIRouter(prefix="/wallet", tags=["wallet"])
student_only = require_role(UserRole.student)

_WALLET_STATES = (CredentialState.accepted.value, CredentialState.revoked.value)


@router.get("", response_model=list[WalletCredentialOut])
def wallet(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Accepted credentials, including revoked ones, which stay visible with a revoked status."""
    rows = db.execute(
        select(Credential, Issuer, Template)
        .join(Issuer, Credential.issuer_id == Issuer.id)
        .join(Template, Credential.template_id == Template.id)
        .where(Credential.student_id == user.id, Credential.status.in_(_WALLET_STATES))
        .order_by(Credential.issued_at.desc())
    ).all()
    keys = load_keys(db, {c.key_id for c, _, _ in rows})
    return [wallet_item(c, i, t, keys.get(c.key_id)) for c, i, t in rows]


@router.get("/incoming", response_model=list[IncomingCredentialOut])
def incoming(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Offers waiting for the student to accept or decline."""
    rows = db.execute(
        select(Credential, Issuer, Template)
        .join(Issuer, Credential.issuer_id == Issuer.id)
        .join(Template, Credential.template_id == Template.id)
        .where(
            Credential.student_email == user.email,
            Credential.status == CredentialState.pending.value,
        )
        .order_by(Credential.issued_at.desc())
    ).all()
    now = utcnow()
    return [
        incoming_item(c, i, t) for c, i, t in rows
        if not (c.claim_token_expires_at and c.claim_token_expires_at <= now)
    ]


@router.get("/{credential_id}", response_model=WalletCredentialOut)
def wallet_detail(credential_id: UUID, user: User = Depends(student_only),
                  db: Session = Depends(get_db)):
    row = db.execute(
        select(Credential, Issuer, Template)
        .join(Issuer, Credential.issuer_id == Issuer.id)
        .join(Template, Credential.template_id == Template.id)
        .where(
            Credential.id == credential_id,
            Credential.student_id == user.id,
            Credential.status.in_(_WALLET_STATES),
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credential not found")
    cred, issuer, template = row
    keys = load_keys(db, {cred.key_id})
    return wallet_item(cred, issuer, template, keys.get(cred.key_id))
