from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_approved_issuer, require_role
from app.core.config import get_settings
from app.core.ratelimit import limiter
from app.core.security import hmac_hex, new_token, sha256_hex
from app.db.session import get_db
from app.models.credential import Credential, Template
from app.models.enums import CredentialState, UserRole
from app.models.issuer import Issuer
from app.models.user import User
from app.schemas.credential import (
    CredentialIssue,
    CredentialRevoke,
    IncomingCredentialOut,
    IssuedCredentialOut,
)
from app.services.audit import log_event
from app.services.credentials import (
    ClaimError,
    build_payload,
    claim_link,
    evidence_hash,
    incoming_item,
    utcnow,
    validate_claims,
)
from app.services.issuers import get_active_key
from app.services.signing import decrypt_private_key, sign_payload

router = APIRouter(prefix="/credentials", tags=["credentials"])
claims_router = APIRouter(prefix="/claims", tags=["claims"])
student_only = require_role(UserRole.student)


def _issued_out(cred: Credential, template_name: str, link: str | None = None) -> IssuedCredentialOut:
    return IssuedCredentialOut(
        id=cred.id, template_name=template_name, student_email=cred.student_email,
        status=cred.status, issued_at=cred.issued_at,
        valid_until=cred.payload_json.get("validUntil"),
        accepted_at=cred.accepted_at, declined_at=cred.declined_at,
        revoked_at=cred.revoked_at, revocation_reason=cred.revocation_reason,
        claim_link=link,
    )


def _token_audit(token: str) -> dict:
    """Non-secret identifiers for a claim token. The token itself is never logged."""
    return {"claim_token_prefix": token[:8], "claim_token_hash": sha256_hex(token)}


def _own_credential(db: Session, issuer: Issuer, credential_id: UUID) -> Credential:
    cred = db.get(Credential, credential_id)
    if cred is None or cred.issuer_id != issuer.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credential not found")
    return cred


@router.post("/issue", response_model=IssuedCredentialOut, status_code=status.HTTP_201_CREATED)
def issue(
    request: Request,
    body: CredentialIssue,
    issuer: Issuer = Depends(get_approved_issuer),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    template = db.get(Template, body.template_id)
    if template is None or (template.issuer_id is not None and template.issuer_id != issuer.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    try:
        claims = validate_claims(template, body.claims)
    except ClaimError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))
    if (template.schema_json or {}).get("evidence_required") and not body.evidence_url:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This template requires an evidence link")

    now = utcnow()
    valid_until = None
    if body.valid_until:
        valid_until = body.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        valid_until = valid_until.astimezone(timezone.utc).replace(microsecond=0)
        if valid_until <= now:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "valid_until must be in the future")

    key = get_active_key(db, issuer.id)
    if key is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Issuer has no active signing key")

    credential_id = uuid4()
    payload = build_payload(
        credential_id=credential_id, issuer=issuer, key_id=key.key_id, template=template,
        claims=claims, evidence_url=body.evidence_url, issued_at=now, valid_until=valid_until,
    )
    private = decrypt_private_key(key.private_key_enc, settings.key_encryption_secret, key.key_id)
    signature = sign_payload(payload, private)

    token = new_token()
    email = body.student_email.lower()
    expires = now + timedelta(days=settings.claim_link_expire_days)
    cred = Credential(
        id=credential_id, issuer_id=issuer.id, key_id=key.key_id, template_id=template.id,
        student_email=email, claim_token_hash=sha256_hex(token), claim_token_expires_at=expires,
        payload_json=payload, signature=signature, evidence_url=body.evidence_url,
        evidence_hash=evidence_hash(body.evidence_url, claims),
        status=CredentialState.pending.value, issued_at=now,
    )
    try:
        with db.begin_nested():
            db.add(cred)
            db.flush()
    except IntegrityError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This credential was already issued to that student"
        )
    log_event(
        db, action="credential.issued", entity_type="credential", actor_id=issuer.owner_user_id,
        entity_id=cred.id,
        metadata={
            "issuer_id": str(issuer.id), "template_id": str(template.id),
            "student_email_hash": hmac_hex(email), "claim_expires_at": expires.isoformat(),
            **_token_audit(token),
        },
        ip=client_ip(request),
    )
    db.commit()
    # The raw link appears only in this response.
    return _issued_out(cred, template.name, claim_link(token))


@router.get("/issued", response_model=list[IssuedCredentialOut])
def list_issued(issuer: Issuer = Depends(get_approved_issuer), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Credential, Template.name)
        .join(Template, Credential.template_id == Template.id)
        .where(Credential.issuer_id == issuer.id)
        .order_by(Credential.issued_at.desc())
    ).all()
    return [_issued_out(c, name) for c, name in rows]


@router.post("/{credential_id}/claim-link", response_model=IssuedCredentialOut)
def reissue_claim_link(
    request: Request,
    credential_id: UUID,
    issuer: Issuer = Depends(get_approved_issuer),
    db: Session = Depends(get_db),
):
    """Replaces the claim token. The old link stops working immediately."""
    cred = _own_credential(db, issuer, credential_id)
    if cred.status != CredentialState.pending.value:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Credential is {cred.status}")
    token = new_token()
    cred.claim_token_hash = sha256_hex(token)
    cred.claim_token_expires_at = utcnow() + timedelta(days=get_settings().claim_link_expire_days)
    log_event(
        db, action="credential.link_reissued", entity_type="credential",
        actor_id=issuer.owner_user_id, entity_id=cred.id, metadata=_token_audit(token),
        ip=client_ip(request),
    )
    db.commit()
    return _issued_out(cred, db.get(Template, cred.template_id).name, claim_link(token))


@router.post("/{credential_id}/revoke", response_model=IssuedCredentialOut)
def revoke(
    request: Request,
    credential_id: UUID,
    body: CredentialRevoke,
    issuer: Issuer = Depends(get_approved_issuer),
    db: Session = Depends(get_db),
):
    cred = _own_credential(db, issuer, credential_id)
    if cred.status not in (CredentialState.pending.value, CredentialState.accepted.value):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Credential is {cred.status}")
    cred.status = CredentialState.revoked.value
    cred.revoked_at = utcnow()
    cred.revocation_reason = body.reason
    cred.claim_token_hash = None
    log_event(
        db, action="credential.revoked", entity_type="credential",
        actor_id=issuer.owner_user_id, entity_id=cred.id,
        metadata={"issuer_id": str(issuer.id), "reason": body.reason}, ip=client_ip(request),
    )
    db.commit()
    return _issued_out(cred, db.get(Template, cred.template_id).name)


def _decide(db: Session, user: User, credential_id: UUID, accept: bool, request: Request) -> Credential:
    cred = db.get(Credential, credential_id)
    # A 404 for someone else's credential avoids revealing that it exists.
    if cred is None or cred.student_email != user.email:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credential not found")
    if cred.status != CredentialState.pending.value:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Credential is {cred.status}")
    if cred.claim_token_expires_at and cred.claim_token_expires_at <= utcnow():
        raise HTTPException(status.HTTP_410_GONE, "This offer expired. Ask the issuer for a new link.")
    now = utcnow()
    if accept:
        cred.status = CredentialState.accepted.value
        cred.accepted_at = now
        cred.student_id = user.id
    else:
        cred.status = CredentialState.declined.value
        cred.declined_at = now
    cred.claim_token_hash = None  # single use
    log_event(
        db, action="credential.accepted" if accept else "credential.declined",
        entity_type="credential", actor_id=user.id, entity_id=cred.id,
        metadata={"issuer_id": str(cred.issuer_id)}, ip=client_ip(request),
    )
    db.commit()
    return cred


@router.post("/{credential_id}/accept", response_model=IssuedCredentialOut)
def accept(request: Request, credential_id: UUID, user: User = Depends(student_only),
           db: Session = Depends(get_db)):
    cred = _decide(db, user, credential_id, True, request)
    return _issued_out(cred, db.get(Template, cred.template_id).name)


@router.post("/{credential_id}/reject", response_model=IssuedCredentialOut)
def reject(request: Request, credential_id: UUID, user: User = Depends(student_only),
           db: Session = Depends(get_db)):
    cred = _decide(db, user, credential_id, False, request)
    return _issued_out(cred, db.get(Template, cred.template_id).name)


@claims_router.get("/{token}", response_model=IncomingCredentialOut)
@limiter.limit("30/minute")
def preview_claim(request: Request, token: str, user: User = Depends(student_only),
                  db: Session = Depends(get_db)):
    """Opens a claim link. Only the student whose email matches the credential can see it."""
    cred = db.scalar(select(Credential).where(Credential.claim_token_hash == sha256_hex(token)))
    if (
        cred is None
        or cred.student_email != user.email
        or cred.status != CredentialState.pending.value
        or (cred.claim_token_expires_at and cred.claim_token_expires_at <= utcnow())
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This link is invalid or has expired")
    return incoming_item(cred, db.get(Issuer, cred.issuer_id), db.get(Template, cred.template_id))
