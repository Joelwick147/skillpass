from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.enums import IssuerStatus, UserRole
from app.models.issuer import Issuer
from app.models.user import User

_bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _unauthorized() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise _unauthorized()
    try:
        payload = decode_access_token(creds.credentials)
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise _unauthorized()
    user = db.get(User, user_id)
    # The role is read from the database on every request, not from the token,
    # so a role change or deactivation takes effect immediately.
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


def require_role(*roles: UserRole):
    allowed = {r.value for r in roles}

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed for this role")
        return user

    return dependency


def get_approved_issuer(
    user: User = Depends(require_role(UserRole.issuer)),
    db: Session = Depends(get_db),
) -> Issuer:
    """Gate for template, issuance and revocation routes."""
    issuer = db.scalar(select(Issuer).where(Issuer.owner_user_id == user.id))
    if issuer is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No issuer profile. Apply first.")
    if issuer.status != IssuerStatus.approved.value:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Issuer is {issuer.status}")
    return issuer
