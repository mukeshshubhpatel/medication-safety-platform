"""Vercel entry point: the FastAPI app as one serverless function.

On a cold start it brings the database schema up to date and loads the synthetic demo
patients if they are not there yet, so a fresh Neon database needs no manual setup.
"""
from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi import FastAPI  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

try:
    if not (os.environ.get("MSP_DATABASE_URL") or os.environ.get("DATABASE_URL")):
        raise RuntimeError("No database connected yet. In Vercel, open Storage, add a Neon database "
                           "and connect it to this project, then redeploy.")
    from app.seed import seed

    seed()  # migrations + demo data; does nothing when both are already in place
    from app.main import app
except Exception as exc:  # serve a clear message instead of crashing every request
    traceback.print_exc()
    reason = str(exc)
    app = FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
    def not_ready(path: str):
        return JSONResponse({"status": "not_ready", "detail": reason}, status_code=503)
