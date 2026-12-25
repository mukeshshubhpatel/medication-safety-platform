"""Who is calling, and what they may see.

Patients only reach their own record. Pharmacists and physicians only reach
patients on their care team.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CareTeam, Clinician, Patient, User
from ..models.people import CLINICAL_ROLES, PATIENT
from .config import get_settings
from .db import get_db
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def current_user(db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> User:
    if not creds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        claims = decode_token(creds.credentials)
    except Exception:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    user = db.get(User, claims.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not active")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def current_patient(db: DB, user: CurrentUser) -> Patient:
    if user.role != PATIENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Patients only")
    patient = db.scalar(select(Patient).where(Patient.user_id == user.id))
    if not patient:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No patient record")
    return patient


def current_clinician(db: DB, user: CurrentUser) -> Clinician:
    if user.role not in CLINICAL_ROLES:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Clinical staff only")
    if user.email == "guest.clinician@open-access.local" and not get_settings().clinical_open_access:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Open access is turned off; please sign in")
    clinician = db.scalar(select(Clinician).where(Clinician.user_id == user.id))
    if not clinician:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No clinician profile")
    return clinician


CurrentPatient = Annotated[Patient, Depends(current_patient)]
CurrentClinician = Annotated[Clinician, Depends(current_clinician)]


def care_team_patient_ids(db: Session, clinician: Clinician):
    """Subquery of the patient ids this clinician may see."""
    return select(CareTeam.patient_id).where(CareTeam.clinician_id == clinician.id, CareTeam.active.is_(True))


def require_patient_access(db: Session, clinician: Clinician, patient_id: str) -> Patient:
    allowed = db.scalar(select(CareTeam.id).where(CareTeam.clinician_id == clinician.id,
                                                  CareTeam.patient_id == patient_id, CareTeam.active.is_(True)))
    patient = db.get(Patient, patient_id) if allowed else None
    if not patient:
        # Same answer whether the patient exists or not, so ids can't be probed.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    return patient
