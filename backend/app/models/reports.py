"""Check-ins (what the patient said), cases (what the care team does with it),
the case timeline, and causality worksheets."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base, new_id, utcnow

# Case status, in workflow order.
NEW = "new"
UNDER_REVIEW = "under_review"
NEEDS_ATTENTION = "needs_attention"
RESOLVED = "resolved"
CLOSED = "closed"
STATUSES = (NEW, UNDER_REVIEW, NEEDS_ATTENTION, RESOLVED, CLOSED)
OPEN_STATUSES = (NEW, UNDER_REVIEW, NEEDS_ATTENTION)

# Clinician's conclusion. A report starts as an adverse event (something happened
# after taking medicine); only a clinician can call it a suspected drug reaction.
NOT_ASSESSED = "not_assessed"
ASSESSMENTS = (NOT_ASSESSED, "suspected_adverse_drug_reaction", "not_medication_related",
               "medication_error", "unable_to_determine")


class Checkin(Base):
    """One submitted symptom check-in, stored exactly as answered."""
    __tablename__ = "checkins"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    submitted_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    helper_name: Mapped[str | None] = mapped_column(String(120))  # someone helped the patient answer
    medications: Mapped[list] = mapped_column(JSON, default=list)  # active medicines at the time
    questions: Mapped[list] = mapped_column(JSON, default=list)  # exactly what was asked
    answers: Mapped[list] = mapped_column(JSON, default=list)  # [{key, tier, answer, followups, triggering_medications}]
    emergency_signs: Mapped[list] = mapped_column(JSON, default=list)
    picture_keys: Mapped[list] = mapped_column(JSON, default=list)  # symptom cards the patient tapped
    concern: Mapped[str] = mapped_column(Text, default="")  # patient's own words, never rewritten
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdverseEventCase(Base):
    __tablename__ = "adverse_event_cases"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    checkin_id: Mapped[str] = mapped_column(ForeignKey("checkins.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20), default=NEW, index=True)
    priority: Mapped[str] = mapped_column(String(10), index=True)  # urgent | review | routine
    triage_reasons: Mapped[list] = mapped_column(JSON, default=list)
    assessment: Mapped[str] = mapped_column(String(40), default=NOT_ASSESSED)
    assigned_to_id: Mapped[str | None] = mapped_column(ForeignKey("clinicians.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CaseEvent(Base):
    """Case timeline: status changes, assignment, notes, assessment, messages to the patient."""
    __tablename__ = "case_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("adverse_event_cases.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(20))  # status | assigned | note | assessment | message | causality
    text: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CausalityAssessment(Base):
    __tablename__ = "causality_assessments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("adverse_event_cases.id"), index=True)
    medication_name: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(20), default="naranjo")
    answers: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(20))
    assessor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CaseEvidence(Base):
    """Evidence gathered for a case (rules, SIDER, FDA labels) and the AI summary, if one was made."""
    __tablename__ = "case_evidence"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("adverse_event_cases.id"), index=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    model: Mapped[str] = mapped_column(String(80), default="")  # "" when no AI summary was made
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
