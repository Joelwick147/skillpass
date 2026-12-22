import hashlib
from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.credential import Credential, Template
from app.models.issuer import Issuer, IssuerKey
from app.schemas.credential import (
    FieldInfo,
    IncomingCredentialOut,
    IssuerBrief,
    WalletCredentialOut,
)
from app.services.signing import canonicalize
from app.services.verification import Status, credential_status

MAX_TEXT = 500
MAX_INT = 10**9


class ClaimError(ValueError):
    pass


def utcnow() -> datetime:
    """Current UTC time at second precision, so stored and signed values match."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_claims(template: Template, claims: dict) -> dict:
    """Check claims against the template. Unknown keys are rejected, not dropped."""
    fields = {f["key"]: f for f in (template.schema_json or {}).get("fields", [])}
    unknown = sorted(set(claims) - set(fields))
    if unknown:
        raise ClaimError(f"unknown claim fields: {', '.join(unknown)}")
    clean: dict = {}
    for key, spec in fields.items():
        value = claims.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            if spec.get("required", True):
                raise ClaimError(f"'{key}' is required")
            continue
        kind = spec.get("type", "string")
        if kind == "string":
            if not isinstance(value, str) or len(value) > MAX_TEXT:
                raise ClaimError(f"'{key}' must be text up to {MAX_TEXT} characters")
            clean[key] = value.strip()
        elif kind == "integer":
            if isinstance(value, bool) or not isinstance(value, int) or abs(value) > MAX_INT:
                raise ClaimError(f"'{key}' must be a whole number")
            clean[key] = value
        elif kind == "date":
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                raise ClaimError(f"'{key}' must be a date like 2026-07-01")
            clean[key] = value
    return clean


def evidence_hash(evidence_url: str | None, claims: dict) -> str:
    basis = evidence_url if evidence_url else canonicalize(claims).decode()
    return hashlib.sha256(basis.encode()).hexdigest()


def build_payload(
    *, credential_id: UUID, issuer: Issuer, key_id: str, template: Template,
    claims: dict, evidence_url: str | None, issued_at: datetime, valid_until: datetime | None,
) -> dict:
    payload = {
        "@context": ["https://www.w3.org/ns/credentials/v2"],
        "id": f"urn:uuid:{credential_id}",
        "type": ["VerifiableCredential", template.vc_type],
        "issuer": issuer.did,
        "keyId": key_id,
        "validFrom": iso_z(issued_at),
        "validUntil": iso_z(valid_until) if valid_until else None,
        "credentialSubject": claims,
    }
    if evidence_url:
        payload["evidence"] = evidence_url
    return payload


def claim_link(token: str) -> str:
    return f"{get_settings().frontend_url.rstrip('/')}/claim/{token}"


def issuer_brief(issuer: Issuer) -> IssuerBrief:
    return IssuerBrief(
        name=issuer.name, slug=issuer.slug, domain=issuer.domain,
        verified=issuer.domain_verified_at is not None,
    )


def effective_status(cred: Credential, issuer: Issuer, key: IssuerKey | None) -> Status:
    return credential_status(
        payload=cred.payload_json,
        signature=cred.signature,
        public_key=key.public_key if key else None,
        revoked_at=cred.revoked_at,
        declined_at=cred.declined_at,
        issuer_suspended=issuer.status == "suspended",
        now=utcnow(),
    )


def field_infos(template: Template, claims: dict) -> list[FieldInfo]:
    """Template fields that this credential actually has, in template order."""
    return [
        FieldInfo(key=f["key"], label=f.get("label", f["key"]), shareable=f.get("shareable", True))
        for f in (template.schema_json or {}).get("fields", [])
        if f["key"] in claims
    ]


def wallet_item(
    cred: Credential, issuer: Issuer, template: Template, key: IssuerKey | None
) -> WalletCredentialOut:
    return WalletCredentialOut(
        id=cred.id,
        issuer=issuer_brief(issuer),
        template_name=template.name,
        vc_type=template.vc_type,
        claims=cred.payload_json.get("credentialSubject", {}),
        claim_fields=field_infos(template, cred.payload_json.get("credentialSubject", {})),
        evidence_url=cred.evidence_url,
        issued_at=cred.issued_at,
        valid_until=cred.payload_json.get("validUntil"),
        accepted_at=cred.accepted_at,
        status=effective_status(cred, issuer, key).value,
        revoked_at=cred.revoked_at,
        revocation_reason=cred.revocation_reason,
    )


def incoming_item(cred: Credential, issuer: Issuer, template: Template) -> IncomingCredentialOut:
    return IncomingCredentialOut(
        id=cred.id,
        issuer=issuer_brief(issuer),
        template_name=template.name,
        claims=cred.payload_json.get("credentialSubject", {}),
        claim_fields=field_infos(template, cred.payload_json.get("credentialSubject", {})),
        evidence_url=cred.evidence_url,
        issued_at=cred.issued_at,
        offer_expires_at=cred.claim_token_expires_at,
    )


def load_keys(db: Session, key_ids: set[str]) -> dict[str, IssuerKey]:
    if not key_ids:
        return {}
    return {k.key_id: k for k in db.scalars(select(IssuerKey).where(IssuerKey.key_id.in_(key_ids)))}
