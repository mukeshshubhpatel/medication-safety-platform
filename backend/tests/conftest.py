"""Test setup: a throwaway SQLite database built by the real migrations and seed.

Settings are read at import time, so the environment is set before any app import.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="msp-tests-"))
os.environ["MSP_DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["MSP_ENVIRONMENT"] = "test"
os.environ["MSP_RXNAV_ENABLED"] = "false"
os.environ["MSP_OPENFDA_ENABLED"] = "false"
os.environ["MSP_OPENAI_API_KEY"] = ""  # tests never call OpenAI; they patch the client
os.environ["MSP_JWT_SECRET"] = "test-secret-" + "x" * 40
os.environ["MSP_DEMO_STAFF_PASSWORD"] = "demo-staff-2026"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402
from app.seed import seed  # noqa: E402

STAFF_PASSWORD = "demo-staff-2026"
DEMO_PIN = "2580"


@pytest.fixture(scope="session")
def client() -> TestClient:
    seed()
    return TestClient(create_app())


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def pharmacist(client) -> dict:
    r = client.post("/api/v1/auth/staff/login", json={"email": "pharmacist@demo.test", "password": STAFF_PASSWORD})
    assert r.status_code == 200, r.text
    return _bearer(r.json()["token"])


@pytest.fixture(scope="session")
def physician(client) -> dict:
    r = client.post("/api/v1/auth/staff/login", json={"email": "physician@demo.test", "password": STAFF_PASSWORD})
    assert r.status_code == 200, r.text
    return _bearer(r.json()["token"])


def patient_login(client, n: int) -> dict:
    r = client.post("/api/v1/auth/patient/login", json={"phone": f"555-010-{n:04d}", "pin": DEMO_PIN})
    assert r.status_code == 200, r.text
    return _bearer(r.json()["token"])


@pytest.fixture()
def db():
    from app.core.db import SessionLocal
    with SessionLocal() as s:
        yield s
