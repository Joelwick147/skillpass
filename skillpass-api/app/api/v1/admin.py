from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_role
from app.db.session import get_db
from app.models.credential import Credential
from app.models.enums import CredentialState, IssuerStatus, UserRole
from app.models.issuer import Issuer
from app.models.share import VerificationEvent
from app.models.user import User
from app.schemas.admin import MetricsOut
from app.schemas.issuer import AdminIssuerOut, ApproveRequest, ReasonRequest
from app.services.audit import log_event
from app.services.issuers import create_issuer_key, get_active_key, issuer_out

router = APIRouter(prefix="/admin", tags=["admin"])
admin_only = require_role(UserRole.admin)


def _load(db: Session, issuer_id: UUID) -> Issuer:
    issuer = db.get(Issuer, issuer_id)
    if issuer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Issuer not found")
    return issuer


def _require_status(issuer: Issuer, allowed: set[IssuerStatus]) -> None:
    if issuer.status not in {s.value for s in allowed}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Issuer is {issuer.status}")


def _out(db: Session, issuer: Issuer) -> dict:
    owner = db.get(User, issuer.owner_user_id)
    return AdminIssuerOut(**issuer_out(issuer), owner_email=owner.email if owner else "").model_dump()


@router.get("/metrics", response_model=MetricsOut)
def metrics(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    """The five platform numbers. Anything more belongs in a later analytics task."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)

    def count(model, *conditions) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    return MetricsOut(
        issuers_approved=count(Issuer, Issuer.status == IssuerStatus.approved.value),
        issuers_pending=count(Issuer, Issuer.status == IssuerStatus.pending.value),
        credentials_issued=count(Credential),
        credentials_accepted_last_30_days=count(Credential, Credential.accepted_at >= cutoff),
        verifications_last_30_days=count(VerificationEvent, VerificationEvent.created_at >= cutoff),
        credentials_revoked=count(Credential, Credential.status == CredentialState.revoked.value),
    )


@router.get("/issuers", response_model=list[AdminIssuerOut])
def list_issuers(
    status_filter: str | None = None,
    _: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    q = select(Issuer).order_by(Issuer.created_at.desc())
    if status_filter:
        q = q.where(Issuer.status == status_filter)
    return [_out(db, i) for i in db.scalars(q)]


@router.post("/issuers/{issuer_id}/approve", response_model=AdminIssuerOut)
def approve(
    request: Request,
    issuer_id: UUID,
    body: ApproveRequest,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    issuer = _load(db, issuer_id)
    _require_status(issuer, {IssuerStatus.pending, IssuerStatus.suspended})
    reinstated = issuer.status == IssuerStatus.suspended.value
    now = datetime.now(timezone.utc)
    issuer.status = IssuerStatus.approved.value
    issuer.approved_at = now
    if body.domain_verified and issuer.domain_verified_at is None:
        issuer.domain_verified_at = now
    if get_active_key(db, issuer.id) is None:
        key = create_issuer_key(db, issuer)
        log_event(db, action="issuer.key_created", entity_type="issuer_key", actor_id=admin.id,
                  entity_id=key.id, metadata={"key_id": key.key_id}, ip=client_ip(request))
    log_event(
        db, action="issuer.reinstate" if reinstated else "issuer.approve",
        entity_type="issuer", actor_id=admin.id, entity_id=issuer.id,
        metadata={"domain_verified": issuer.domain_verified_at is not None}, ip=client_ip(request),
    )
    db.commit()
    return _out(db, issuer)


@router.post("/issuers/{issuer_id}/reject", response_model=AdminIssuerOut)
def reject(
    request: Request,
    issuer_id: UUID,
    body: ReasonRequest,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    issuer = _load(db, issuer_id)
    _require_status(issuer, {IssuerStatus.pending})
    issuer.status = IssuerStatus.rejected.value
    log_event(db, action="issuer.reject", entity_type="issuer", actor_id=admin.id,
              entity_id=issuer.id, metadata={"reason": body.reason}, ip=client_ip(request))
    db.commit()
    return _out(db, issuer)


@router.post("/issuers/{issuer_id}/suspend", response_model=AdminIssuerOut)
def suspend(
    request: Request,
    issuer_id: UUID,
    body: ReasonRequest,
    admin: User = Depends(admin_only),
    db: Session = Depends(get_db),
):
    """Existing credentials stop verifying at once because verification checks issuer status."""
    issuer = _load(db, issuer_id)
    _require_status(issuer, {IssuerStatus.approved})
    issuer.status = IssuerStatus.suspended.value
    log_event(db, action="issuer.suspend", entity_type="issuer", actor_id=admin.id,
              entity_id=issuer.id, metadata={"reason": body.reason}, ip=client_ip(request))
    db.commit()
    return _out(db, issuer)
