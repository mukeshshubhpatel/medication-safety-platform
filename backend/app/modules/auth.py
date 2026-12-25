"""Sign-up and sign-in.

Patients sign in with a phone number and a 4-6 digit PIN (no long passwords).
Clinical staff sign in with email and password. Repeated wrong attempts lock the
account for a while, which is what makes a short PIN acceptable.
"""
from __future__ import annotations

import re
import secrets
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from ..core.config import get_settings
from ..core.db import utcnow
from ..core.permissions import DB, CurrentUser
from ..core.security import create_token, hash_secret, verify_secret
from ..models import CareTeam, Clinician, Consent, Patient, User, audit
from ..models.people import PATIENT

router = APIRouter(prefix="/auth", tags=["auth"])

CONSENT_VERSION = "2026-12"
GUEST_CLINICIAN_EMAIL = "guest.clinician@open-access.local"


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError("Enter a 10-digit US phone number")
    return digits


def check_pin(pin: str) -> str:
    if not re.fullmatch(r"\d{4,6}", pin or ""):
        raise ValueError("PIN must be 4 to 6 numbers")
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        raise ValueError("Choose a PIN that is harder to guess (not 1111 or 1234)")
    return pin


class PatientRegister(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str
    pin: str
    date_of_birth: date | None = None
    consent: bool
    helper_name: str | None = Field(default=None, max_length=120)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return normalize_phone(v)

    @field_validator("pin")
    @classmethod
    def _pin(cls, v: str) -> str:
        return check_pin(v)


class PatientLogin(BaseModel):
    phone: str
    pin: str


class StaffLogin(BaseModel):
    email: str
    password: str


class Session(BaseModel):
    token: str
    role: str
    name: str


def _session(user: User) -> Session:
    return Session(token=create_token(user.id, user.role), role=user.role, name=user.display_name)


def join_care_team(db, patient: Patient) -> None:
    """One clinic for now: a new patient joins every active clinician's care team, so
    their reports reach someone."""
    clinicians = db.scalars(select(Clinician).join(User, User.id == Clinician.user_id).where(User.is_active.is_(True)))
    for c in clinicians:
        db.add(CareTeam(patient_id=patient.id, clinician_id=c.id))


def _unusable_secret() -> str:
    return hash_secret(secrets.token_urlsafe(32))  # nobody knows it, so nobody can sign in with it


def _check_login(db, user: User | None, secret: str) -> User:
    s = get_settings()
    now = utcnow()
    if user and user.locked_until and user.locked_until.replace(tzinfo=now.tzinfo) > now:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Too many tries. Please wait {s.lockout_minutes} minutes and try again.")
    if not user or not user.is_active or not verify_secret(secret, user.secret_hash):
        if user:
            user.failed_logins += 1
            if user.failed_logins >= s.max_failed_logins:
                user.locked_until = now + timedelta(minutes=s.lockout_minutes)
                user.failed_logins = 0
            audit.record(db, user.id, "auth.login_failed", "user", user.id)
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That did not match. Please try again.")
    user.failed_logins = 0
    user.locked_until = None
    audit.record(db, user.id, "auth.login", "user", user.id)
    db.commit()
    return user


@router.post("/patient/register", response_model=Session, status_code=201)
def register_patient(body: PatientRegister, db: DB):
    if not body.consent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Consent is needed to use the app")
    if db.scalar(select(User.id).where(User.phone == body.phone)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This phone number already has an account")
    user = User(role=PATIENT, display_name=body.name.strip(), phone=body.phone, secret_hash=hash_secret(body.pin))
    db.add(user)
    db.flush()
    patient = Patient(user_id=user.id, date_of_birth=body.date_of_birth)
    db.add(patient)
    db.flush()
    db.add(Consent(patient_id=patient.id, consent_type="symptom_reporting", version=CONSENT_VERSION,
                   helper_name=body.helper_name))
    join_care_team(db, patient)
    audit.record(db, user.id, "patient.register", "patient", patient.id, helper=bool(body.helper_name))
    db.commit()
    return _session(user)


@router.post("/patient/login", response_model=Session)
def login_patient(body: PatientLogin, db: DB):
    try:
        phone = normalize_phone(body.phone)
    except ValueError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That did not match. Please try again.")
    user = db.scalar(select(User).where(User.phone == phone, User.role == PATIENT))
    return _session(_check_login(db, user, body.pin))


@router.post("/staff/login", response_model=Session)
def login_staff(body: StaffLogin, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.role != PATIENT))
    return _session(_check_login(db, user, body.password))


class GuestStart(BaseModel):
    consent: bool


@router.post("/guest/patient", response_model=Session, status_code=201)
def guest_patient(body: GuestStart, db: DB):
    """Use the patient portal without signing in. Each guest gets a new, empty record of
    their own; it lasts as long as the browser keeps the session."""
    if not body.consent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Consent is needed to use the app")
    user = User(role=PATIENT, display_name="Guest", secret_hash=_unusable_secret())
    db.add(user)
    db.flush()
    patient = Patient(user_id=user.id)
    db.add(patient)
    db.flush()
    db.add(Consent(patient_id=patient.id, consent_type="symptom_reporting", version=CONSENT_VERSION))
    join_care_team(db, patient)
    audit.record(db, user.id, "patient.guest_start", "patient", patient.id)
    db.commit()
    return _session(user)


@router.post("/guest/clinician", response_model=Session)
def guest_clinician(db: DB):
    """Open the clinical portal without signing in (only while MSP_CLINICAL_OPEN_ACCESS is on)."""
    if not get_settings().clinical_open_access:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    user = db.scalar(select(User).where(User.email == GUEST_CLINICIAN_EMAIL))
    if not user:
        user = User(role="pharmacist", email=GUEST_CLINICIAN_EMAIL, display_name="Guest clinician",
                    secret_hash=_unusable_secret())
        db.add(user)
        db.flush()
        db.add(Clinician(user_id=user.id, professional_type="pharmacist", organization="Open access"))
        db.flush()
    clinician = db.scalar(select(Clinician).where(Clinician.user_id == user.id))
    linked = select(CareTeam.patient_id).where(CareTeam.clinician_id == clinician.id)
    for pid in db.scalars(select(Patient.id).where(Patient.id.not_in(linked))):
        db.add(CareTeam(patient_id=pid, clinician_id=clinician.id))
    audit.record(db, user.id, "auth.guest_clinician", "user", user.id)
    db.commit()
    return _session(user)


@router.get("/me")
def me(user: CurrentUser, db: DB):
    out = {"id": user.id, "role": user.role, "name": user.display_name}
    if user.role == PATIENT:
        p = db.scalar(select(Patient).where(Patient.user_id == user.id))
        out["patient_id"] = p.id if p else None
    else:
        c = db.scalar(select(Clinician).where(Clinician.user_id == user.id))
        out["clinician_id"] = c.id if c else None
        out["professional_type"] = c.professional_type if c else None
    return out
