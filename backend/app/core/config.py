"""Settings, read from environment variables (prefix MSP_) or backend/.env."""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MSP_", env_file=".env", extra="ignore")

    environment: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://msp:msp@localhost:5432/msp"
    jwt_secret: str = DEV_SECRET
    access_token_minutes: int = 12 * 60
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:5174"]

    # Patient PIN login: lock the account for a while after repeated wrong PINs.
    max_failed_logins: int = 5
    lockout_minutes: int = 15

    # Shown to patients on "Contact my care team".
    care_team_phone: str = "+1-555-0100"
    emergency_number: str = "911"

    # Medication search falls back to RxNav (NLM) when the local list has no match.
    rxnav_enabled: bool = True
    rxnav_base_url: str = "https://rxnav.nlm.nih.gov/REST"

    # Anyone may open the clinical portal without signing in, as a shared "Guest clinician"
    # who sees every patient. Only for synthetic data: refused in production.
    clinical_open_access: bool = True

    def check(self) -> None:
        if self.environment == "production" and self.clinical_open_access:
            raise RuntimeError("MSP_CLINICAL_OPEN_ACCESS must be false in production (it exposes every patient).")
        if self.environment == "production" and (self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32):
            raise RuntimeError("Set MSP_JWT_SECRET to a random value of at least 32 characters in production.")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.check()
    return s
