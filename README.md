# MediFlow V3.3 — Integrated Hospital Operations Platform

MediFlow v3 evolves the uploaded MediFlow v2 multi-agent workflow project into a modular hospital operations prototype. It retains the existing FastAPI workflow engine, Ollama integration, MCP registry, WebSocket workflow updates, doctor scheduling, recommendation pipeline, and audit trail, while adding clinical and operational modules.


## What is new in v3.3

- **Redesigned frontend:** rose/crimson medical identity, light and dark themes, animated shell, command palette (Ctrl+K), live monitoring.
- **Appointments:** book, reschedule, cancel/no-show and check in (`/api/v1/appointments`). Doctor double-booking and past bookings are blocked; check-in issues an OPD queue token.
- **Bed transfer:** move an admitted patient between beds or wards with an audited reason and history; the old bed goes to cleaning.
- **Pharmacy workflow:** prescriber review → pharmacist verify/query → dispense with automatic earliest-expiry stock deduction. Allergy findings are stored and must be acknowledged at dispensing.
- **Inventory:** create stock items, computed expiry status (expired / expiring soon), low-stock and expiry alerts, medication availability lookup (`/api/v1/medications/lookup`).
- **AI-assisted drafts (clinician review required):** real SOAP structuring, patient summary, discharge-summary draft and follow-up message draft. They use stored records or your own text. If a local Ollama model is running it may only re-phrase, and any answer containing numbers or words not present in the source is discarded (`source` in each response says which path ran).
- **Triage decision support:** escalate-only signals (symptoms and vitals) shown beside the form; it can raise attention but never lowers a priority, and it is not a probability.
- **Real-time monitoring:** `/ws/monitor` pushes every recorded or device-ingested observation to authorised roles; respiratory-rate alert rule added.
- **Alembic:** revision `0002_v33_operations` adds the new tables/columns without touching existing data. Run `alembic upgrade head` when upgrading a v3.2 database.
- **Security/hardening:** nurse can register patients, per-account login throttle with audited failures, legacy endpoints now role-checked, attachment content sniffing, attachment download limited to clinical roles, duplicate admission/lab-result guards, no spoofing of `device:*` sources.

## Windows quick start (no Docker)

Requirements: Python 3.11+, Node.js 18+. Open **PowerShell** in the project folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
powershell -ExecutionPolicy Bypass -File scripts\windows\setup.ps1        # one time
# terminal 1
powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1
# terminal 2
powershell -ExecutionPolicy Bypass -File scripts\windows\start-frontend.ps1
# terminal 3 (optional demo data, backend must be running)
powershell -ExecutionPolicy Bypass -File scripts\windows\seed-demo.ps1
# run all checks
powershell -ExecutionPolicy Bypass -File scripts\windows\test.ps1
```

Open http://localhost:5173 and sign in with a demo account below. API docs: http://localhost:8000/docs.

## Architecture

- **Backend:** FastAPI, Python 3.11+, SQLAlchemy async
- **Database:** PostgreSQL 16 (Docker default); SQLite remains available for local development/tests
- **Frontend:** React 18 + TypeScript + Vite
- **AI:** Existing local Ollama agents with deterministic rule-based fallbacks
- **Realtime:** Existing WebSocket workflow events
- **Authentication:** HMAC-signed bearer sessions, PBKDF2 password hashes, role checks, login throttling, security headers (production OIDC/SSO/MFA still required)
- **Deployment:** Docker Compose (PostgreSQL + API + Nginx-served frontend)

## Implemented modules

1. **Patient registry:** generated unique MRNs, demographics, emergency contacts, medical history, chronic conditions, allergies, medication history, diagnoses, procedures, consent/privacy metadata, visit history, duplicate candidate detection, and document uploads.
2. **Emergency triage:** structured symptoms and vitals, warning flags, nurse assessment, human escalation acknowledgement, and reassessment history. Suspected emergencies are not routed to routine appointments.
3. **Role workspaces:** administrator, doctor, nurse, receptionist, laboratory technician, and pharmacist roles with permission-checked API operations and role-aware navigation.
4. **Clinical documentation:** structured SOAP-style draft notes, formatting-only documentation assistant, and authorized clinician signature workflow.
5. **OPD queue:** check-in, department token, priority field, live queue list, called/in-consultation/completed/no-show/cancelled states.
6. **Laboratory:** test orders, sample collection, result entry, reference-range metadata, critical-result acknowledgement, and patient-linked report attachments.
7. **Medication/pharmacy:** prescription drafts and review, medication stock, reorder-level alerts, and expiry tracking. No automated prescribing or dose changes.
8. **Beds/admissions:** ward/bed board, admission requests, bed allocation, occupied/cleaning/available state, and bed turnaround.
9. **Operations Copilot:** role-authorized aggregate operational counts and rules-based insights.
10. **Patient monitoring:** manual/simulated vitals capture, configurable example alerts, acknowledgement/audit trail foundation.
11. **MRN-linked patient journey:** a chronological, role-filtered view connecting registration, visits, triage/reassessment, OPD queue, clinical notes, laboratory orders/results, prescriptions, admissions/discharge, and monitoring for one registered patient. The unique MRN is displayed across the timeline while the stable internal patient ID links records in the database.

The legacy `/workflow/*`, `/doctors`, `/appointments`, `/records`, `/recommendations`, `/notifications`, `/ws`, and `/system/stats` routes remain available.
12. **Integration adapters and security foundations:** opt-in Twilio SMS/WhatsApp delivery with patient consent and generic templates; configurable hospital drug-interaction service adapter that never assumes a missing result is safe; hospital-authored lab reference ranges with pending/doctor approval and age/sex/unit matching; signed, timestamped, replay-resistant device observation gateway; DICOMweb QIDO-RS study metadata lookup; Alembic migration baseline; stronger PBKDF2 password hashes, login throttling, security headers, production secret/TLS checks, and optional Fernet encryption for uploaded attachments.

## Quick start — Docker (recommended)

For an existing V3.1 installation, preserve your current `.env` and PostgreSQL volume. Add any required new provider variables from `.env.example`; do not replace the existing `.env` wholesale. The Compose default still connects the backend to its internal `db` service. Use `DATABASE_URL_DOCKER` only when intentionally pointing at an external PostgreSQL service.

1. Copy `.env.example` to `.env`.
2. Change `MEDIFLOW_AUTH_SECRET` and `POSTGRES_PASSWORD` to strong unique values.
3. For local demo only, keep `MEDIFLOW_SEED_DEMO_USERS=true`.
4. Run:

```bash
docker compose up --build
```

- Frontend: http://localhost:5173
- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/health

PostgreSQL data persists in the `postgres_data` Docker volume. Uploaded files are stored under `./uploads` in this development build.

## Local development

### Backend

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --port 8000
```

Set `DATABASE_URL` to a running PostgreSQL instance. For a quick isolated development run, use `sqlite+aiosqlite:///./mediflow.db` instead.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite runs at http://localhost:5173. The Vite development server proxies API calls only when configured; simplest local setup is to set `VITE_API_BASE=http://localhost:8000` in `frontend/.env.local` and enable the matching origin in backend `CORS_ORIGINS`.

## Development demo accounts

When `MEDIFLOW_SEED_DEMO_USERS=true`, the backend creates these users if they do not already exist:

| Role | Email | Password |
|---|---|---|
| Administrator | `admin@mediflow.local` | `Admin@123` |
| Doctor | `doctor@mediflow.local` | `Doctor@123` |
| Nurse | `nurse@mediflow.local` | `Nurse@123` |
| Receptionist | `reception@mediflow.local` | `Reception@123` |
| Lab technician | `lab@mediflow.local` | `Lab@123` |
| Pharmacist | `pharmacy@mediflow.local` | `Pharmacy@123` |

These are public demo credentials, not production credentials. Disable demo-user seeding and sample data seeding, and provision real identities and hospital master data before any shared deployment. Set `MEDIFLOW_SEED_DEMO_USERS=false` and `MEDIFLOW_SEED_SAMPLE_DATA=false`.

## API route groups

All new routes are under `/api/v1` and require a bearer token except `/auth/login` and `/auth/demo-accounts`.

| Area | Main routes |
|---|---|
| Authentication | `POST /auth/login`, `GET /auth/me` |
| Patients | `GET/POST /patients`, `GET/PUT /patients/{id}`, `POST /patients/{id}/visits`, `GET /patients/{id}/journey` |
| Triage | `GET/POST /triage`, `POST /triage/{id}/acknowledge`, `POST /triage/{id}/reassess`, `GET /triage/{id}/history` |
| Workbench | `GET /workbench/summary`, `GET /workbench/tasks` |
| Notes | `POST /notes`, `GET /patients/{id}/notes`, `POST /notes/{id}/sign`, `POST /ai/documentation/draft` |
| OPD queue | `GET/POST /queue`, `PATCH /queue/{id}` |
| Laboratory | `GET/POST /labs/orders`, `PATCH /labs/orders/{id}/collect`, `GET/POST /labs/results`, `POST /labs/results/{id}/acknowledge` |
| Pharmacy | `GET/POST /prescriptions`, `POST /prescriptions/{id}/review`, `GET/PATCH /inventory` |
| Beds | `GET /beds`, `GET/POST /admissions`, `POST /admissions/{id}/assign-bed`, `POST /admissions/{id}/discharge`, `POST /beds/{id}/cleaning` |
| Monitoring | `POST /vitals`, `GET /vitals/{patient_id}`, `POST /vitals/{id}/acknowledge` |
| Attachments | `POST /attachments`, `GET /patients/{id}/attachments`, `GET /attachments/{id}/download` |
| Operations | `GET /operations/copilot`, `GET /audit` (admin), `GET/POST /users` (admin) |
| Integrations | `GET /integrations/status`, `POST /integrations/notifications/send`, `GET /integrations/notifications/deliveries`, `POST /integrations/drug-interactions/check`, lab range list/propose/approve endpoints, signed `POST /integrations/device-ingest/vitals`, `GET /integrations/device-ingest/events`, `GET /integrations/pacs/studies` |

## Important implementation notes

- PostgreSQL is the Docker default. Alembic migrations now run before the API starts. The initial migration is idempotent for existing V3.1 databases and preserves data; future schema changes must use new revisions.
- Seeded beds and medication stock are sample/demo data.
- Duplicate detection returns candidates and blocks a second create in the UI; staff must reconcile the existing record manually.
- Cross-module clinical records use the same stable `patient_id` reference. The patient journey endpoint resolves that reference to the unique MRN and aggregates permitted records into a chronological timeline. New triage, queue, lab-order, and admission records must reference an existing registered patient; lab results must match their originating order's patient.
- Patient Journey is a workflow trace, not a synthesized clinical summary, diagnosis, treatment recommendation, or substitute for reviewing the source record.
- Document upload accepts PDF, PNG, and JPEG up to 10 MB. Local disk storage is for development only.
- The AI documentation assistant organizes text supplied by a clinician; it does not infer diagnoses or treatment plans.
- Example vital thresholds are not validated clinical thresholds.
- SMS/WhatsApp has an opt-in Twilio adapter; it remains unavailable until provider credentials, sender registration, and patient consent are configured.
- Drug interaction checking is an adapter contract for a hospital-selected, validated database. Without it the response is explicitly `not_configured` / `unknown`, never “safe”.
- Lab ranges are hospital-entered, pending until doctor approval, and matched only on analyte, unit, sex, and age where available. Generic ranges are not seeded.
- Device observations can be received through a signed HTTPS JSON gateway with timestamp and nonce checks. This is not a certified bedside monitor or HL7/IEEE 11073 driver.
- PACS support currently queries DICOMweb QIDO-RS study metadata only; it does not include image viewing or WADO-RS retrieval.
- Uploaded attachments can be Fernet-encrypted when `MEDIFLOW_UPLOAD_ENCRYPTION_KEY` is set. Production also requires encrypted PostgreSQL storage, TLS, a secrets vault, identity management, and clinical/privacy validation.

## Verify the MRN-linked patient journey

1. Sign in as an authorized demo role and register a patient in Patient Registry.
2. Copy the patient MRN shown in the registry.
3. Create records for that same patient in triage, clinical notes, OPD queue, laboratory, medication, admission, and monitoring (some actions are restricted by role).
4. Open **Patient Journey** in the sidebar and select that MRN. The timeline should show the records the signed-in role is permitted to view.
5. Open the API docs and call `GET /api/v1/patients/{patient_id}/journey` with a valid bearer token.

## Tests

```bash
pytest -q
```

Run frontend type-check/build from the `frontend` folder:

```bash
npm install
npm run build
```

The original v2 test suite remains in `tests/test_v2.py`. The v3 safety tests cover emergency triage non-downgrade and the emergency scheduler gate. Run tests with dependencies from `requirements.txt` installed.

## Integration setup and security

See [`docs/INTEGRATIONS_AND_SECURITY.md`](docs/INTEGRATIONS_AND_SECURITY.md) for provider configuration, signed device payloads, migration behavior, encryption setup, and the production/clinical validation gate.

## Safety and privacy

Read [`docs/CLINICAL_SAFETY.md`](docs/CLINICAL_SAFETY.md) before using the project. This is a development prototype, not a certified EHR or medical device. Do not use it for real patient care without security, clinical, regulatory, interoperability, and operational validation.
