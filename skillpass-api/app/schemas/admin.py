from pydantic import BaseModel


class MetricsOut(BaseModel):
    issuers_approved: int
    issuers_pending: int
    credentials_issued: int
    credentials_accepted_last_30_days: int
    verifications_last_30_days: int
    credentials_revoked: int
