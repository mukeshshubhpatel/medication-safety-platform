# Project plan

Status: phases 1–3 built and tested (December 2026). Phase 4 has started: the rule-based
interaction screen and the Naranjo worksheet are in, and licensed data sources are still to come.

## Goal

Patients report symptoms they notice after taking medicines. Clinicians review each
report with the patient's medicines, medicine information, interactions and a causality
assessment, and track the case to closure.

## Patient-to-clinician workflow

1. Patient signs in and confirms consent.
2. Patient keeps a medication list (name, dose, start and stop dates).
3. Patient starts a check-in. Questions are generated from their own medicines and ask
   about observable symptoms in plain language, never naming a drug or asking the patient
   to judge cause.
4. Emergency warning signs (trouble breathing, swelling of the face or throat, chest pain,
   fainting or confusion, low blood sugar that does not get better) are asked first. Any one
   of them shows "Call 911" and sends an urgent report.
5. Patient submits. The report is saved and triaged: Urgent, Review or Routine.
6. The clinical portal shows the report in a queue, sorted by urgency.
7. Clinician opens it: symptoms, linked medicines, interactions, medicine information.
8. Clinician completes a causality worksheet (Naranjo / WHO-UMC) and writes a note.
9. Case moves through New, Under review, Needs attention, Resolved, Closed.

## Design rules

- **Rules decide, AI explains.** Severity, interactions and triage come from fixed,
  reviewed rules and public sources. An LLM may summarise or pull symptoms from free text,
  but never decides safety and never advises medicine changes. (The T2DM evaluation showed
  this raised accuracy and removed invented drugs.)
- **Suspected, not confirmed.** A reported symptom is a suspected adverse event until a
  clinician assesses it.
- **Causality is a clinician worksheet.** Naranjo / WHO-UMC are filled in by the clinician,
  with the software pre-filling only facts (dates, known side effects).
- **Every medicine fact has a source**, shown with a link and the date it was retrieved.

## Reused from the T2DM project

| T2DM file | Becomes |
| --- | --- |
| `survey_engine.py` | Check-in question generation and Algorithm 1 ranking |
| `clinical_logic.py` | Interaction rules, anticholinergic burden, sedative load, prescribing cascades, hypoglycaemia risk |
| `ade_utils.py` | Drug-class side-effect rules |
| `survey_review.py` | Triage (Urgent / Review / Routine) |
| `evaluation/` vignettes | Regression tests for the new engine |

SIDER (CC BY-NC-SA 4.0, non-commercial) is used only for the clinician evidence panel, since this is a
personal, non-commercial project. It must be removed before any commercial use.

## Data model (first version)

users, patients, clinicians, medications (reference), patient_medications, checkins,
checkin_answers, adverse_event_reports, causality_assessments, case_events (status history
and notes), audit_log. Shaped to map onto FHIR MedicationStatement and AdverseEvent later.

## Phases

| Phase | Scope |
| --- | --- |
| 1 | Accounts and roles, consent, patient medication list |
| 2 | Symptom check-in and submission, emergency screen, triage |
| 3 | Clinical portal: queue, patient profile, report review, case status |
| 4 | Medicine information and interaction engine with sources |
| 5 | Causality worksheet, AI summaries of free text. Built: evidence panel (rules, SIDER, FDA labels) with an optional OpenAI RAG summary |
| 6 | FHIR export, analytics, Android app |

First release: phases 1 to 3, with the rule-based interactions from the T2DM project.

## Decisions made

| Question | Decision |
| --- | --- |
| Who it is for | A product, with research use |
| Market | United States |
| Clinical scope | Type 2 diabetes first |
| Platforms | Web first; Android later |
| Language | English only for now. Every patient-facing word is in `frontend/patient-portal/src/strings.ts`, so other languages can be added later |
| Patients | Low literacy assumed: picture cards, one question per screen, Yes / No / Not sure, Read to me, large targets, phone + PIN sign-in, optional helper name |
| Stack | React + TypeScript (Vite) for both portals, FastAPI + SQLAlchemy + Alembic + PostgreSQL for the API; no Redis or Celery until there is background work |
| Voice input | Deferred until a speech-to-text service covered by a HIPAA BAA is chosen |
| Data | Synthetic patients only (the 20 T2DM EHR records) |
| Repository | Private |

## What changed from the T2DM survey

- Picture cards come before the questions. A tapped picture moves the matching question up
  (Algorithm 1 complaint matching). A tapped picture that is then answered No still sends
  the report for review.
- "How bad was it?" and "Did you need to see a doctor?" are asked for every symptom answered
  Yes, not only serious ones, so a very bad common symptom is triaged as urgent.
- The demo patients' birth dates are set to match the workbook's Age column. The workbook's
  own birth dates do not agree with its ages or clinical notes.

## Open decisions

1. Interaction data beyond the reviewed rule table. No free, validated interaction database
   is cleared for commercial use, so every option needs a licence review.
2. Hosting with a HIPAA BAA (for example AWS, Azure or Google Cloud) before any real patient uses it.
3. A real care-team phone number and on-call process for urgent reports.
4. Whether to add FHIR (MedicationStatement, AdverseEvent) export in phase 6 or earlier.
