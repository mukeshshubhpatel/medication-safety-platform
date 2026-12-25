# Medication Safety Platform

## Summary

**The problem:** Side effects from medicines are often noticed by patients between visits and
never reach the care team, or reach it as unstructured notes that are hard to act on.

**What this project will do:** Two connected web portals on one backend. Patients record the
symptoms they notice after taking their medicines. Clinicians see each report with the
patient's medication list, medicine information, possible drug interactions and a
structured assessment of whether a medicine could have caused the symptom.

**Status:** Planning. No application code yet. See [docs/project-plan.md](docs/project-plan.md).

> A screening and documentation aid for clinician review. It does not diagnose, and it
> never tells a patient to start, stop or change a medicine.

## The two portals

| Portal | Who uses it | Main jobs |
| --- | --- | --- |
| Patient portal | Patients | Sign in, keep a medication list, answer a short symptom check-in built from their own medicines, see that it was sent |
| Clinical portal | Clinicians | Triaged queue of reports, patient profile and medicines, medicine information, interaction checks, causality worksheet, case status and notes |

## Planned stack

| Layer | Choice |
| --- | --- |
| Web front end | Next.js (React, TypeScript, Tailwind) |
| API | Python, FastAPI, Pydantic |
| Database | PostgreSQL |
| Medicine data | RxNorm, DailyMed, openFDA (public sources, checked licences) |
| Later | HL7 FHIR export, Android app |

## Built on earlier work

The symptom check-in, interaction rules and triage logic start from the evaluated code in
[t2dm-medication-safety-screening](https://github.com/mukeshshubhpatel/t2dm-medication-safety-screening)
(IEEE Healthcon 2026), generalised beyond type 2 diabetes.

## Data and privacy

Development uses synthetic patients only. No real patient data belongs in this repository.
Secrets go in `.env` files, which are never committed.
