# MediFlow v3 — Upgrade notes

## Added
- PostgreSQL-first Docker Compose stack and React 18 + TypeScript + Vite + Tailwind frontend.
- Development bearer authentication and role-based API authorization for administrator, doctor, nurse, receptionist, laboratory technician, and pharmacist.
- Patient MRN registry, duplicate candidate detection, demographics, emergency contacts, medical history, chronic conditions, allergies, medication history, diagnoses, procedures, consent/privacy metadata, previous visits, and document uploads.
- Structured triage, emergency warning flags, persisted internal escalation notifications, human acknowledgement, reassessment history, and escalation re-opening.
- Doctor/nurse/reception role workspaces and operational task queues.
- Clinical note drafts, formatting-only documentation assistant, and authorized signing.
- OPD tokens, priority ordering, status tracking, and heuristic wait estimates.
- Laboratory orders, sample collection, result entry, critical-result notifications, and acknowledgement.
- Prescription drafts, allergy-match warning, authorized review, pharmacy stock, reorder levels, and expiry tracking.
- Ward/bed board, admission request, bed assignment, discharge, and cleaning turnaround.
- Manual/simulated vital observations, configurable alert thresholds, notifications, and acknowledgement.
- Aggregate operations copilot and clinical audit events.
- Emergency safety gate in the original multi-agent scheduler and deterministic emergency recommendation/summary overrides.

## Preserved
- Original FastAPI workflow engine and legacy workflow API routes (now authenticated).
- Ollama local LLM client and rule-based fallbacks.
- MCP registry, multi-agent pipeline, doctor/slot scheduling, recommendation persistence, and WebSocket workflow events (WebSocket connections now require a bearer token query parameter).

## Validation performed in the packaging environment
- Python source compilation and AST parsing: passed.
- Frontend TypeScript/JSX static check with temporary ambient module stubs: passed.
- Docker Compose YAML and frontend package JSON parsing: passed.
- Full backend pytest and actual Vite production build could not be executed because this environment had no network access and lacked the `aiosqlite` runtime package and frontend npm dependencies. Install the declared dependencies and run the documented tests/build locally.

## Not production-ready
See `docs/CLINICAL_SAFETY.md` for identity hardening, clinical validation, device/LIS/PACS integration, database migrations, encryption, audit, privacy, and deployment requirements.

## 3.1.0 — MRN-linked clinical workflow milestone

- Added `GET /api/v1/patients/{patient_id}/journey`, a patient-centred chronological timeline that resolves all linked records to the patient's unique MRN.
- Added the Patient Journey workspace to the React application with patient selection, MRN identity, workflow counters, refresh, and a chronological cross-module timeline.
- Timeline aggregates registration, visits, triage and reassessments, OPD queue, clinical notes, lab orders/results, prescriptions, admission, discharge, and monitoring events.
- Timeline visibility is filtered using the signed-in role's module permissions; journey views are audit logged.
- Tightened patient linkage for triage, OPD queue, laboratory orders, and admissions: new records must reference a registered patient and display the canonical patient name. Lab results must match the patient on their originating lab order.
- Fixed the missing `os` import in `db/clinical.py` so sample-data seeding can evaluate its environment flag during startup.
- This milestone connects the existing modules through the same internal patient ID and presents the unique MRN as the cross-module human identifier. It does not implement external hospital integrations or certify clinical workflows.


## V3.2 — External integration adapters and security foundations

- Added optional Twilio SMS/WhatsApp adapter with E.164 validation, recorded channel consent, generic message templates, provider status and masked delivery metadata.
- Added hospital-selected drug-interaction service adapter; unavailable/empty data is explicitly unknown, never interpreted as safe. Pharmacist/doctor review remains required.
- Added lab reference range proposal, doctor approval, and exact analyte/unit plus age/sex-aware matching for numeric result flags. No automatic critical classification.
- Added signed device observation ingest with HMAC-SHA256, source allowlist, timestamp freshness, unique nonce replay rejection, numeric plausibility bounds, and configured human-review alerts.
- Added DICOMweb QIDO-RS study metadata lookup by patient MRN. No image viewer or PACS write path is included.
- Added Alembic migration baseline, password hash strengthening with legacy hash upgrade, login throttling, security headers, production configuration gates, and Fernet encryption for newly uploaded attachments when configured.
- Added Integrations & Safety workspace and patient notification-consent controls.
- Existing clinical workflow tables and MRN-linked journey are retained; migration is non-destructive.
- External credentials, licensed drug database, local laboratory policy, medical device hardware, PACS endpoint, production identity provider, and clinician validation remain deployment requirements.

## v3.3 (frontend redesign + audit fixes)
- New medical-theme frontend: light/dark, animated shell, command palette (Ctrl+K), pulse line, 15 redesigned modules.
- `scripts/seed_demo.py` seeds fictional demo patients through the API (`--base`, `--force`).
- Backend fixes: partial PUT /patients no longer wipes omitted fields; signed notes cannot be re-signed; stock/reorder cannot be negative; blank medication rejected; vitals `source` cannot spoof `device:*`; triage acknowledger recorded from the session; login throttle keyed by IP+email and failed logins audited; PACS 204 returns an empty list and sends `Accept: application/dicom+json`.

### v3.3 additions (second pass)
- Rose/crimson identity (replaces the teal theme), richer motion: route transitions, staggered rows, pointer spotlight on cards, animated week strip, live-data indicators.
- New modules: Appointments, bed transfer, pharmacist verify/dispense, inventory create + expiry/low-stock alerts, medication lookup.
- AI drafts: SOAP structuring, patient summary, discharge-summary draft, follow-up message draft (grounded, clinician review required); Operations Copilot can phrase answers with Ollama under the same grounding check.
- Triage decision support (escalate-only) and broader emergency symptom/vital rules (chest tightness, dyspnoea, syncope, HR/RR/temperature extremes).
- Real-time `/ws/monitor`, respiratory-rate alert rule.
- Alembic `0002_v33_operations`, additive column sync for dev databases.
- Hardening: see README "What is new in v3.3". Tests: 16 new API tests (26 total).
