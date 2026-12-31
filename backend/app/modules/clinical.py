"""Clinical portal API for pharmacists and physicians.

Every read of a patient or case and every change is written to the audit log.
Clinicians only see patients on their care team.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import case as sql_case
from sqlalchemy import func, select

from ..core.db import utcnow
from ..core.permissions import DB, CurrentClinician, care_team_patient_ids, require_patient_access
from ..intelligence import causality, emergency, evidence, interactions, triage
from ..intelligence.drug_info import drug_info
from ..intelligence.symptom_pictures import SYMPTOM_PICTURES, symptoms_in_text
from ..models import (AdverseEventCase, CaseEvent, CaseEvidence, CausalityAssessment, Checkin, Clinician, Medication,
                      MedicationChange, Patient, PatientMedication, User, audit)
from ..models.medications import ACTIVE
from ..models.reports import ASSESSMENTS, OPEN_STATUSES, STATUSES, UNDER_REVIEW
from .medications import MedicationIn, add_medication, med_out

router = APIRouter(prefix="/clinical", tags=["clinical"])

PRIORITY_SORT = sql_case({"urgent": 0, "review": 1, "routine": 2}, value=AdverseEventCase.priority, else_=3)
SIGN_TEXT = {s["key"]: s["text"] for s in emergency.EMERGENCY_SIGNS}
PICTURE_TEXT = {p["key"]: p["label"] for p in SYMPTOM_PICTURES}


class StatusIn(BaseModel):
    status: Literal[STATUSES]  # type: ignore[valid-type]


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    to_patient: bool = False


class AssessmentIn(BaseModel):
    assessment: Literal[ASSESSMENTS]  # type: ignore[valid-type]


class EvidenceIn(BaseModel):
    use_ai: bool = True


class CausalityIn(BaseModel):
    medication_name: str = Field(min_length=1, max_length=200)
    answers: list[Literal["yes", "no", "unknown"]]


def _patient_summary(p: Patient) -> dict:
    return {"id": p.id, "name": p.user.display_name, "record_number": p.record_number, "age": p.age(),
            "sex": p.sex, "date_of_birth": p.date_of_birth, "conditions": p.conditions, "allergies": p.allergies,
            "preferred_language": p.preferred_language}


def _case_row(c: AdverseEventCase, p: Patient, ch: Checkin) -> dict:
    return {"id": c.id, "status": c.status, "priority": c.priority, "assessment": c.assessment,
            "reasons": c.triage_reasons[:4], "created_at": c.created_at, "updated_at": c.updated_at,
            "assigned_to_id": c.assigned_to_id, "patient": {"id": p.id, "name": p.user.display_name,
                                                             "record_number": p.record_number, "age": p.age()},
            "emergency": bool(ch.emergency_signs)}


def _get_case(db, clinician: Clinician, case_id: str) -> AdverseEventCase:
    c = db.get(AdverseEventCase, case_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    require_patient_access(db, clinician, c.patient_id)
    return c


def _event(db, c: AdverseEventCase, clinician: Clinician, kind: str, text: str = "",
           details: dict | None = None) -> None:
    db.add(CaseEvent(case_id=c.id, actor_id=clinician.user_id, kind=kind, text=text, details=details or {}))
    c.updated_at = utcnow()


def _medication_view(db, pm: PatientMedication) -> dict:
    ref = db.get(Medication, pm.medication_id) if pm.medication_id else None
    history = db.scalars(select(MedicationChange).where(MedicationChange.patient_medication_id == pm.id)
                         .order_by(MedicationChange.changed_at)).all()
    return {**med_out(pm), "info": drug_info(pm.name, ref.rxcui if ref else None),
            "history": [{"change": h.change, "details": h.details, "at": h.changed_at} for h in history]}


def _safety(names: list[str], patient: Patient) -> dict:
    return {
        "interactions": interactions.find_interactions(names),
        "hypoglycemia_risk": interactions.hypoglycemia_risk(names, age=patient.age(), conditions=patient.conditions),
        "anticholinergic_burden": interactions.anticholinergic_burden(names),
        "sedative_load": interactions.sedative_load(names),
        "prescribing_cascades": interactions.possible_cascades(names),
        "source": "Rule tables from the T2DM medication-safety screening project (clinical_logic.py); "
                  "a screening aid for clinician review, not a complete interaction database.",
    }


@router.get("/dashboard")
def dashboard(db: DB, clinician: CurrentClinician):
    mine = care_team_patient_ids(db, clinician)
    open_cases = select(AdverseEventCase).where(AdverseEventCase.patient_id.in_(mine),
                                                AdverseEventCase.status.in_(OPEN_STATUSES))
    by_priority = dict(db.execute(select(AdverseEventCase.priority, func.count()).where(
        AdverseEventCase.patient_id.in_(mine), AdverseEventCase.status.in_(OPEN_STATUSES))
        .group_by(AdverseEventCase.priority)).all())
    by_status = dict(db.execute(select(AdverseEventCase.status, func.count()).where(
        AdverseEventCase.patient_id.in_(mine)).group_by(AdverseEventCase.status)).all())
    patients = db.scalar(select(func.count()).select_from(Patient).where(Patient.id.in_(mine)))
    assigned = db.scalar(select(func.count()).select_from(open_cases.where(
        AdverseEventCase.assigned_to_id == clinician.id).subquery()))
    return {"patients": patients, "open_by_priority": by_priority, "by_status": by_status,
            "assigned_to_me": assigned, "name": clinician.user.display_name,
            "professional_type": clinician.professional_type}


@router.get("/cases")
def list_cases(db: DB, clinician: CurrentClinician, state: str = Query("open"), priority: str | None = None,
               mine_only: bool = False, patient_id: str | None = None):
    q = (select(AdverseEventCase, Patient, Checkin).join(Patient, Patient.id == AdverseEventCase.patient_id)
         .join(Checkin, Checkin.id == AdverseEventCase.checkin_id)
         .where(AdverseEventCase.patient_id.in_(care_team_patient_ids(db, clinician))))
    if state == "open":
        q = q.where(AdverseEventCase.status.in_(OPEN_STATUSES))
    elif state in STATUSES:
        q = q.where(AdverseEventCase.status == state)
    if priority:
        q = q.where(AdverseEventCase.priority == priority)
    if mine_only:
        q = q.where(AdverseEventCase.assigned_to_id == clinician.id)
    if patient_id:
        q = q.where(AdverseEventCase.patient_id == patient_id)
    rows = db.execute(q.order_by(PRIORITY_SORT, AdverseEventCase.created_at.desc()).limit(200)).all()
    return {"cases": [_case_row(c, p, ch) for c, p, ch in rows]}


@router.get("/cases/{case_id}")
def case_detail(case_id: str, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    patient = db.get(Patient, c.patient_id)
    ch = db.get(Checkin, c.checkin_id)
    meds = db.scalars(select(PatientMedication).where(PatientMedication.patient_id == patient.id)
                      .order_by(PatientMedication.status, PatientMedication.name)).all()
    active_names = [m.name for m in meds if m.status == ACTIVE]
    rank = {"yes": 0, "not_sure": 1, "no": 2}
    answers = sorted(ch.answers, key=lambda a: (rank.get(a["answer"], 3), a["tier"] != "serious"))
    events = db.execute(select(CaseEvent, User).join(User, User.id == CaseEvent.actor_id)
                        .where(CaseEvent.case_id == c.id).order_by(CaseEvent.created_at)).all()
    assessments = db.scalars(select(CausalityAssessment).where(CausalityAssessment.case_id == c.id)
                             .order_by(CausalityAssessment.created_at)).all()
    assignee = db.get(Clinician, c.assigned_to_id) if c.assigned_to_id else None
    audit.record(db, clinician.user_id, "case.view", "adverse_event_case", c.id, patient_id=patient.id)
    db.commit()
    return {
        "case": {"id": c.id, "status": c.status, "priority": c.priority, "assessment": c.assessment,
                 "reasons": c.triage_reasons, "created_at": c.created_at, "updated_at": c.updated_at,
                 "assigned_to": ({"id": assignee.id, "name": assignee.user.display_name} if assignee else None)},
        "patient": _patient_summary(patient),
        "checkin": {"id": ch.id, "submitted_at": ch.submitted_at, "helper_name": ch.helper_name,
                    "concern": ch.concern, "emergency_signs": [SIGN_TEXT.get(k, k) for k in ch.emergency_signs],
                    "pictures": [PICTURE_TEXT.get(k, k) for k in ch.picture_keys],
                    "words_symptoms": [t["label"] for t in symptoms_in_text(ch.concern or "")],
                    "medications_at_checkin": ch.medications, "answers": answers},
        "linked_medications": triage.possible_culprits(ch.answers),
        "medications": [_medication_view(db, m) for m in meds],
        "safety": _safety(active_names, patient),
        "timeline": [{"kind": e.kind, "text": e.text, "details": e.details, "at": e.created_at,
                      "by": u.display_name} for e, u in events],
        "causality": [{"id": a.id, "medication_name": a.medication_name, "method": a.method, "score": a.score,
                       "category": a.category, "answers": a.answers, "at": a.created_at} for a in assessments],
        "evidence": _latest_evidence(db, c.id),
        "assessment_options": list(ASSESSMENTS),
        "status_options": list(STATUSES),
    }


def _latest_evidence(db, case_id: str) -> dict | None:
    row = db.scalars(select(CaseEvidence).where(CaseEvidence.case_id == case_id)
                     .order_by(CaseEvidence.created_at.desc()).limit(1)).first()
    if not row:
        return None
    by = db.get(User, row.created_by_id)
    return {**row.result, "id": row.id, "created_at": row.created_at, "by": by.display_name if by else ""}


@router.post("/cases/{case_id}/evidence", status_code=201)
def build_evidence(case_id: str, body: EvidenceIn, db: DB, clinician: CurrentClinician):
    """Gather rule, SIDER and FDA-label evidence for each reported symptom, plus an AI summary
    when an OpenAI key is configured. Clinician-only; the patient never sees it."""
    c = _get_case(db, clinician, case_id)
    patient = db.get(Patient, c.patient_id)
    ch = db.get(Checkin, c.checkin_id)
    meds = db.scalars(select(PatientMedication).where(PatientMedication.patient_id == patient.id,
                                                      PatientMedication.status == ACTIVE)).all()
    names = list(dict.fromkeys(m.name for m in meds))
    symptoms = evidence.case_symptoms(ch.answers, ch.emergency_signs, ch.picture_keys, ch.concern or "")
    result = evidence.build(db, {"age": patient.age(), "sex": patient.sex, "conditions": patient.conditions},
                            symptoms, names, ch.concern or "", use_ai=body.use_ai)
    ai = result.get("ai") or {}
    db.add(CaseEvidence(case_id=c.id, created_by_id=clinician.user_id, model=ai.get("model", ""),
                        result=result))
    _event(db, c, clinician, "evidence",
           f"Evidence gathered{' with an AI summary (' + ai['model'] + ')' if ai.get('model') else ''}")
    audit.record(db, clinician.user_id, "case.evidence", "adverse_event_case", c.id, patient_id=patient.id,
                 ai_model=ai.get("model", ""), medicines=len(names), symptoms=len(symptoms))
    db.commit()
    return _latest_evidence(db, c.id)


@router.post("/cases/{case_id}/status")
def set_status(case_id: str, body: StatusIn, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    if body.status != c.status:
        _event(db, c, clinician, "status", details={"from": c.status, "to": body.status})
        audit.record(db, clinician.user_id, "case.status", "adverse_event_case", c.id, to=body.status)
        c.status = body.status
        db.commit()
    return {"status": c.status}


@router.post("/cases/{case_id}/assign")
def assign_to_me(case_id: str, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    c.assigned_to_id = clinician.id
    if c.status == "new":
        _event(db, c, clinician, "status", details={"from": c.status, "to": UNDER_REVIEW})
        c.status = UNDER_REVIEW
    _event(db, c, clinician, "assigned", details={"to": clinician.user.display_name})
    audit.record(db, clinician.user_id, "case.assign", "adverse_event_case", c.id)
    db.commit()
    return {"assigned_to": clinician.user.display_name, "status": c.status}


@router.post("/cases/{case_id}/notes", status_code=201)
def add_note(case_id: str, body: NoteIn, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    kind = "message" if body.to_patient else "note"
    _event(db, c, clinician, kind, body.text.strip())
    audit.record(db, clinician.user_id, f"case.{kind}", "adverse_event_case", c.id)
    db.commit()
    return {"kind": kind}


@router.post("/cases/{case_id}/assessment")
def set_assessment(case_id: str, body: AssessmentIn, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    if body.assessment != c.assessment:
        _event(db, c, clinician, "assessment", details={"from": c.assessment, "to": body.assessment})
        audit.record(db, clinician.user_id, "case.assessment", "adverse_event_case", c.id, to=body.assessment)
        c.assessment = body.assessment
        db.commit()
    return {"assessment": c.assessment}


@router.get("/naranjo")
def naranjo_questions(_: CurrentClinician):
    return {"questions": [q[0] for q in causality.NARANJO_QUESTIONS],
            "reference": "Naranjo CA et al. Clin Pharmacol Ther. 1981;30(2):239-245."}


@router.post("/cases/{case_id}/causality", status_code=201)
def add_causality(case_id: str, body: CausalityIn, db: DB, clinician: CurrentClinician):
    c = _get_case(db, clinician, case_id)
    try:
        score, category = causality.naranjo_score(list(body.answers))
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    a = CausalityAssessment(case_id=c.id, medication_name=body.medication_name.strip(), answers=list(body.answers),
                            score=score, category=category, assessor_id=clinician.user_id)
    db.add(a)
    _event(db, c, clinician, "causality", details={"medication": a.medication_name, "score": score,
                                                    "category": category})
    audit.record(db, clinician.user_id, "case.causality", "adverse_event_case", c.id, score=score)
    db.commit()
    return {"id": a.id, "score": score, "category": category}


@router.get("/patients")
def list_patients(db: DB, clinician: CurrentClinician, q: str = ""):
    stmt = (select(Patient).join(User, User.id == Patient.user_id)
            .where(Patient.id.in_(care_team_patient_ids(db, clinician))))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(User.display_name.ilike(like) | Patient.record_number.ilike(like))
    patients = db.scalars(stmt.order_by(User.display_name).limit(500)).all()
    open_counts = dict(db.execute(select(AdverseEventCase.patient_id, func.count()).where(
        AdverseEventCase.status.in_(OPEN_STATUSES)).group_by(AdverseEventCase.patient_id)).all())
    return {"patients": [{**_patient_summary(p), "open_cases": open_counts.get(p.id, 0)} for p in patients]}


@router.get("/patients/{patient_id}")
def patient_profile(patient_id: str, db: DB, clinician: CurrentClinician):
    p = require_patient_access(db, clinician, patient_id)
    meds = db.scalars(select(PatientMedication).where(PatientMedication.patient_id == p.id)
                      .order_by(PatientMedication.status, PatientMedication.name)).all()
    checkins = db.scalars(select(Checkin).where(Checkin.patient_id == p.id)
                          .order_by(Checkin.submitted_at.desc()).limit(50)).all()
    cases = {c.checkin_id: c for c in db.scalars(select(AdverseEventCase).where(AdverseEventCase.patient_id == p.id))}
    audit.record(db, clinician.user_id, "patient.view", "patient", p.id)
    db.commit()
    return {
        "patient": {**_patient_summary(p), "clinical_notes": p.clinical_notes},
        "medications": [_medication_view(db, m) for m in meds],
        "safety": _safety([m.name for m in meds if m.status == ACTIVE], p),
        "checkins": [{"id": ch.id, "submitted_at": ch.submitted_at,
                      "reported": [a["key"] for a in ch.answers if a["answer"] == "yes"],
                      "case_id": cases[ch.id].id if ch.id in cases else None,
                      "priority": cases[ch.id].priority if ch.id in cases else "routine",
                      "status": cases[ch.id].status if ch.id in cases else None} for ch in checkins],
    }


@router.post("/patients/{patient_id}/medications", status_code=201)
def clinician_add_medication(patient_id: str, body: MedicationIn, db: DB, clinician: CurrentClinician):
    p = require_patient_access(db, clinician, patient_id)
    pm = add_medication(db, p.id, body, clinician.user_id, source="clinician")
    db.commit()
    return med_out(pm)


@router.post("/patients/{patient_id}/medications/{pm_id}/verify")
def verify_medication(patient_id: str, pm_id: str, db: DB, clinician: CurrentClinician):
    p = require_patient_access(db, clinician, patient_id)
    pm = db.get(PatientMedication, pm_id)
    if not pm or pm.patient_id != p.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    if not pm.verified:
        pm.verified = True
        db.add(MedicationChange(patient_medication_id=pm.id, change="verified", changed_by_id=clinician.user_id))
        audit.record(db, clinician.user_id, "medication.verify", "patient_medication", pm.id)
        db.commit()
    return med_out(pm)
