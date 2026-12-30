# Medication Safety Platform

Patients report symptoms they notice after taking their medicines. Pharmacists and
physicians review each report with the patient's medication list, medicine information,
interaction checks and a causality worksheet, and track the case to closure.

> A screening and documentation aid for clinician review. It does not diagnose, and it
> never tells a patient to start, stop or change a medicine.

**Status:** phases 1–3 built and tested (accounts, medication list, symptom check-in,
triage, clinical review). US market, type 2 diabetes first, web first (Android later),
English only for now. All patient-facing words live in one file so other languages can
be added later. Synthetic data only.

## The two portals

| Portal | Who | What it does |
| --- | --- | --- |
| Patient portal (`frontend/patient-portal`, port 5173) | Patients, often with low literacy | Phone + PIN sign-in, consent, My medicines, a check-in (emergency screen, then picture cards, then one question per screen with Yes / No / Not sure), My reports with messages from the care team, Read to me on every screen, one-tap call buttons |
| Clinical portal (`frontend/clinical-portal`, port 5174) | Pharmacists and physicians | Dashboard, a case queue sorted by urgency, case review (answers, linked medicines, possible medicine causes with evidence and an optional AI summary, medicine information with sources, safety screen, Naranjo worksheet, assessment, status, internal notes and messages to the patient, timeline), patient profiles, verifying medicines that patients added |

## Layout

```
backend/                 FastAPI API (Python 3.12+)
  app/core/              settings, database, security, access rules
  app/models/            SQLAlchemy tables
  app/modules/           API routes: auth, medications, checkins, clinical
  app/intelligence/      rule engine ported from the T2DM project (questions, triage,
                         interactions, side-effect rules, Naranjo, emergency signs)
  app/integrations/      RxNorm (RxNav) medicine search
  migrations/            Alembic migrations (they own the schema)
  seed_data/             20 synthetic type 2 diabetes patients
  tests/                 pytest suite (runs on a throwaway SQLite database)
frontend/patient-portal  React + TypeScript (Vite)
frontend/clinical-portal React + TypeScript (Vite)
documentation/           project plan and decisions
```

## Run it locally

Needs Python 3.12+, Node 20+ and PostgreSQL.

```bash
# 1. API
cd backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt    # macOS/Linux: .venv/bin/pip
cp .env.example .env                                  # then set MSP_DATABASE_URL and MSP_JWT_SECRET
.venv/Scripts/python -m app.seed                      # runs migrations and loads the demo data
.venv/Scripts/python -m uvicorn app.main:app --port 8010

# 2. Portals (each in its own terminal)
cd frontend/patient-portal  && npm install && npm run dev    # http://127.0.0.1:5173
cd frontend/clinical-portal && npm install && npm run dev    # http://127.0.0.1:5174 (/clinical/ when hosted)
```

The portals send `/api` requests to port 8010. Set `MSP_API_URL` to point them somewhere else.
`python -m app.seed --reset` wipes and reloads the demo data. It refuses to run in production.

### Demo sign-ins (synthetic people)

| Who | Sign in |
| --- | --- |
| Patients P001–P020 | phone 555-010-0001 … 555-010-0020, PIN 2580 |
| Pharmacist | pharmacist@demo.test |
| Physician | physician@demo.test |

The staff password is `MSP_DEMO_STAFF_PASSWORD` if you set it, otherwise `demo-staff-2026`.

### Opening without signing in

Signing in is optional.

- **Patient portal:** "Start without signing in" gives each visitor a new, empty guest record of
  their own. It reaches the care team like any other patient, lasts until the browser tab is
  closed, and never shows anyone else's data.
- **Clinical portal:** "Open without signing in" opens as a shared *Guest clinician* who can see
  every patient. It is controlled by `MSP_CLINICAL_OPEN_ACCESS` (on by default) and the server
  refuses to start with it on when `MSP_ENVIRONMENT=production`, because with real patients it
  would expose every record.

### Tests

```bash
cd backend && .venv/Scripts/python -m pytest -q
```

They cover sign-in and lockout, patient and care-team isolation, check-in triage and the
emergency path, Naranjo scoring, medication changes and history, the case workflow, audit
entries, and keeping one patient's free text out of another's search results.

## Put it online for free (Vercel + Neon)

The repository is ready for [Vercel](https://vercel.com). One Vercel project serves the patient
portal at `/`, the clinical portal at `/clinical/` and the API at `/api`. The database is a free
[Neon](https://neon.com) Postgres database added from inside Vercel. Neither needs a credit card;
don't add one, and nothing can ever be charged.

1. Sign in to Vercel with **Continue with GitHub** and pick the free **Hobby** plan.
2. **Add New → Project**, import `medication-safety-platform` with Root Directory `./`. Don't use
   *Services* or *Import single project*; `vercel.json` sets the FastAPI preset. Click **Deploy**.
3. Add a free Neon database: in Vercel, **Storage** (or the Marketplace) → **Neon** → connect it
   to the project, which sets `DATABASE_URL`. Or create a project at console.neon.tech, copy its
   connection string, and add it in **Settings → Environment Variables** as `DATABASE_URL`.
4. **Deployments → ⋯ → Redeploy**.

The built portals live in `web/` and are committed, so Vercel needs no Node build. After changing
either portal, run `npm run build` in `frontend/patient-portal` and `frontend/clinical-portal`,
then `node scripts/collect-portals.mjs`, and commit `web/`.

On its first start the API creates the tables and loads the 20 synthetic patients, so nothing has
to be run by hand. The sign-in secret is derived from the database URL unless you set
`MSP_JWT_SECRET`. The hosted site runs as `public-demo`: synthetic data only, opening without
signing in allowed. The first visit after a quiet spell takes a few seconds while it wakes up.

## Possible medicine causes (evidence and AI summary)

On each case, **Find evidence** checks every reported symptom against each of the patient's
medicines in three sources, and shows the matching text with a link:

| Source | What it gives | Licence |
| --- | --- | --- |
| Rule table (from the T2DM project) | Reviewed drug-class side effects | Own work |
| [SIDER 4.1](http://sideeffects.embl.de/) | Side effects and label rates for 1,344 drugs (`backend/app/data/sider.json.gz`, built by `scripts/build_sider.py`) | CC BY-NC-SA 4.0: non-commercial use with credit |
| FDA labels via [openFDA](https://open.fda.gov/apis/drug/label/) | Boxed warning, warnings, adverse reactions and interaction sections, cached in the database | Public domain |

Each medicine gets strong, some or weak support from how many sources agree. If an OpenAI key
is set, the label passages are ranked with embeddings and GPT writes a short summary (RAG) that
must cite the evidence by id. The server drops any medicine the patient does not take and any
citation that does not exist. It never advises starting, stopping or changing a medicine. Only
symptoms, medicine names, age, sex, conditions and the patient's own words are sent to OpenAI,
never a name, record number or phone. This is for clinicians only; the patient portal never shows
a suspected cause.

To turn the AI summary on, set `OPENAI_API_KEY` (or `MSP_OPENAI_API_KEY`) in `backend/.env`, and in
Vercel under **Settings → Environment Variables**, then redeploy. Models: `MSP_OPENAI_CHAT_MODEL`
(default `gpt-4o-mini`) and `MSP_OPENAI_EMBED_MODEL` (default `text-embedding-3-small`).
Without a key everything else still works.

## Safety and privacy rules built in

- **Rules decide, AI explains.** Triage, interactions and the patient's questions come from fixed,
  reviewed rule tables. The optional AI summary only explains the cited evidence to clinicians.
- **Emergency first.** Every check-in starts with warning signs. Any one of them shows
  "Call 911" and flags the report as urgent.
- **Questions never name a medicine** and never ask the patient to judge the cause.
- **Suspected, not confirmed.** A report stays a suspected reaction until a clinician assesses it.
  Causality (Naranjo) is a clinician worksheet.
- **Least access.** Patients see only their own record. Clinicians see only patients on their
  care team. The API gives the same "not found" for other patients as for ids that don't exist.
- **Audit log** of every sign-in, record view and change.
- **No real patient data** in this repository. Secrets go in `.env`, which is never committed.
- Voice input is left out until a speech-to-text service covered by a HIPAA BAA is chosen.
  Read-aloud uses the browser's own speech, so nothing leaves the device.

## Built on earlier work

The question engine, interaction rules and triage come from the evaluated code in
[t2dm-medication-safety-screening](https://github.com/mukeshshubhpatel/t2dm-medication-safety-screening)
(IEEE Healthcon 2026). SIDER is used for clinician evidence only, under its non-commercial licence;
remove it (and `backend/app/data/sider.json.gz`) before any commercial use.
