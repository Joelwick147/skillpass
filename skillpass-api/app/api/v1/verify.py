from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import client_ip
from app.core.ratelimit import limiter
from app.db.session import get_db
from app.schemas.verification import VerificationResponse
from app.services.verify import verify_token

router = APIRouter(prefix="/verify", tags=["verify"])


@router.get("/{token}", response_model=VerificationResponse)
@limiter.limit("60/minute")
def verify(request: Request, token: str, db: Session = Depends(get_db)):
    """Public JSON twin of the /v/{token} page. No login required."""
    result = verify_token(
        db, token, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This link is not valid")
    return result
