from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SkillPass"
    environment: str = "development"
    frontend_url: str = "http://localhost:5173"
    public_base_url: str = "http://localhost:8000"

    database_url: str
    jwt_secret: str
    key_encryption_secret: str
    hash_pepper: str

    access_token_expire_minutes: int = 30
    claim_link_expire_days: int = 14

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def host(self) -> str:
        """Host part of PUBLIC_BASE_URL, used inside did:web identifiers."""
        return self.public_base_url.split("://", 1)[-1].rstrip("/").replace(":", "%3A")

    @field_validator("jwt_secret", "key_encryption_secret", "hash_pepper")
    @classmethod
    def _not_placeholder(cls, v: str) -> str:
        if v == "CHANGE_ME" or len(v) < 32:
            raise ValueError("secret must be set and at least 32 characters")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
