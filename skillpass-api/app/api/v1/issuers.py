import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_role
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models.enums import IssuerStatus, UserRole
from app.models.issuer import Issuer
from app.models.user import User
from app.schemas.issuer import IssuerApply, IssuerOut, IssuerPublic
from app.services.audit import log_event
from app.services.issuers import issuer_out, make_did, unique_slug

router = APIRouter(prefix="/issuers", tags=["issuers"])


def public_view(i: Issuer) -> IssuerPublic:
    return IssuerPublic(
        name=i.name, slug=i.slug, domain=i.domain, did=i.did,
        verified=i.domain_verified_at is not None, logo_url=i.logo_url,
    )


@router.get("", response_model=list[IssuerPublic])
def list_issuers(db: Session = Depends(get_db)):
    """Public registry of approved issuers."""
    rows = db.scalars(
        select(Issuer).where(Issuer.status == IssuerStatus.approved.value).order_by(Issuer.name)
    )
    return [public_view(i) for i in rows]


@router.get("/me", response_model=IssuerOut)
def my_issuer(user: User = Depends(require_role(UserRole.issuer)), db: Session = Depends(get_db)):
    issuer = db.scalar(select(Issuer).where(Issuer.owner_user_id == user.id))
    if issuer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No issuer application yet")
    return issuer_out(issuer)


@router.post("/apply", response_model=IssuerOut, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/hour")
def apply(
    request: Request,
    body: IssuerApply,
    user: User = Depends(require_role(UserRole.issuer)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Issuer.id).where(Issuer.owner_user_id == user.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an issuer application")
    if db.scalar(select(Issuer.id).where(Issuer.domain == body.domain)):
        raise HTTPException(status.HTTP_409_CONFLICT, "That domain is already registered")
    slug = unique_slug(db, body.name)
    issuer = Issuer(
        owner_user_id=user.id, name=body.name.strip(), slug=slug, domain=body.domain,
        did=make_did(slug), logo_url=body.logo_url, status=IssuerStatus.pending.value,
        domain_verification_token=secrets.token_hex(16),
    )
    db.add(issuer)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Issuer already exists")
    log_event(
        db, action="issuer.apply", entity_type="issuer", actor_id=user.id,
        entity_id=issuer.id, metadata={"domain": issuer.domain}, ip=client_ip(request),
    )
    db.commit()
    return issuer_out(issuer)
