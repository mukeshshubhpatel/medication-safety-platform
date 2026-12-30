"""Medicine reference list and each patient's medicines, with their history."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base, new_id, utcnow

ACTIVE = "active"
STOPPED = "stopped"


class Medication(Base):
    """A medicine the platform knows about (RxNorm-coded where possible)."""
    __tablename__ = "medications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    rxcui: Mapped[str | None] = mapped_column(String(20), index=True)
    drug_class: Mapped[str] = mapped_column(String(120), default="")
    source: Mapped[str] = mapped_column(String(40), default="local")  # local | rxnorm | typed (free text, never shown in search)


class PatientMedication(Base):
    __tablename__ = "patient_medications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    medication_id: Mapped[str | None] = mapped_column(ForeignKey("medications.id"))
    name: Mapped[str] = mapped_column(String(200))
    dose: Mapped[str] = mapped_column(String(120), default="")
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default=ACTIVE)
    # Who entered it. A patient-entered medicine is not a verified prescription.
    source: Mapped[str] = mapped_column(String(20), default="patient")  # patient | clinician | import
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MedicationChange(Base):
    """Timeline of a patient's medicine: added, changed, stopped, verified."""
    __tablename__ = "medication_changes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    patient_medication_id: Mapped[str] = mapped_column(ForeignKey("patient_medications.id"), index=True)
    change: Mapped[str] = mapped_column(String(20))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    changed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DrugLabel(Base):
    """FDA label sections for one medicine, cached from openFDA, split into searchable chunks."""
    __tablename__ = "drug_labels"
    key: Mapped[str] = mapped_column(String(200), primary_key=True)  # normalised name searched
    found: Mapped[bool] = mapped_column(Boolean, default=False)
    set_id: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(300), default="")
    effective_time: Mapped[str] = mapped_column(String(16), default="")
    chunks: Mapped[list] = mapped_column(JSON, default=list)  # [{id, section, text}]
    embed_model: Mapped[str] = mapped_column(String(80), default="")
    embeddings: Mapped[list] = mapped_column(JSON, default=list)  # one vector per chunk, same order
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
