# MediFlow v3 — Clinical safety and deployment boundaries

MediFlow v3 is a development prototype and workflow-management foundation. It is not a medical device, certified EHR, diagnostic system, prescribing system, or substitute for hospital policy and licensed clinical judgement.

## Non-negotiable safety controls in this build

- Suspected emergency symptoms and configured high-risk vital-sign thresholds create an escalation flag for human assessment.
- The legacy multi-agent triage pipeline preserves rule-detected emergency urgency even if the local language model proposes a lower level.
- The legacy scheduler does not book a routine OPD slot for an emergency workflow; it returns an explicit emergency escalation state instead.
- Emergency recommendation content is deterministic and cannot be softened by the language model.
- Triage reassessment and escalation acknowledgement are timestamped and audit logged.
- Clinical notes remain drafts until an authorized doctor/admin signs them.
- Prescriptions remain drafts until an authorized doctor/admin reviews them. AI does not prescribe or alter dose.
- Lab critical-result acknowledgement is recorded separately from result entry.
- Operations Copilot returns aggregate counts and operational summaries, not patient-specific data.

## Threshold and integration limitations

The example vital-sign thresholds are illustrative development defaults only. They must be replaced with thresholds approved for the actual patient population, age groups, care settings, device specifications, and local clinical protocols. They must not be used for clinical decisions as shipped.

The monitoring interface currently accepts manual/simulated observations. It does not claim to integrate or validate real bedside monitors. Device connectivity requires vendor-approved interfaces, identity/device mapping, time synchronization, validation, alarm governance, and failover testing.

The lab workflow stores entered results and metadata. It is not connected to a laboratory information system or analyzer. Reference ranges, units, critical thresholds, and result verification must come from validated laboratory configuration.

Medication interaction checks against a validated drug knowledge base are not included. Pharmacy stock values are seeded sample data. No prescription is transmitted to a pharmacy or treated as a legally valid order.

## Security and privacy work required before real deployment

- Replace the development HMAC session mechanism with a mature identity provider/OIDC, short-lived access tokens, refresh-token rotation, MFA, account lockout, and password reset.
- Replace demo credentials and the development secret. Set `MEDIFLOW_SEED_DEMO_USERS=false`.
- Enforce hospital/tenant scoping, patient-consent enforcement, minimum-necessary access, break-glass workflows, and access review.
- Store uploads in private encrypted object storage with malware scanning, signed download URLs, retention policies, backup, and disaster recovery.
- Add encryption at rest and in transit, secrets management, key rotation, rate limiting, CSRF protections where applicable, security headers, and penetration testing.
- Adopt formal database migrations (e.g. Alembic); `create_all` is used for this prototype bootstrap only.
- Validate applicable Indian privacy, health-record, retention, and interoperability requirements before production use.
- Perform clinical safety review, human-factors testing, audit validation, accessibility testing, and operational acceptance with the hospital.

## Emergency handling

An application alert is not an emergency response service. Staff must follow the hospital's approved emergency protocol and use established communication channels. A missing alert must never be interpreted as proof that a patient is safe.
