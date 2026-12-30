"""Settings, read from environment variables (prefix MSP_) or backend/.env."""
from __future__ import annotations

import hashlib
import os
from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-secret-change-me-dev-only-secret-change-me"
LOCAL_DB = "postgresql+psycopg://msp:msp@localhost:5432/msp"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MSP_", env_file=".env", extra="ignore", populate_by_name=True)

    # development | test | public-demo (hosted, synthetic data only) | production
    environment: str = "development"
    # MSP_DATABASE_URL, or DATABASE_URL as set by Vercel's Neon integration.
    database_url: str = Field(default=LOCAL_DB, validation_alias=AliasChoices("MSP_DATABASE_URL", "DATABASE_URL"))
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

    # Evidence for clinicians: FDA labels from openFDA (public domain, free, no key needed).
    openfda_enabled: bool = True
    openfda_base_url: str = "https://api.fda.gov"
    # RAG summary of that evidence. Off unless an OpenAI key is set (MSP_OPENAI_API_KEY or
    # OPENAI_API_KEY). Only symptoms, medicine names, age, sex and conditions are sent: never
    # the patient's name, record number or phone.
    openai_api_key: str = Field(default="", validation_alias=AliasChoices("MSP_OPENAI_API_KEY", "OPENAI_API_KEY"))
    openai_chat_model: str = "gpt-4o-mini"
    openai_embed_model: str = "text-embedding-3-small"
    openai_base_url: str = "https://api.openai.com/v1"

    # Anyone may open the clinical portal without signing in, as a shared "Guest clinician"
    # who sees every patient. Only for synthetic data: refused in production.
    clinical_open_access: bool = True

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        # Hosted Postgres gives postgres:// or postgresql:// URLs; use the psycopg 3 driver.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @model_validator(mode="after")
    def _hosted(self) -> "Settings":
        if os.environ.get("VERCEL") and self.environment == "development":
            self.environment = "public-demo"
        if self.environment == "public-demo" and self.jwt_secret == DEV_SECRET and self.database_url != LOCAL_DB:
            # No secret configured: derive one from the database URL, which holds the database
            # password and is never public. Anyone with that URL already has all the data.
            self.jwt_secret = hashlib.sha256(f"msp-jwt|{self.database_url}".encode()).hexdigest()
        return self

    @property
    def is_hosted(self) -> bool:
        return self.environment in ("public-demo", "production")

    def check(self) -> None:
        if self.is_hosted and (self.jwt_secret == DEV_SECRET or len(self.jwt_secret) < 32):
            raise RuntimeError("Set MSP_JWT_SECRET to a random value of at least 32 characters.")
        if self.environment == "production" and self.clinical_open_access:
            raise RuntimeError("MSP_CLINICAL_OPEN_ACCESS must be false in production (it exposes every patient).")


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.check()
    return s
