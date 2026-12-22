from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_approved_issuer, require_role
from app.db.session import get_db
from app.models.credential import Template
from app.models.enums import UserRole
from app.models.issuer import Issuer
from app.models.user import User
from app.schemas.template import TemplateCreate, TemplateOut
from app.services.audit import log_event
from app.services.issuers import template_out, vc_type_for

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateOut])
def list_templates(
    user: User = Depends(require_role(UserRole.issuer)), db: Session = Depends(get_db)
):
    """System templates plus the caller's own. Pending issuers can read, not create."""
    issuer = db.scalar(select(Issuer).where(Issuer.owner_user_id == user.id))
    cond = Template.issuer_id.is_(None)
    if issuer:
        cond = or_(cond, Template.issuer_id == issuer.id)
    rows = db.scalars(select(Template).where(cond).order_by(Template.is_system.desc(), Template.name))
    return [template_out(t) for t in rows]


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(
    request: Request,
    body: TemplateCreate,
    issuer: Issuer = Depends(get_approved_issuer),
    db: Session = Depends(get_db),
):
    template = Template(
        issuer_id=issuer.id,
        name=body.name.strip(),
        vc_type=vc_type_for(body.name),
        description=body.description,
        schema_json={
            "evidence_required": body.evidence_required,
            "fields": [f.model_dump() for f in body.claim_fields],
        },
        is_system=False,
    )
    db.add(template)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a template with that name")
    log_event(
        db, action="template.create", entity_type="template", actor_id=issuer.owner_user_id,
        entity_id=template.id, metadata={"issuer_id": str(issuer.id)}, ip=client_ip(request),
    )
    db.commit()
    return template_out(template)
