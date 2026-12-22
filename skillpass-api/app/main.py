from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.public import router as public_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.ratelimit import limiter

settings = get_settings()

app = FastAPI(title=settings.app_name, docs_url=None if settings.is_production else "/docs")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)

# Paths whose URLs contain a bearer token must never be cached or leaked via Referer.
_NO_STORE_PREFIXES = ("/v/", "/claim", "/api/v1/verify/")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith(_NO_STORE_PREFIXES) or request.url.path.startswith("/api/v1/auth"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")
app.include_router(public_router)
