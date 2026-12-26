"""Configurable external integration adapters for MediFlow.

Credentials are environment-only. Missing providers are reported as unavailable;
no adapter silently substitutes a simulated or clinically authoritative result.
"""
import os, json, hmac, hashlib, base64
from datetime import datetime
from typing import Optional
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from db.store import AsyncSessionLocal, NotificationRow
from db.clinical import (PatientProfile, LabReferenceRange, NotificationDelivery,
                         DeviceIngestEvent, VitalObservation, AuditEvent, uid, now, load, dump)
from routers.hospital import current_user, require, audit
from services.vitals import vital_flags
from agents.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/integrations", tags=["External Integrations"])


def _admin(user):
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required")


def _masked(value: str) -> str:
    value = value or ""
    return ("*" * max(0, len(value)-4)) + value[-4:]


@router.get("/status")
async def integration_status(user=Depends(current_user)):
    from sqlalchemy import func
    async with AsyncSessionLocal() as _s: approved_ranges=await _s.scalar(select(func.count()).select_from(LabReferenceRange).where(LabReferenceRange.status=="approved")) or 0
    if user["role"] not in {"admin", "doctor"}: raise HTTPException(403, "Administrator or doctor access required")
    return {
        "notifications": {"provider": "twilio", "configured": bool(os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN") and os.getenv("TWILIO_SMS_FROM")), "whatsapp_configured": bool(os.getenv("TWILIO_ACCOUNT_SID") and os.getenv("TWILIO_AUTH_TOKEN") and os.getenv("TWILIO_WHATSAPP_FROM") and all(os.getenv(k) for k in ("TWILIO_WHATSAPP_CONTENT_SID_APPOINTMENT_REMINDER","TWILIO_WHATSAPP_CONTENT_SID_CONTACT_RECEPTION","TWILIO_WHATSAPP_CONTENT_SID_FOLLOWUP_REMINDER")))},
        "drug_interactions": {"configured": bool(os.getenv("MEDIFLOW_DRUG_INTERACTION_API_URL")), "provider_name": os.getenv("MEDIFLOW_DRUG_INTERACTION_PROVIDER", "not configured"), "status": "configured_unvalidated" if os.getenv("MEDIFLOW_DRUG_INTERACTION_API_URL") else "not_configured; no-interaction result is never assumed"},
        "lab_reference_ranges": {"configured": approved_ranges>0, "approved_range_count": approved_ranges, "workflow_available": True, "approval_required": True, "status": "hospital-approved ranges must be entered and approved before use"},
        "bedside_monitoring": {"ingest_configured": bool(os.getenv("MEDIFLOW_DEVICE_SHARED_SECRET") and os.getenv("MEDIFLOW_DEVICE_ALLOWED_SOURCES")), "protocol": "signed HTTPS JSON observation adapter", "simulation": "not enabled by this adapter"},
        "pacs": {"configured": bool(os.getenv("MEDIFLOW_DICOMWEB_BASE_URL")), "standard": "DICOMweb QIDO-RS/WADO-RS", "base_url_configured": bool(os.getenv("MEDIFLOW_DICOMWEB_BASE_URL"))},
        "security": {"environment": os.getenv("MEDIFLOW_ENV", "development"), "secret_strength_ok": len(os.getenv("MEDIFLOW_AUTH_SECRET", "")) >= 32 and "development-only" not in os.getenv("MEDIFLOW_AUTH_SECRET", "") and "replace-this" not in os.getenv("MEDIFLOW_AUTH_SECRET", ""), "upload_encryption_configured": bool(os.getenv("MEDIFLOW_UPLOAD_ENCRYPTION_KEY")), "migration_system": "Alembic"},
        "clinical_validation": {"status": "not_certified", "requires": ["hospital-approved policies", "qualified clinician sign-off", "integration acceptance testing"]}
    }


class NotificationRequest(BaseModel):
    patient_id: str
    channel: str = Field(pattern="^(sms|whatsapp)$")
    message: str = Field(min_length=1, max_length=320)
    consent_confirmed: bool = False


@router.post("/notifications/send")
async def send_notification(body: NotificationRequest, user=Depends(require("notifications:send"))):
    if not body.consent_confirmed:
        raise HTTPException(400, "Explicit patient notification consent must be confirmed before sending")
    approved_templates={
        "Reminder: You have an appointment with our hospital. Please contact the hospital if you need to reschedule.",
        "Please contact the hospital reception at your convenience.",
        "Reminder: Please contact the hospital to arrange your follow-up appointment."
    }
    if body.message not in approved_templates:
        raise HTTPException(400, "Only approved generic notification templates may be sent. Do not include patient names, identifiers, or clinical information.")
    async with AsyncSessionLocal() as s:
        patient = await s.get(PatientProfile, body.patient_id)
        if not patient: raise HTTPException(404, "Patient not found")
        consent = load(patient.consents, {})
        consent_key = "sms_notifications" if body.channel == "sms" else "whatsapp_notifications"
        if consent.get(consent_key) is not True:
            raise HTTPException(403, f"Patient record does not contain active {body.channel.upper()} notification consent")
        phone = patient.phone or ""
        if not phone.startswith("+") or not phone[1:].isdigit() or not 8 <= len(phone[1:]) <= 15:
            raise HTTPException(400, "Patient phone must be stored in E.164 format")
    sid, token = os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN")
    sender = os.getenv("TWILIO_SMS_FROM") if body.channel == "sms" else os.getenv("TWILIO_WHATSAPP_FROM")
    template_keys={
        "Reminder: You have an appointment with our hospital. Please contact the hospital if you need to reschedule.":"APPOINTMENT_REMINDER",
        "Please contact the hospital reception at your convenience.":"CONTACT_RECEPTION",
        "Reminder: Please contact the hospital to arrange your follow-up appointment.":"FOLLOWUP_REMINDER"
    }
    content_sid=os.getenv("TWILIO_WHATSAPP_CONTENT_SID_"+template_keys[body.message]) if body.channel=="whatsapp" else None
    if not (sid and token and sender) or (body.channel=="whatsapp" and not content_sid):
        raise HTTPException(503, f"Twilio {body.channel} provider is not fully configured. Check credentials, sender, and (for WhatsApp) approved Content Template SIDs.")
    to_number = phone if body.channel == "sms" else (phone if phone.startswith("whatsapp:") else "whatsapp:" + phone)
    from_number = sender if body.channel == "sms" else (sender if sender.startswith("whatsapp:") else "whatsapp:" + sender)
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    message_data={"From":from_number,"To":to_number,"Body":body.message} if body.channel=="sms" else {"From":from_number,"To":to_number,"ContentSid":content_sid,"ContentVariables":"{}"}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, data=message_data, auth=(sid, token))
        if response.status_code >= 400:
            raise HTTPException(502, f"Messaging provider rejected the request (HTTP {response.status_code})")
        payload = response.json()
    except httpx.HTTPError:
        raise HTTPException(502, "Messaging provider is temporarily unreachable")
    except ValueError:
        raise HTTPException(502, "Messaging provider returned an invalid response")
    async with AsyncSessionLocal() as s:
        row = NotificationDelivery(patient_id=body.patient_id, channel=body.channel, recipient_masked=_masked(phone), provider="twilio", provider_message_id=payload.get("sid"), status=payload.get("status", "accepted"), created_by=user["email"])
        s.add(row); await s.commit(); await s.refresh(row)
    await audit(user, "notification.sent", "notification_delivery", row.id, {"channel": body.channel, "provider": "twilio", "status": row.status})
    return {"id": row.id, "status": row.status, "provider": "twilio", "recipient": _masked(phone), "provider_message_id": row.provider_message_id}


@router.get("/notifications/deliveries")
async def notification_deliveries(user=Depends(current_user)):
    if user["role"] not in {"admin", "doctor"}: raise HTTPException(403, "Administrator or doctor access required")
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(NotificationDelivery).order_by(NotificationDelivery.created_at.desc()).limit(200))).scalars().all()
        return [{"id":r.id,"patient_id":r.patient_id,"channel":r.channel,"recipient_masked":r.recipient_masked,"provider":r.provider,"provider_message_id":r.provider_message_id,"status":r.status,"error_code":r.error_code,"created_by":r.created_by,"created_at":r.created_at} for r in rows]


class RangeCreate(BaseModel):
    analyte: str = Field(min_length=1, max_length=120)
    specimen: str = ""
    unit: str = Field(min_length=1, max_length=40)
    sex: str = "any"
    age_min_years: Optional[float] = None
    age_max_years: Optional[float] = None
    lower_bound: Optional[float] = None
    upper_bound: Optional[float] = None
    source: str = Field(min_length=5, max_length=500)


@router.get("/lab-reference-ranges")
async def list_reference_ranges(analyte: Optional[str] = None, user=Depends(require("labs:read"))):
    async with AsyncSessionLocal() as s:
        q = select(LabReferenceRange).where(LabReferenceRange.status == "approved")
        if analyte: q = q.where(LabReferenceRange.analyte.ilike(analyte))
        rows = (await s.execute(q.order_by(LabReferenceRange.analyte))).scalars().all()
        return [{"id":r.id,"analyte":r.analyte,"specimen":r.specimen,"unit":r.unit,"sex":r.sex,"age_min_years":r.age_min_years,"age_max_years":r.age_max_years,"lower_bound":r.lower_bound,"upper_bound":r.upper_bound,"source":r.source,"approved_by":r.approved_by,"approved_at":r.approved_at} for r in rows]


@router.get("/lab-reference-ranges/pending")
async def pending_reference_ranges(user=Depends(current_user)):
    if user["role"] not in {"admin", "doctor"}: raise HTTPException(403, "Administrator or doctor access required")
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(LabReferenceRange).where(LabReferenceRange.status=="pending_approval").order_by(LabReferenceRange.created_at.desc()))).scalars().all()
        return [{"id":r.id,"analyte":r.analyte,"specimen":r.specimen,"unit":r.unit,"sex":r.sex,"age_min_years":r.age_min_years,"age_max_years":r.age_max_years,"lower_bound":r.lower_bound,"upper_bound":r.upper_bound,"source":r.source,"created_by":r.created_by,"created_at":r.created_at} for r in rows]


@router.post("/lab-reference-ranges")
async def create_reference_range(body: RangeCreate, user=Depends(current_user)):
    _admin(user)
    if body.lower_bound is None and body.upper_bound is None: raise HTTPException(400, "At least one numeric bound is required")
    if body.lower_bound is not None and body.upper_bound is not None and body.lower_bound > body.upper_bound: raise HTTPException(400, "Lower bound cannot exceed upper bound")
    if body.age_min_years is not None and body.age_min_years < 0 or body.age_max_years is not None and body.age_max_years < 0: raise HTTPException(400, "Age bounds cannot be negative")
    if body.age_min_years is not None and body.age_max_years is not None and body.age_min_years > body.age_max_years: raise HTTPException(400, "Minimum age cannot exceed maximum age")
    if body.sex.lower() not in {"any", "female", "male", "other"}: raise HTTPException(400, "Sex applicability must be any, female, male, or other")
    async with AsyncSessionLocal() as s:
        row = LabReferenceRange(**body.model_dump(), status="pending_approval", created_by=user["email"])
        s.add(row); await s.commit(); await s.refresh(row)
    await audit(user, "lab_reference_range.created_pending", "lab_reference_range", row.id, {"analyte": row.analyte})
    return {"id":row.id,"status":row.status,"message":"Range saved as pending approval; it is not used for result flagging until approved."}


@router.post("/lab-reference-ranges/{range_id}/approve")
async def approve_reference_range(range_id: str, user=Depends(current_user)):
    if user["role"] != "doctor":
        raise HTTPException(403, "Only a clinician with the doctor role can approve clinical reference ranges")
    async with AsyncSessionLocal() as s:
        row = await s.get(LabReferenceRange, range_id)
        if not row: raise HTTPException(404, "Reference range not found")
        row.status="approved"; row.approved_by=user["email"]; row.approved_at=now(); await s.commit()
    await audit(user, "lab_reference_range.approved", "lab_reference_range", range_id, {"source": row.source})
    return {"id":range_id,"status":"approved","approved_by":user["email"],"approved_at":row.approved_at}


class InteractionRequest(BaseModel):
    medications: list[str] = Field(min_length=2, max_length=30)


@router.post("/drug-interactions/check")
async def check_drug_interactions(body: InteractionRequest, user=Depends(current_user)):
    if user["role"] not in {"admin", "doctor", "pharmacist"}:
        raise HTTPException(403, "Only a doctor, pharmacist, or administrator can request an interaction check")
    medications=[item.strip() for item in body.medications if item and item.strip()]
    if len(medications)<2: raise HTTPException(400, "Provide at least two non-empty medication names")
    endpoint = os.getenv("MEDIFLOW_DRUG_INTERACTION_API_URL", "").strip()
    if not endpoint:
        await audit(user, "drug_interaction.check_unavailable", "medication_interaction", None, {"medication_count":len(medications)})
        return {"status":"not_configured", "source":None, "interactions":None, "clinical_meaning":"unknown", "message":"No validated interaction database is configured. This is not a negative interaction check; a pharmacist/clinician must use the hospital-approved reference."}
    key = os.getenv("MEDIFLOW_DRUG_INTERACTION_API_KEY", "")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(endpoint, json={"medications":medications}, headers={"Authorization":f"Bearer {key}"} if key else {})
        response.raise_for_status()
        if len(response.content)>1024*1024: raise ValueError("Provider response exceeds 1 MB")
        result=response.json()
        if not isinstance(result, dict) or not result.get("source") or not isinstance(result.get("interactions"), list) or len(result["interactions"])>100:
            raise ValueError("Provider response must include source and interactions array")
        await audit(user, "drug_interaction.check_completed", "medication_interaction", None, {"medication_count":len(medications), "provider":os.getenv("MEDIFLOW_DRUG_INTERACTION_PROVIDER", "configured provider")})
        return {"status":"review_required", "source":result["source"], "interactions":result["interactions"], "clinical_meaning":"requires_pharmacist_review", "message":"External database output is decision support only. Verify source currency and review every finding; absence of a returned interaction does not prove safety."}
    except (httpx.HTTPError, ValueError, json.JSONDecodeError):
        raise HTTPException(502, "Configured drug interaction provider is unavailable or returned an invalid response")


@router.post("/device-ingest/vitals")
async def ingest_device_vitals(request: Request, x_mediflow_signature: Optional[str] = Header(default=None)):
    secret = os.getenv("MEDIFLOW_DEVICE_SHARED_SECRET", "")
    if len(secret) < 32: raise HTTPException(503, "Device ingest is not configured with a sufficiently strong shared secret")
    raw = await request.body()
    if len(raw) > 16384: raise HTTPException(413, "Device payload exceeds 16 KB")
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    supplied = (x_mediflow_signature or "").removeprefix("sha256=")
    if not hmac.compare_digest(expected, supplied): raise HTTPException(401, "Invalid device signature")
    try: data = json.loads(raw)
    except Exception: raise HTTPException(400, "Invalid JSON payload")
    if not isinstance(data, dict): raise HTTPException(400, "Device payload must be a JSON object")
    source_id = str(data.get("source_id", ""))[:100]
    mrn = str(data.get("patient_mrn", ""))[:80]
    nonce = str(data.get("nonce", ""))[:100]
    try:
        sent_at = datetime.fromisoformat(str(data.get("sent_at", "")).replace("Z", "+00:00"))
        if sent_at.tzinfo is None: raise ValueError()
        if abs((datetime.now(sent_at.tzinfo)-sent_at).total_seconds()) > 300: raise HTTPException(401, "Device payload timestamp is outside the 5-minute acceptance window")
    except ValueError:
        raise HTTPException(400, "sent_at must be an offset-aware ISO-8601 timestamp")
    if not source_id or not mrn or not nonce: raise HTTPException(400, "source_id, patient_mrn and unique nonce are required")
    allowed_sources={x.strip() for x in os.getenv("MEDIFLOW_DEVICE_ALLOWED_SOURCES", "").split(",") if x.strip()}
    if not allowed_sources or source_id not in allowed_sources:
        raise HTTPException(403, "Device source is not in MEDIFLOW_DEVICE_ALLOWED_SOURCES")
    async with AsyncSessionLocal() as s:
        patient = (await s.execute(select(PatientProfile).where(PatientProfile.mrn == mrn, PatientProfile.active == True))).scalar_one_or_none()
        if not patient: raise HTTPException(404, "Active patient MRN not found")
        if (await s.execute(select(DeviceIngestEvent).where(DeviceIngestEvent.nonce==nonce))).scalar_one_or_none():
            raise HTTPException(409, "Duplicate device payload nonce")
        values = data.get("vitals", {})
        allowed = {"heart_rate","systolic_bp","diastolic_bp","spo2","temperature","respiratory_rate","glucose"}
        if not isinstance(values, dict) or not any(k in values for k in allowed): raise HTTPException(400, "At least one supported vital is required")
        clean = {}
        for key in allowed:
            if values.get(key) is not None:
                try: clean[key] = float(values[key])
                except (TypeError, ValueError): raise HTTPException(400, f"Invalid numeric value for {key}")
        plausibility={"heart_rate":(0,400),"systolic_bp":(0,400),"diastolic_bp":(0,300),"spo2":(0,100),"temperature":(20,50),"respiratory_rate":(0,150),"glucose":(0,2000)}
        for key,value in clean.items():
            low,high=plausibility[key]
            if not low <= value <= high: raise HTTPException(400, f"{key} is outside the accepted numeric input bounds")
        flags=vital_flags(clean)  # same configurable demonstration thresholds as manual observations; not certified alarm limits
        v = VitalObservation(patient_id=patient.id, source="device:"+source_id, recorded_by="device:"+source_id, notes="Authenticated device observation; clinical review required", alert_level="critical" if flags else "none", alert_flags=dump(flags), **clean)
        s.add(v); await s.flush()
        event = DeviceIngestEvent(source_id=source_id, patient_id=patient.id, observation_id=v.id, nonce=nonce, status="accepted_with_alert" if flags else "accepted")
        s.add(event)
        s.add(AuditEvent(actor="device:"+source_id,role="device",action="device.vitals_ingested",resource_type="vital_observation",resource_id=v.id,details=dump({"source_id":source_id,"configured_alerts":flags})))
        if flags:
            s.add(NotificationRow(id=uid("NTF"),workflow_id=None,recipient="authorized clinical team",channel="internal",message=f"Configured device vital alert for patient {patient.id}; human review required.",status="pending_acknowledgement",sent_at=now()))
        await s.commit()
    await ws_manager.emit_monitor("vitals_recorded",{"id":v.id,"patient_id":patient.id,"source":v.source,"heart_rate":v.heart_rate,"systolic_bp":v.systolic_bp,"diastolic_bp":v.diastolic_bp,"spo2":v.spo2,"temperature":v.temperature,"respiratory_rate":v.respiratory_rate,"glucose":v.glucose,"alert_level":v.alert_level,"alert_flags":flags,"recorded_at":v.recorded_at})
    return {"status":"accepted_with_alert" if flags else "accepted_for_review", "event_id":event.id, "observation_id":v.id, "patient_mrn":mrn, "configured_alerts":flags, "human_review_required":bool(flags), "message":"Observation stored. This endpoint does not validate device calibration, clinical accuracy, or alarm safety."}


@router.get("/device-ingest/events")
async def device_events(user=Depends(require("vitals:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(DeviceIngestEvent).order_by(DeviceIngestEvent.received_at.desc()).limit(200))).scalars().all()
        return [{"id":r.id,"source_id":r.source_id,"patient_id":r.patient_id,"observation_id":r.observation_id,"received_at":r.received_at,"status":r.status} for r in rows]


@router.get("/pacs/studies")
async def pacs_studies(patient_id: str, user=Depends(require("patients:read"))):
    base = os.getenv("MEDIFLOW_DICOMWEB_BASE_URL", "").rstrip("/")
    if not base: raise HTTPException(503, "DICOMweb PACS endpoint is not configured")
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile, patient_id)
        if not patient: raise HTTPException(404, "Patient not found")
    headers={"Accept":"application/dicom+json"}
    token=os.getenv("MEDIFLOW_DICOMWEB_BEARER_TOKEN", "")
    if token: headers["Authorization"]="Bearer "+token
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response=await client.get(base+"/studies", params=[("PatientID",patient.mrn),("includefield","StudyDate"),("includefield","StudyDescription"),("includefield","ModalitiesInStudy"),("includefield","StudyInstanceUID")], headers=headers)
    except httpx.HTTPError:
        raise HTTPException(502, "PACS endpoint is unreachable")
    if response.status_code==204:
        await audit(user,"pacs.studies_queried","patient",patient_id,{"study_count":0})
        return {"patient_mrn":patient.mrn,"studies":[],"source":"configured DICOMweb QIDO-RS","notice":"No studies found for this MRN."}
    if response.status_code in (401,403): raise HTTPException(502, "PACS authentication failed; check configured credentials")
    if response.status_code>=400: raise HTTPException(502, f"PACS query failed (HTTP {response.status_code})")
    try: studies=response.json()
    except Exception: raise HTTPException(502, "PACS returned an unsupported response; configure DICOM JSON")
    await audit(user,"pacs.studies_queried","patient",patient_id,{"study_count":len(studies) if isinstance(studies,list) else None})
    return {"patient_mrn":patient.mrn,"studies":studies if isinstance(studies,list) else [],"source":"configured DICOMweb QIDO-RS","notice":"Study metadata only. Retrieve images through a separately secured WADO-RS viewer; no image viewer is included."}
