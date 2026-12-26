# Production readiness roadmap

MediFlow v3.3 is a strong, working prototype. These are the items that still separate it from a system that can hold real patient data. Ordered by how much risk each removes.

## 1. Must-have before any real patient data
1. **Identity:** SSO (OIDC/SAML) with enforced MFA, short-lived access tokens + refresh/rotation, server-side session revocation, password reset, account lockout policy. Replace the hand-rolled HMAC token with a vetted JWT/OIDC library.
2. **Data protection:** managed PostgreSQL with encryption at rest, TLS everywhere, field-level encryption for sensitive columns, secrets in a vault (not `.env`), encrypted backups with restore drills, retention and deletion policy.
3. **Compliance programme:** DPDP Act (India) / HIPAA / GDPR mapping as applicable, consent management (granular, revocable, audited), data-processing agreements, breach-notification runbook, formal risk assessment. Clinical-software regulation (e.g. CDSCO / FDA / MDR) if any feature is described as decision support.
4. **Tamper-evident audit:** append-only, hash-chained audit log shipped to separate storage; "break-glass" access with reason capture; patient-access reports.
5. **Real database migrations:** convert the Alembic baseline into explicit, reviewed migrations with CI checks (upgrade from every released version), and stop using `create_all` in production.
6. **Clinical safety case:** hazard log, clinical-safety officer sign-off, validated thresholds (triage, vitals, lab ranges) from your clinicians instead of development defaults, alarm-fatigue testing.

## 2. Reliability and operations
7. Horizontal scaling: stateless API behind a load balancer, Redis for rate limiting, queues and WebSocket fan-out (the in-memory WS manager and login throttle are single-process).
8. Background workers (Celery/RQ/Arq) for notifications, device ingest retries, report generation; idempotency keys on write endpoints.
9. Observability: structured logs with request IDs, OpenTelemetry traces, Prometheus metrics, alerting and an on-call runbook; health/readiness probes.
10. CI/CD: lint, type-check, unit + API + browser (Playwright) tests, dependency and container scanning, SBOM, staged deploys, automatic rollback.
11. Load, soak and chaos testing; documented RPO/RTO and a tested disaster-recovery plan.

## 3. Clinical and operational depth
12. **Interoperability:** HL7 FHIR R4 API (Patient, Encounter, Observation, MedicationRequest, DiagnosticReport), HL7 v2 feeds for LIS/RIS, ABDM integration for India (ABHA ID, consent artefacts), DICOM viewer integration.
13. **Orders and results:** CPOE with order sets, LOINC/SNOMED CT/ICD-10 coding, barcode specimen labelling, analyser interfacing (ASTM/HL7), result verification step with `verified_by`, corrected-report workflow.
14. **Medication safety:** formulary with drug codes (RxNorm / local), licensed drug-interaction and allergy-class database, dose-range checking, MAR (medication administration record) with barcode scanning, controlled-substance register.
15. **Billing and insurance:** tariffs, estimates, invoices, TPA/insurance pre-authorisation and claims, payments, ledger and reconciliation.
16. **Scheduling depth:** doctor shift calendars, recurring templates, waitlists, overbooking rules, online/patient self-booking, SMS/WhatsApp reminders through approved templates.
17. **Inpatient care:** nursing care plans, shift handover, MAR, I/O charts, early-warning scores (NEWS2) as clinician-configured tools, OT scheduling, discharge planning checklist.
18. **Patient portal / mobile app:** reports, prescriptions, appointments and consent controls for patients; staff mobile app with push alerts for critical results and escalations.
19. **Inventory/supply chain:** purchase orders, suppliers, GRN, batch recalls, stock-take, automatic reorder suggestions, cold-chain monitoring.

## 4. AI, if you keep it
20. Evaluation harness with clinician-labelled test sets, regression tracking, red-teaming and a model/prompt change-control process.
21. Keep the current guard rails: AI output is a draft, grounded to sources, never auto-filed or sent; escalate-only triage; model/version recorded on every AI-assisted record.
22. Privacy review before using any hosted model; prefer on-prem/local inference for patient text.

## 5. Product quality
23. Accessibility audit (WCAG 2.2 AA), full keyboard and screen-reader pass, multilingual UI (Hindi, Kannada and other local languages), offline-tolerant mobile views.
24. Role-specific onboarding, in-app help, printable artefacts (wristbands, prescriptions, discharge summaries) with hospital branding and e-signature.
25. Analytics for administrators: throughput, wait times (measured, not heuristic), bed turnover, lab TAT, stock-outs, with data-quality checks.
