from fastapi import APIRouter

from app.api.v1 import admin, auth, credentials, issuers, shares, templates, verify, wallet

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(issuers.router)
api_router.include_router(templates.router)
api_router.include_router(credentials.router)
api_router.include_router(credentials.claims_router)
api_router.include_router(wallet.router)
api_router.include_router(shares.router)
api_router.include_router(verify.router)
api_router.include_router(admin.router)
