"""Medicine search and the patient's own medicine list."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..core.permissions import DB, CurrentPatient, CurrentUser
from ..integrations import rxnorm
from ..models import Medication, MedicationChange, PatientMedication, audit
from ..models.medications import ACTIVE, STOPPED

router = APIRouter(tags=["medications"])


class MedicationIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    dose: str = Field(default="", max_length=120)
    rxcui: str | None = Field(default=None, max_length=20)
    start_date: date | None = None


class MedicationUpdate(BaseModel):
    dose: str | None = Field(default=None, max_length=120)
    start_date: date | None = None


def med_out(pm: PatientMedication) -> dict:
    return {"id": pm.id, "name": pm.name, "dose": pm.dose, "status": pm.status, "source": pm.source,
            "verified": pm.verified, "start_date": pm.start_date, "end_date": pm.end_date,
            "created_at": pm.created_at}


def add_medication(db, patient_id: str, body: MedicationIn, actor_id: str, source: str) -> PatientMedication:
    name = " ".join(body.name.split())
    ref = db.scalar(select(Medication).where(func.lower(Medication.name) == name.lower()))
    if not ref:
        ref = Medication(name=name, rxcui=body.rxcui, source="rxnorm" if body.rxcui else "typed")
        db.add(ref)
        db.flush()
    pm = PatientMedication(patient_id=patient_id, medication_id=ref.id, name=ref.name, dose=body.dose.strip(),
                           start_date=body.start_date, source=source, verified=(source == "clinician"))
    db.add(pm)
    db.flush()
    db.add(MedicationChange(patient_medication_id=pm.id, change="added", changed_by_id=actor_id,
                            details={"dose": pm.dose, "source": source}))
    audit.record(db, actor_id, "medication.add", "patient_medication", pm.id)
    return pm


@router.get("/medications/search")
def search(q: str, db: DB, _: CurrentUser):
    term = " ".join(q.split())
    if len(term) < 2:
        return {"results": []}
    # Names someone typed by hand are kept out of search, so one person's free text
    # is never shown to another.
    local = db.scalars(select(Medication).where(Medication.name.ilike(f"%{term}%"), Medication.source != "typed")
                       .order_by(Medication.name)
                       .limit(10)).all()
    results = [{"name": m.name, "rxcui": m.rxcui, "source": "local"} for m in local]
    if len(results) < 5:
        seen = {r["name"].lower() for r in results}
        for r in rxnorm.approximate_search(term):
            if r["name"].lower() not in seen:
                results.append({**r, "source": "rxnorm"})
    return {"results": results[:12]}


@router.get("/patients/me/medications")
def my_medications(db: DB, patient: CurrentPatient):
    rows = db.scalars(select(PatientMedication).where(PatientMedication.patient_id == patient.id)
                      .order_by(PatientMedication.status, PatientMedication.name)).all()
    return {"medications": [med_out(m) for m in rows]}


@router.post("/patients/me/medications", status_code=201)
def add_my_medication(body: MedicationIn, db: DB, patient: CurrentPatient):
    existing = db.scalar(select(PatientMedication).where(
        PatientMedication.patient_id == patient.id, PatientMedication.status == ACTIVE,
        func.lower(PatientMedication.name) == " ".join(body.name.split()).lower()))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "This medicine is already on your list")
    pm = add_medication(db, patient.id, body, patient.user_id, source="patient")
    db.commit()
    return med_out(pm)


def _own(db, patient, pm_id: str) -> PatientMedication:
    pm = db.get(PatientMedication, pm_id)
    if not pm or pm.patient_id != patient.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    return pm


@router.patch("/patients/me/medications/{pm_id}")
def update_my_medication(pm_id: str, body: MedicationUpdate, db: DB, patient: CurrentPatient):
    pm = _own(db, patient, pm_id)
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(pm, k, v.strip() if isinstance(v, str) else v)
    db.add(MedicationChange(patient_medication_id=pm.id, change="updated", changed_by_id=patient.user_id,
                            details={k: str(v) for k, v in changes.items()}))
    audit.record(db, patient.user_id, "medication.update", "patient_medication", pm.id)
    db.commit()
    return med_out(pm)


@router.post("/patients/me/medications/{pm_id}/stop")
def stop_my_medication(pm_id: str, db: DB, patient: CurrentPatient):
    pm = _own(db, patient, pm_id)
    if pm.status != STOPPED:
        pm.status, pm.end_date = STOPPED, date.today()
        db.add(MedicationChange(patient_medication_id=pm.id, change="stopped", changed_by_id=patient.user_id))
        audit.record(db, patient.user_id, "medication.stop", "patient_medication", pm.id)
        db.commit()
    return med_out(pm)
