"""Load demo data: the 20 synthetic type 2 diabetes patients from the T2DM project,
plus one pharmacist and one physician on their care team.

Synthetic data only. Never point this at a database with real patients.

    python -m app.seed            # applies migrations, then adds demo data if not there yet
    python -m app.seed --reset    # drops all tables first (development only)

Demo sign-ins (printed at the end):
    patients   phone 555-010-0001 ... 555-010-0020, PIN 2580
    pharmacist pharmacist@demo.test / the MSP_DEMO_STAFF_PASSWORD value (default "demo-staff-2026")
    physician  physician@demo.test  / same password
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook
from sqlalchemy import select

from .core.config import get_settings
from .core.db import Base, SessionLocal, engine
from .core.security import hash_secret
from .intelligence.interactions import conditions_from_text
from .intelligence.side_effect_rules import ADVERSE_EFFECT_RULES
from .models import CareTeam, Clinician, Consent, Medication, MedicationChange, Patient, PatientMedication, User

WORKBOOK = Path(__file__).resolve().parents[1] / "seed_data" / "synthetic_t2dm_patients.xlsx"
DEMO_PIN = "2580"


def _rows() -> list[dict]:
    ws = load_workbook(WORKBOOK, read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h) for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:] if r and r[0]]


def _meds(raw) -> list[tuple[str, str]]:
    out = []
    for line in str(raw or "").splitlines():
        line = line.strip()
        if line:
            name, _, dose = line.partition(":")
            out.append((name.strip(), dose.strip()))
    return out


def _dob(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _dob_for_age(raw_dob, age) -> date | None:
    """The workbook's birth dates don't agree with its Age column (P010 is a 12-year-old
    with a 1998 birth date). Age matches the clinical notes and the T2DM evaluation, so
    keep the birthday and move the year so today's age equals the Age column."""
    d = _dob(raw_dob)
    try:
        age = int(age)
    except (TypeError, ValueError):
        return d
    today = date.today()
    month, day = (d.month, d.day) if d else (today.month, today.day)
    if (month, day) == (2, 29):
        day = 28
    year = today.year - age - (1 if (month, day) > (today.month, today.day) else 0)
    return date(year, month, day)


def _head_revision() -> str | None:
    """Latest migration id, read straight from the files (cheaper than loading Alembic)."""
    import re
    revs, downs = set(), set()
    for f in (Path(__file__).resolve().parents[1] / "migrations" / "versions").glob("*.py"):
        text = f.read_text(encoding="utf-8")
        if m := re.search(r"^revision(?::\s*str)?\s*=\s*['\"]([^'\"]+)['\"]", text, re.M):
            revs.add(m.group(1))
        downs.update(re.findall(r"^down_revision[^=]*=\s*['\"]([^'\"]+)['\"]", text, re.M))
    heads = revs - downs
    return heads.pop() if len(heads) == 1 else None


def _schema_is_current() -> bool:
    from sqlalchemy import inspect, text
    if not inspect(engine).has_table("alembic_version"):
        return False
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == _head_revision()


def _migrate() -> None:
    """Bring the schema up to date with Alembic (the only thing that creates tables)."""
    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    command.upgrade(cfg, "head")


def seed(reset: bool = False) -> None:
    s = get_settings()
    if reset:
        if s.is_hosted:
            sys.exit("Refusing to reset a hosted database.")
        Base.metadata.drop_all(engine)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    if not _schema_is_current():
        _migrate()
    password = os.getenv("MSP_DEMO_STAFF_PASSWORD", "demo-staff-2026")

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == "pharmacist@demo.test")):
            print("Demo data already present.")
            return
        clinicians = []
        for role, email, name in (("pharmacist", "pharmacist@demo.test", "Dana Lee, PharmD"),
                                  ("physician", "physician@demo.test", "Dr. Omar Haddad")):
            u = User(role=role, email=email, display_name=name, secret_hash=hash_secret(password))
            db.add(u)
            db.flush()
            c = Clinician(user_id=u.id, professional_type=role, organization="Demo Diabetes Clinic")
            db.add(c)
            clinicians.append(c)

        for rule in ADVERSE_EFFECT_RULES:  # medicine reference list for search
            for term in rule["match"]:
                if len(term) > 3 and not db.scalar(select(Medication.id).where(Medication.name == term.title())):
                    db.add(Medication(name=term.title(), drug_class=rule.get("label", "")))
        db.flush()

        pin_hash = hash_secret(DEMO_PIN)
        for i, row in enumerate(_rows(), start=1):
            notes = str(row.get("Clinical_Notes") or "")
            dtype = str(row.get("Diabetes_Type") or "").strip()
            u = User(role="patient", display_name=str(row["Full Name"]).strip(), phone=f"555010{i:04d}",
                     secret_hash=pin_hash)
            db.add(u)
            db.flush()
            p = Patient(user_id=u.id, record_number=str(row["Patient_ID"]).strip(), date_of_birth=_dob_for_age(row.get("Date of Birth"), row.get("Age")),
                        sex=str(row.get("Gender") or "").strip() or None, clinical_notes=notes,
                        conditions=([f"Diabetes ({dtype})"] if dtype else []) + conditions_from_text(notes))
            db.add(p)
            db.flush()
            db.add(Consent(patient_id=p.id, consent_type="symptom_reporting", version="2026-12"))
            for c in clinicians:
                db.add(CareTeam(patient_id=p.id, clinician_id=c.id))
            for name, dose in _meds(row.get("Medications_and_Dosages")):
                ref = db.scalar(select(Medication).where(Medication.name == name))
                if not ref:
                    ref = Medication(name=name)
                    db.add(ref)
                    db.flush()
                pm = PatientMedication(patient_id=p.id, medication_id=ref.id, name=name, dose=dose,
                                       source="import", verified=True)
                db.add(pm)
                db.flush()
                db.add(MedicationChange(patient_medication_id=pm.id, change="added",
                                        details={"source": "synthetic EHR import", "dose": dose}))
        db.commit()
    print("Demo data loaded (synthetic patients only).")
    print(f"  Patients:   phone 555-010-0001 to 555-010-0020, PIN {DEMO_PIN}")
    print("  Pharmacist: pharmacist@demo.test")
    print("  Physician:  physician@demo.test")
    print("  Staff password: the MSP_DEMO_STAFF_PASSWORD value, or demo-staff-2026 if not set")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    seed(ap.parse_args().reset)
