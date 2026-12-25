"""Medication Safety Platform API."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import get_settings
from .modules import auth, checkins, clinical, medications

API = "/api/v1"


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Medication Safety Platform API", version="0.1.0",
                  description="Patient symptom reporting and clinical review of suspected medication side effects. "
                              "A screening and documentation aid for clinicians; it does not diagnose.")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"])
    for r in (auth.router, medications.router, checkins.router, clinical.router):
        app.include_router(r, prefix=API)

    @app.get(f"{API}/health")
    def health():
        return {"status": "ok"}

    @app.get(f"{API}/public/config")
    def public_config():
        return {"care_team_phone": s.care_team_phone, "emergency_number": s.emergency_number,
                "guest_patient": True, "clinical_open_access": s.clinical_open_access}

    return app


app = create_app()
