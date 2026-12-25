# Project plan

Status: draft for review. Nothing here is built yet.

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
4. Emergency symptoms (trouble breathing, swelling of the face or throat, chest pain) show
   "get emergency care now" immediately, before anything else.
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

SIDER (non-commercial licence) stays an optional research add-on, not a dependency.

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
| 5 | Causality worksheet, AI summaries of free text |
| 6 | FHIR export, analytics, Android app |

First release: phases 1 to 3, with the rule-based interactions from the T2DM project.

## Open decisions

1. Who it is for: portfolio / research demo, clinic pilot, or product.
2. Scope: diabetes first, or any medication from the start.
3. Platforms: web only, or web plus Android.
4. Repository visibility: private now, public later?
5. Interaction data beyond the reviewed rule table (no free, validated, commercially
   usable interaction database exists; options need licence review).
