"""Public verification. Reads current state from the database on every request,
so revocation, suspension and expiry show immediately.
"""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import hmac_hex, sha256_hex
from app.models.credential import Credential, Template
from app.models.issuer import Issuer
from app.models.share import Share, ShareCredential, VerificationEvent
from app.schemas.verification import VerificationResponse, VerifiedClaim, VerifiedCredentialOut
from app.services.credentials import effective_status, issuer_brief, load_keys, utcnow
from app.services.sharing import shareable_keys
from app.services.verification import Status, filter_claims, overall_status, share_status


def _claims_for_display(cred: Credential, tpl: Template, disclosed: list[str]) -> list[VerifiedClaim]:
    subject = cred.payload_json.get("credentialSubject", {})
    # Intersect with the template's shareable fields again, so a hidden field can never
    # appear even if a share row were altered.
    allowed = [k for k in disclosed if k in shareable_keys(tpl)]
    chosen = filter_claims(subject, allowed)
    labels = {f["key"]: f.get("label", f["key"]) for f in (tpl.schema_json or {}).get("fields", [])}
    order = [f["key"] for f in (tpl.schema_json or {}).get("fields", [])]
    return [
        VerifiedClaim(key=k, label=labels.get(k, k), value=chosen[k]) for k in order if k in chosen
    ]


def verify_token(
    db: Session, token: str, *, ip: str | None, user_agent: str | None
) -> VerificationResponse | None:
    """Returns None when the token matches no share. Commits the event and view count."""
    share = db.scalar(select(Share).where(Share.token_hash == sha256_hex(token)))
    if share is None:
        return None
    now = utcnow()

    dead = share_status(revoked_at=share.revoked_at, expires_at=share.expires_at, now=now)
    if dead is not None:
        result = VerificationResponse(
            status=dead.value, verified_at=now, link_state=dead.value, credentials=[]
        )
    else:
        rows = db.execute(
            select(Credential, Issuer, Template, ShareCredential.disclosed_fields)
            .join(ShareCredential, ShareCredential.credential_id == Credential.id)
            .join(Issuer, Credential.issuer_id == Issuer.id)
            .join(Template, Credential.template_id == Template.id)
            .where(ShareCredential.share_id == share.id)
            .order_by(Credential.issued_at)
        ).all()
        keys = load_keys(db, {c.key_id for c, _, _, _ in rows})
        items: list[VerifiedCredentialOut] = []
        statuses: list[Status] = []
        for cred, issuer, tpl, disclosed in rows:
            st = effective_status(cred, issuer, keys.get(cred.key_id))
            statuses.append(st)
            items.append(
                VerifiedCredentialOut(
                    type=tpl.name,
                    issuer=issuer_brief(issuer),
                    issued_at=cred.payload_json.get("validFrom", ""),
                    valid_until=cred.payload_json.get("validUntil"),
                    status=st.value,
                    # Never display content that failed signature verification.
                    claims=[] if st == Status.invalid else _claims_for_display(cred, tpl, disclosed),
                )
            )
        result = VerificationResponse(
            status=overall_status(statuses).value, verified_at=now, credentials=items
        )

    db.add(
        VerificationEvent(
            share_id=share.id, result=result.status,
            ip_hash=hmac_hex(ip) if ip else None,
            user_agent=(user_agent or "")[:200] or None,
        )
    )
    # Atomic increment, so concurrent verifications do not lose counts.
    db.execute(update(Share).where(Share.id == share.id).values(view_count=Share.view_count + 1))
    db.expire(share, ["view_count"])
    db.commit()
    return result
