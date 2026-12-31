"""Patient symptom check-in: emergency screen, picture cards, personalised
questions, submission, and the patient's own report history."""
from __future__ import annotations

from datetime import timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..core.config import get_settings
from ..core.db import utcnow
from ..core.permissions import DB, CurrentPatient
from ..intelligence import emergency, questions, triage
from ..intelligence.symptom_pictures import PICTURE_KEYS, SYMPTOM_PICTURES, complaint_from_pictures, symptoms_in_text
from ..models import AdverseEventCase, CaseEvent, Checkin, PatientMedication, audit
from ..models.medications import ACTIVE
from ..models.reports import CLOSED, NEW, RESOLVED

router = APIRouter(tags=["checkins"])
SURVEY_LENGTH = 6  # K in Algorithm 1

PATIENT_STATUS = {  # what the patient sees, in plain words
    NEW: "Sent. Your care team will look at it.",
    "under_review": "Your care team is looking at it.",
    "needs_attention": "Your care team is looking at it.",
    RESOLVED: "Your care team has reviewed it.",
    CLOSED: "Your care team has reviewed it.",
}


class QuestionRequest(BaseModel):
    picture_keys: list[str] = Field(default_factory=list, max_length=20)
    concern: str = Field(default="", max_length=2000)


class Answer(BaseModel):
    key: str
    answer: Literal["yes", "no", "not_sure"]
    followups: dict[str, str] = Field(default_factory=dict)


class CheckinSubmit(BaseModel):
    emergency_signs: list[str] = Field(default_factory=list)
    picture_keys: list[str] = Field(default_factory=list, max_length=20)
    concern: str = Field(default="", max_length=2000)
    answers: list[Answer] = Field(default_factory=list, max_length=40)
    helper_name: str | None = Field(default=None, max_length=120)
    # After an emergency-only report, the rest of the check-in is added to that same report.
    add_to: str | None = Field(default=None, max_length=64)


def _active_meds(db, patient) -> list[PatientMedication]:
    return list(db.scalars(select(PatientMedication).where(PatientMedication.patient_id == patient.id,
                                                           PatientMedication.status == ACTIVE)))


def _modules(meds: list[PatientMedication]) -> list[dict]:
    return questions.generate_survey_modules([{"name": m.name, "dose": m.dose} for m in meds])


# Every symptom gets "how bad" and "did you need care", so a very bad or care-needing
# common symptom is triaged urgent too (the T2DM survey asked these for serious items only).
EVERY_SYMPTOM_FOLLOWUPS = [f for f in questions.GENERIC_SERIOUS_FOLLOWUPS if f["id"] in ("severity", "care_sought")]
# When it started helps the clinician line the symptom up with a medicine start or dose change.
STARTED_FOLLOWUP = {"id": "started", "text": "When did it start?", "type": "choice",
                    "options": ["Today", "A few days ago", "A week or more ago"]}


def _followups(m: dict) -> list[dict]:
    generic = questions.GENERIC_SERIOUS_FOLLOWUPS if m["tier"] == "serious" else EVERY_SYMPTOM_FOLLOWUPS
    return generic[:1] + [STARTED_FOLLOWUP] + generic[1:] + m.get("extra_followups", [])


def _complaint(picture_keys: list[str], concern: str) -> str:
    return (complaint_from_pictures(picture_keys) + " " + concern).strip()


@router.get("/checkins/start")
def start(db: DB, patient: CurrentPatient):
    """Step 1 and 2: emergency signs, then the picture cards."""
    s = get_settings()
    return {"emergency_signs": emergency.EMERGENCY_SIGNS, "emergency_message": emergency.EMERGENCY_MESSAGE,
            "emergency_number": s.emergency_number, "care_team_phone": s.care_team_phone,
            "pictures": SYMPTOM_PICTURES, "has_medications": bool(_active_meds(db, patient))}


@router.post("/checkins/questions")
def build_questions(body: QuestionRequest, db: DB, patient: CurrentPatient):
    """Step 3: the patient's personalised questions, one per screen. Questions never
    name a medicine and never ask the patient to judge the cause."""
    modules = _modules(_active_meds(db, patient))
    top = questions.select_survey(modules, complaint=_complaint(body.picture_keys, body.concern),
                                  conditions=patient.conditions, age=patient.age(), k=SURVEY_LENGTH)
    return {"questions": [{"key": m["key"], "tier": m["tier"], "text": m["question"], "followups": _followups(m)}
                          for m in top],
            "understood": symptoms_in_text(body.concern)}


@router.post("/checkins", status_code=201)
def submit(body: CheckinSubmit, db: DB, patient: CurrentPatient):
    meds = _active_meds(db, patient)
    by_key = {m["key"]: m for m in _modules(meds)}
    unknown = [a.key for a in body.answers if a.key not in by_key]
    if unknown:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown question: {unknown[0]}")
    signs = emergency.valid_signs(body.emergency_signs)
    pictures = [k for k in body.picture_keys if k in PICTURE_KEYS]

    answers = []
    for a in body.answers:
        m = by_key[a.key]  # tier and linked medicines come from the server, not the client
        allowed = {f["id"] for f in _followups(m)}
        answers.append({"key": a.key, "tier": m["tier"], "question": m["question"], "answer": a.answer,
                        "followups": {k: v[:200] for k, v in a.followups.items() if k in allowed and v},
                        "triggering_medications": m["triggering_medications"]})
    asked = [{"key": a["key"], "text": a["question"]} for a in answers]

    concern = body.concern.strip()
    priority, reasons = triage.triage(answers, concern=concern, emergency_signs=signs)
    for k in pictures:
        if not any(a["key"] == k and a["answer"] in ("yes", "not_sure") for a in answers):
            reasons.append(f"Tapped picture: {triage.label(k)}")
            if priority == "routine":
                priority = "review"
    reasons = [r for r in reasons if r != "No symptoms reported"] or reasons

    earlier = _emergency_report(db, patient, body.add_to)
    if earlier:
        return _add_details(db, patient, earlier, body, meds, asked, answers, pictures, concern, signs)

    checkin = Checkin(patient_id=patient.id, submitted_by_id=patient.user_id, helper_name=body.helper_name,
                      medications=[{"name": m.name, "dose": m.dose} for m in meds], questions=asked,
                      answers=answers, emergency_signs=signs, picture_keys=pictures, concern=concern)
    db.add(checkin)
    db.flush()

    case = None
    if priority != "routine":  # nothing reported: the check-in is kept, no case is opened
        case = AdverseEventCase(patient_id=patient.id, checkin_id=checkin.id, priority=priority,
                                triage_reasons=reasons)
        db.add(case)
        db.flush()
        db.add(CaseEvent(case_id=case.id, actor_id=patient.user_id, kind="status", text="Report received",
                         details={"to": NEW}))
    audit.record(db, patient.user_id, "checkin.submit", "checkin", checkin.id, priority=priority,
                 emergency=bool(signs), helper=bool(body.helper_name))
    db.commit()
    return {"checkin_id": checkin.id, "case_id": case.id if case else None, "priority": priority,
            "emergency": bool(signs),
            "message": emergency.EMERGENCY_MESSAGE if signs else
            ("Thank you. Your care team will look at this." if case else
             "Thank you. You told us you are feeling fine.")}


ADD_DETAILS_WINDOW = timedelta(hours=2)


def _emergency_report(db, patient, checkin_id: str | None) -> Checkin | None:
    """The patient's own emergency-only report from the last two hours, if that is what add_to names."""
    if not checkin_id:
        return None
    ch = db.get(Checkin, checkin_id)
    if (not ch or ch.patient_id != patient.id or not ch.emergency_signs
            or ch.answers or ch.picture_keys or (ch.concern or "").strip()):  # details already added
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That report cannot be added to.")
    submitted = ch.submitted_at if ch.submitted_at.tzinfo else ch.submitted_at.replace(tzinfo=timezone.utc)
    if utcnow() - submitted > ADD_DETAILS_WINDOW:
        return None  # too old: the details become a new report
    return ch


def _add_details(db, patient, ch: Checkin, body: CheckinSubmit, meds, asked, answers, pictures, concern,
                 signs) -> dict:
    """Add how the patient feels (and any further urgent signs) to their emergency report. It stays urgent."""
    ch.questions, ch.answers, ch.picture_keys, ch.concern = asked, answers, pictures, concern
    ch.emergency_signs = list(dict.fromkeys([*ch.emergency_signs, *signs]))
    ch.medications = [{"name": m.name, "dose": m.dose} for m in meds]
    ch.helper_name = body.helper_name or ch.helper_name
    _, reasons = triage.triage(answers, concern=concern, emergency_signs=ch.emergency_signs)
    reasons += [f"Tapped picture: {triage.label(k)}" for k in pictures
                if not any(a["key"] == k and a["answer"] in ("yes", "not_sure") for a in answers)]
    reasons = [r for r in reasons if r != "No symptoms reported"]
    case = db.scalar(select(AdverseEventCase).where(AdverseEventCase.checkin_id == ch.id))
    if case:
        case.triage_reasons = reasons
        db.add(CaseEvent(case_id=case.id, actor_id=patient.user_id, kind="note",
                         text="Patient added how they feel to this emergency report"))
    audit.record(db, patient.user_id, "checkin.add_details", "checkin", ch.id)
    db.commit()
    return {"checkin_id": ch.id, "case_id": case.id if case else None, "priority": "urgent", "emergency": True,
            "message": "Thank you. We added this to your report. If you have not called 911 yet, call now."}


@router.get("/patients/me/reports")
def my_reports(db: DB, patient: CurrentPatient):
    checkins = db.scalars(select(Checkin).where(Checkin.patient_id == patient.id)
                          .order_by(Checkin.submitted_at.desc()).limit(50)).all()
    cases = {c.checkin_id: c for c in db.scalars(select(AdverseEventCase).where(
        AdverseEventCase.patient_id == patient.id))}
    out = []
    for ch in checkins:
        case = cases.get(ch.id)
        messages = []
        if case:
            messages = [{"text": e.text, "at": e.created_at} for e in db.scalars(
                select(CaseEvent).where(CaseEvent.case_id == case.id, CaseEvent.kind == "message")
                .order_by(CaseEvent.created_at))]
        out.append({
            "id": ch.id, "submitted_at": ch.submitted_at,
            "symptoms": [a["key"] for a in ch.answers if a["answer"] == "yes"],
            "status_text": PATIENT_STATUS.get(case.status, "") if case else "You said you were feeling fine.",
            "open": bool(case and case.status not in (RESOLVED, CLOSED)),
            "messages": messages,
        })
    return {"reports": out}
