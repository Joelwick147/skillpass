import re
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.credential import Template
from app.models.issuer import Issuer, IssuerKey
from app.schemas.issuer import IssuerOut
from app.schemas.template import TemplateOut
from app.services.signing import encrypt_private_key, generate_keypair


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50].strip("-")
    return slug or "issuer"


def unique_slug(db: Session, name: str) -> str:
    base = slugify(name)
    slug = base
    while db.scalar(select(Issuer.id).where(Issuer.slug == slug)):
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


def make_did(slug: str) -> str:
    return f"did:web:{get_settings().host}:issuers:{slug}"


def create_issuer_key(db: Session, issuer: Issuer) -> IssuerKey:
    """Generate an Ed25519 key. The private half is stored encrypted and never returned."""
    count = db.scalar(select(func.count()).select_from(IssuerKey).where(IssuerKey.issuer_id == issuer.id))
    key_id = f"{issuer.did}#key-{(count or 0) + 1}"
    raw_private, public = generate_keypair()
    key = IssuerKey(
        issuer_id=issuer.id,
        key_id=key_id,
        public_key=public,
        private_key_enc=encrypt_private_key(raw_private, get_settings().key_encryption_secret, key_id),
    )
    db.add(key)
    db.flush()
    return key


def get_active_key(db: Session, issuer_id) -> IssuerKey | None:
    return db.scalar(
        select(IssuerKey)
        .where(IssuerKey.issuer_id == issuer_id, IssuerKey.retired_at.is_(None))
        .order_by(IssuerKey.created_at.desc())
    )


def issuer_out(issuer: Issuer) -> dict:
    data = IssuerOut(
        id=issuer.id, name=issuer.name, slug=issuer.slug, domain=issuer.domain,
        did=issuer.did, logo_url=issuer.logo_url, status=issuer.status,
        domain_verified=issuer.domain_verified_at is not None,
        dns_record_name=f"_skillpass.{issuer.domain}",
        dns_record_value=(
            f"skillpass-verify={issuer.domain_verification_token}"
            if issuer.domain_verification_token else None
        ),
        approved_at=issuer.approved_at, created_at=issuer.created_at,
    )
    return data.model_dump()


def template_out(t: Template) -> TemplateOut:
    schema = t.schema_json or {}
    return TemplateOut(
        id=t.id, issuer_id=t.issuer_id, name=t.name, vc_type=t.vc_type,
        description=t.description, claim_fields=schema.get("fields", []),
        evidence_required=bool(schema.get("evidence_required", False)),
        is_system=t.is_system,
    )


def vc_type_for(name: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", name)
    camel = "".join(w.capitalize() for w in words)
    if not camel or not camel[0].isalpha():
        camel = "Custom" + camel
    return f"{camel[:60]}Credential"
