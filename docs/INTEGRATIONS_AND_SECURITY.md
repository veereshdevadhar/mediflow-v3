# MediFlow V3.2 — integrations and security configuration

This release adds integration adapters and security foundations. Provider configuration is intentionally opt-in. An unconfigured integration is shown as unavailable; MediFlow does not fabricate successful delivery, safe drug combinations, validated reference ranges, device connectivity, or PACS results.

## 1. Database migrations

- Alembic is installed and `alembic upgrade head` runs before Uvicorn starts in the backend container.
- The initial revision uses idempotent metadata creation so it can be applied to a V3.1 database without dropping existing patient or workflow tables.
- Future schema changes must be added as new Alembic revisions; do not edit an already-applied revision.
- Existing V3.1 records are preserved. Back up the PostgreSQL volume before upgrades.

## 2. Authentication and secrets

- Passwords use PBKDF2-HMAC-SHA256 with 310,000 iterations for new hashes. Legacy V3.1 hashes remain verifiable and are upgraded on successful login.
- Failed sign-in attempts are throttled per client IP (8 failures / 15 minutes) in each backend process. Put a rate-limiting reverse proxy or identity provider in front of multi-instance deployments.
- HMAC-signed bearer sessions default to one hour (`MEDIFLOW_SESSION_TTL_SECONDS`). Use a unique random `MEDIFLOW_AUTH_SECRET` of at least 32 characters.
- Production startup refuses the development secret, demo users, sample-data seeding, missing upload-encryption key, and non-TLS PostgreSQL URL.
- Response security headers are added by middleware. Production must still terminate HTTPS at a trusted reverse proxy and set the exact HTTPS frontend origin in `CORS_ORIGINS`.
- Never commit `.env`, provider credentials, encryption keys, or tokens.

Generate secrets in PowerShell from the project directory:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put the first output in `MEDIFLOW_AUTH_SECRET` and the second in `MEDIFLOW_UPLOAD_ENCRYPTION_KEY` in `.env`. Keep a secure offline backup of the encryption key: encrypted uploads cannot be recovered without it. Existing unencrypted V3.1 files remain readable; new uploads are encrypted whenever the key is set. In production the key is mandatory.

PostgreSQL patient data must use encrypted storage at the database/provider layer and TLS in transit. The production startup check requires a `DATABASE_URL_DOCKER` containing `ssl=require` or `ssl=verify-full`. A locally managed Docker PostgreSQL container is for development, not a production security boundary.

## 3. SMS and WhatsApp (Twilio adapter)

Set in `.env`:

```dotenv
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_SMS_FROM=+1...
TWILIO_WHATSAPP_FROM=whatsapp:+1...
TWILIO_WHATSAPP_CONTENT_SID_APPOINTMENT_REMINDER=HX...
TWILIO_WHATSAPP_CONTENT_SID_CONTACT_RECEPTION=HX...
TWILIO_WHATSAPP_CONTENT_SID_FOLLOWUP_REMINDER=HX...
```

The sending endpoint is `POST /api/v1/integrations/notifications/send`. It requires an admin session, a registered patient, an E.164 phone number, the channel-specific consent flag in `patient_profiles.consents`, and a staff confirmation. Only three generic pre-approved templates are accepted; clinical results, diagnoses, medications and identifiers must not be sent in these messages. Provider credentials are read only from environment variables and are never returned by the status endpoint. Twilio sender registration, WhatsApp template approval, opt-out handling, delivery callbacks, and local legal review remain deployment tasks.

Patient consent keys:

- `sms_notifications: true`
- `whatsapp_notifications: true`

The patient registration form exposes these flags. They must reflect a real consent process; ticking a box in a demo is not a substitute for consent evidence.

## 4. Drug interaction provider adapter

Set `MEDIFLOW_DRUG_INTERACTION_PROVIDER`, `MEDIFLOW_DRUG_INTERACTION_API_URL`, and optionally `MEDIFLOW_DRUG_INTERACTION_API_KEY` only after the hospital selects and validates its licensed/approved drug knowledge source.

The adapter sends `POST` JSON:

```json
{"medications":["Medication A","Medication B"]}
```

The provider must return JSON with a `source` string and an `interactions` array. MediFlow labels all returned findings `review_required`; a pharmacist/clinician must review them. If no provider is configured, the API returns `not_configured` and `clinical_meaning: unknown`. It never reports “no interaction” merely because no database is connected. Confirm provider licensing, drug terminology mapping (preferably RxNorm/ATC as appropriate), strength/formulation matching, severity, evidence, update cadence, and audit requirements before use.

## 5. Laboratory reference ranges

- Admins may propose ranges with analyte, specimen, unit, sex applicability, age bounds, numeric bounds, and source citation.
- Proposed ranges start as `pending_approval` and are not used for result flags.
- Only a doctor-role account can approve a range. Hospital governance must ensure this role is assigned to a qualified clinician and that the source is the current hospital-approved laboratory policy.
- When a lab result has no manually supplied range, MediFlow can match an approved range by exact analyte name, unit, patient sex, and age. It may mark a numeric result `low`, `high`, or `within_range`. It never sets `critical` automatically; critical limits and notification escalation must be separately configured and validated by the lab.
- Do not seed generic reference values. Pediatric, pregnancy, age, sex, specimen, method, analyzer, and local-population differences require local validation.

## 6. Bedside monitoring device adapter

Endpoint: `POST /api/v1/integrations/device-ingest/vitals`.

Set `MEDIFLOW_DEVICE_SHARED_SECRET` to a random secret of at least 32 characters and `MEDIFLOW_DEVICE_ALLOWED_SOURCES` to a comma-separated allowlist of device gateway IDs. A gateway must send a JSON body with `source_id`, `patient_mrn`, unique `nonce`, offset-aware ISO-8601 `sent_at`, and numeric `vitals`. The request signature is HMAC-SHA256 over the exact raw request body and is sent in `X-MediFlow-Signature` (hex, optionally prefixed by `sha256=`). Timestamps older/newer than five minutes are rejected and nonce reuse is rejected. HTTPS is mandatory outside localhost. This is a generic signed JSON gateway, not a certified HL7/IEEE 11073 device driver. Validate device identity, calibration, clock synchronization, units, mapping, alarm delivery, downtime behavior, and clinical response procedures before connecting any bedside monitor. Stored observations are marked as device-originated and still require human review.

## 7. PACS / radiology

Set `MEDIFLOW_DICOMWEB_BASE_URL` to the trusted DICOMweb service base URL and `MEDIFLOW_DICOMWEB_BEARER_TOKEN` to its service token if required. `GET /api/v1/integrations/pacs/studies?patient_id=<internal-patient-id>` queries QIDO-RS `/studies` using the patient's MRN as DICOM PatientID. Only metadata is returned. No image viewer, WADO-RS retrieval, STOW-RS upload, DICOMweb OAuth refresh, modality worklist, or PACS write path is included. Use a hospital-approved PACS gateway and test patient identity matching, authorization, audit, and DICOM conformance before clinical use.

## 8. Clinical validation and go-live gate

This project is a development prototype. It is not a certified EHR, medical device, clinical decision support product, or substitute for a hospital LIS/PACS/ADT/identity system. Before real patient use, the hospital must complete at least:

- clinician-led workflow and terminology validation, including emergency escalation and discharge;
- laboratory director approval of analytes, methods, units, age/sex/specimen ranges, critical thresholds and notification acknowledgements;
- pharmacist-led medication database licensing, mapping, and alert validation;
- medical engineering validation of each device model, gateway, calibration, alarm path, and downtime procedure;
- PACS/DICOM conformance and identity reconciliation testing;
- privacy impact assessment, consent/retention policies, access review, breach response and applicable legal/regulatory compliance;
- penetration testing, dependency scanning, backup/restore and disaster recovery drills;
- production identity management (OIDC/SSO/MFA), secrets vault, TLS certificates, database encryption, monitoring and incident response.

The `clinical_validation` status in the admin workspace intentionally remains `not_certified`.

### Local device gateway smoke test (development only)

After setting `MEDIFLOW_DEVICE_SHARED_SECRET` and `MEDIFLOW_DEVICE_ALLOWED_SOURCES=monitor-gateway-01` in `.env`, restart the backend. Use a test patient's actual MRN from Patient Registry. This is a transport smoke test, not a monitor certification test:

```powershell
$secret = "paste-the-same-device-secret-configured-in-env"
$payload = (@{
  source_id = "monitor-gateway-01"
  patient_mrn = "MRN-REPLACE-WITH-TEST-PATIENT"
  nonce = [guid]::NewGuid().ToString()
  sent_at = [DateTimeOffset]::UtcNow.ToString("o")
  vitals = @{ heart_rate = 80; spo2 = 98 }
} | ConvertTo-Json -Compress)
$signature = python -c "import hmac,hashlib,sys; print(hmac.new(sys.argv[1].encode(),sys.argv[2].encode(),hashlib.sha256).hexdigest())" $secret $payload
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/integrations/device-ingest/vitals" -Method Post -Headers @{"X-MediFlow-Signature"=$signature} -ContentType "application/json" -Body $payload
```

The response should say `accepted_for_review` (or `accepted_with_alert` if a configured demonstration threshold is crossed). Re-sending the exact same payload must return HTTP 409 because the nonce has already been used. Never send real patient data through a development gateway.
