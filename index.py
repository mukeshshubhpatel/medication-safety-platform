"""Vercel entry point (FastAPI preset): defines the top-level `app` Vercel looks for.

On a cold start it brings the database schema up to date and loads the synthetic demo
patients if they are not there yet, so a fresh Neon database needs no manual setup.
The two portals are prebuilt into web/ (patient portal at /, clinical portal at
/clinical/) and committed; the mount below serves them, so deploys need no Node build.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

PUBLIC = ROOT / "web"


def _build() -> FastAPI:
    try:
        if not (os.environ.get("MSP_DATABASE_URL") or os.environ.get("DATABASE_URL")):
            raise RuntimeError("No database connected yet. In Vercel, open Storage, add a Neon database "
                               "and connect it to this project, then redeploy.")
        from app.seed import seed

        seed()  # migrations + demo data; does nothing when both are already in place
        from app.main import app as api
    except Exception as exc:  # serve a clear message instead of crashing every request
        traceback.print_exc()
        reason = str(exc)
        api = FastAPI()

        @api.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
        def not_ready(path: str):
            return JSONResponse({"status": "not_ready", "detail": reason}, status_code=503)

    if PUBLIC.is_dir():
        api.mount("/", StaticFiles(directory=PUBLIC, html=True), name="portals")
    return api


app = _build()
