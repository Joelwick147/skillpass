"""Unauthenticated routes served at the site root, outside /api/v1."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import client_ip
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.models.enums import IssuerStatus
from app.models.issuer import Issuer, IssuerKey
from app.services.verify import verify_token

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "web" / "templates"))

_BANNERS = {
    "valid": ("valid", "✔", "Verified", "Every credential below is genuine and currently valid."),
    "expired": ("expired", "!", "Expired", "At least one credential, or this link, has expired."),
    "revoked": ("revoked", "✖", "Revoked", "At least one credential, or this link, has been revoked."),
    "invalid": ("invalid", "✖", "Not verified", "A signature check failed. Do not rely on these details."),
}
_PILLS = {"valid": "Valid", "expired": "Expired", "revoked": "Revoked", "invalid": "Signature invalid"}

# No scripts, no external resources, no framing.
_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


def _page(
    request: Request, *, banner_key: str, credentials: list, checked_at: datetime,
    code: int = 200, text: str | None = None,
):
    css, icon, title, default_text = _BANNERS[banner_key]
    response = templates.TemplateResponse(
        request,
        "verify.html",
        {
            "banner": {"css": css, "icon": icon, "title": title, "text": text or default_text},
            "credentials": credentials,
            "pill": _PILLS,
            "checked_at": checked_at.strftime("%Y-%m-%d %H:%M UTC"),
        },
        status_code=code,
    )
    response.headers["Content-Security-Policy"] = _CSP
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


@router.get("/v/{token}", response_class=HTMLResponse, include_in_schema=False)
@limiter.limit("60/minute")
def verify_page(request: Request, token: str, db: Session = Depends(get_db)):
    result = verify_token(
        db, token, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    if result is None:
        return _page(
            request, banner_key="invalid", credentials=[],
            checked_at=datetime.now(timezone.utc), code=404,
            text="This link is not valid. Ask the holder for a new one.",
        )
    text = None
    if result.link_state == "expired":
        text = "This share link has expired. Ask the holder for a new one."
    elif result.link_state == "revoked":
        text = "The holder has turned off this share link."
    return _page(
        request, banner_key=result.status, credentials=result.credentials,
        checked_at=result.verified_at, text=text,
    )


@router.get("/issuers/{slug}/did.json", include_in_schema=False)
def did_document(slug: str, db: Session = Depends(get_db)):
    """did:web resolution. Suspended issuers still resolve so old keys can be inspected."""
    issuer = db.scalar(select(Issuer).where(Issuer.slug == slug))
    if issuer is None or issuer.status not in (
        IssuerStatus.approved.value, IssuerStatus.suspended.value
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown issuer")
    keys = db.scalars(
        select(IssuerKey).where(IssuerKey.issuer_id == issuer.id).order_by(IssuerKey.created_at)
    ).all()
    methods = [
        {
            "id": k.key_id,
            "type": "JsonWebKey2020",
            "controller": issuer.did,
            "publicKeyJwk": {"kty": "OKP", "crv": "Ed25519", "x": k.public_key},
        }
        for k in keys
    ]
    return {
        "@context": ["https://www.w3.org/ns/did/v1"],
        "id": issuer.did,
        "verificationMethod": methods,
        "assertionMethod": [k.key_id for k in keys if k.retired_at is None],
    }
