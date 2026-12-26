"""MediFlow v3 hospital workflows. Role checks are deliberately explicit.
This is a development/demo foundation, not a certified clinical decision system.
"""
import os, json, hmac, hashlib, secrets, uuid
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Header, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, func, or_
from db.store import AsyncSessionLocal, NotificationRow
from db.clinical import (PatientProfile, PatientVisit, TriageCase, TriageReassessment, QueueTicket, ClinicalNote, LabOrder, LabResult,
    Prescription, MedicationStock, Bed, Admission, VitalObservation, HospitalUser, AuditEvent, PatientAttachment, uid, now, dump, load)
from agents.ws_manager import ws_manager
from services import triage_rules
from services.vitals import vital_flags
from services.llm_guard import llm_text, grounded
from models.clinical import (PatientCreate,TriageCreate,NoteCreate,LabOrderCreate,LabResultCreate,PrescriptionCreate,
    AdmissionCreate,VitalsCreate,QueueCreate)

router=APIRouter(prefix="/api/v1",tags=["Hospital Platform"])
SECRET=os.getenv("MEDIFLOW_AUTH_SECRET","development-only-change-this-secret")
_LOGIN_FAILURES={}
_LOGIN_WINDOW_SECONDS=900
_LOGIN_MAX_FAILURES=8
UPLOAD_DIR=os.getenv("MEDIFLOW_UPLOAD_DIR","uploads")
os.makedirs(UPLOAD_DIR,exist_ok=True)

ROLE_PERMISSIONS={
 "admin":{"*"},
 "doctor":{"patients:read","patients:write","triage:read","triage:write","notes:write","labs:read","labs:write","prescriptions:read","prescriptions:write","inventory:read","beds:read","admissions:write","vitals:read","vitals:write","queue:read","queue:write","ops:read","attachments:read","attachments:write","appointments:read","appointments:write"},
 "nurse":{"patients:read","patients:write","triage:read","triage:write","notes:write","labs:read","prescriptions:read","inventory:read","beds:read","admissions:write","vitals:read","vitals:write","queue:read","queue:write","attachments:read","attachments:write","appointments:read","appointments:write"},
 "receptionist":{"patients:read","patients:write","queue:read","queue:write","beds:read","admissions:write","appointments:read","appointments:write"},
 "lab_technician":{"patients:read","labs:read","labs:write","attachments:read","attachments:write"},
 "pharmacist":{"patients:read","prescriptions:read","prescriptions:dispense","inventory:read","inventory:write"}}

def _hash_password(password, salt=None):
    salt=salt or secrets.token_hex(16); iterations=310000
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt.encode(),iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"
def _verify_password(password, encoded):
    try:
        parts=encoded.split("$")
        if len(parts)==4 and parts[0]=="pbkdf2_sha256":
            iterations=int(parts[1]); salt=parts[2]; digest=parts[3]
        elif len(parts)==2:  # Legacy V3.1 hashes remain valid during migration.
            salt,digest=parts; iterations=180000
        else: return False
        actual=hashlib.pbkdf2_hmac("sha256",password.encode(),salt.encode(),iterations).hex()
        return hmac.compare_digest(actual,digest)
    except Exception:return False
def _token(user):
    import base64
    payload=json.dumps({"sub":user.id,"email":user.email,"name":user.name,"role":user.role,"exp":int(datetime.utcnow().timestamp())+int(os.getenv("MEDIFLOW_SESSION_TTL_SECONDS", "3600"))},separators=(",",":" )).encode()
    body=base64.urlsafe_b64encode(payload).decode().rstrip("="); sig=hmac.new(SECRET.encode(),body.encode(),hashlib.sha256).hexdigest(); return body+"."+sig
def _decode(token):
    import base64
    try:
        body,sig=token.split(".",1); expected=hmac.new(SECRET.encode(),body.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected): raise ValueError()
        payload=json.loads(base64.urlsafe_b64decode(body+"="*((4-len(body)%4)%4)))
        if payload["exp"]<int(datetime.utcnow().timestamp()): raise ValueError()
        return payload
    except Exception: raise HTTPException(401,"Invalid or expired session")
async def current_user(authorization: Optional[str]=Header(default=None)):
    if not authorization or not authorization.lower().startswith("bearer "): raise HTTPException(401,"Sign in required")
    claims=_decode(authorization.split(" ",1)[1])
    async with AsyncSessionLocal() as s:
        user=await s.get(HospitalUser,claims["sub"])
        if not user or not user.active: raise HTTPException(401,"Account unavailable")
        return {"id":user.id,"email":user.email,"name":user.name,"role":user.role}
def require(permission):
    async def guard(user=Depends(current_user)):
        perms=ROLE_PERMISSIONS.get(user["role"],set())
        if "*" not in perms and permission not in perms: raise HTTPException(403,"Your role cannot perform this action")
        return user
    return guard
async def audit(user,action,resource_type,resource_id=None,details=None):
    async with AsyncSessionLocal() as s:
        s.add(AuditEvent(actor=user["email"],role=user["role"],action=action,resource_type=resource_type,resource_id=resource_id,details=dump(details or {}))); await s.commit()


def _upload_encrypt(data: bytes) -> bytes:
    key=os.getenv("MEDIFLOW_UPLOAD_ENCRYPTION_KEY", "")
    if not key:
        if os.getenv("MEDIFLOW_ENV", "development").lower()=="production":
            raise HTTPException(503,"Upload encryption key is not configured")
        return data
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode()).encrypt(data)
    except Exception:
        raise HTTPException(503,"Upload encryption key is invalid; generate a Fernet key")

def _upload_decrypt(data: bytes) -> bytes:
    key=os.getenv("MEDIFLOW_UPLOAD_ENCRYPTION_KEY", "")
    if not key: raise HTTPException(503,"Upload encryption key is unavailable")
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode()).decrypt(data)
    except Exception:
        raise HTTPException(500,"Unable to decrypt stored attachment")

def _number(value):
    try: return float(value)
    except (TypeError, ValueError): return None

def serialize(row, fields):
    out={}
    for f in fields:
        v=getattr(row,f,None)
        if f in {"emergency_contact","demographics","medical_history","chronic_conditions","allergies","medication_history","diagnoses","procedures","consents","privacy_preferences","symptoms","vitals","warning_flags","alert_flags","allergy_warnings"}: v=load(v,[] if f in {"medical_history","chronic_conditions","allergies","medication_history","diagnoses","procedures","symptoms","warning_flags","alert_flags","allergy_warnings"} else {})
        out[f]=v
    return out
PATIENT_FIELDS="id mrn first_name last_name dob sex blood_group phone email address emergency_contact demographics medical_history chronic_conditions allergies medication_history diagnoses procedures consents privacy_preferences created_at updated_at active".split()

class LoginBody(BaseModel): email:str; password:str
class ReviewBody(BaseModel): reviewer:str=""; action:str="acknowledge"
class StatusBody(BaseModel): status:str
class BedAssignBody(BaseModel): bed_id:str
class StockUpdateBody(BaseModel): quantity:int=Field(ge=0); reorder_level:Optional[int]=Field(default=None,ge=0); expiry_date:Optional[str]=None

@router.post("/auth/login")
async def login(body:LoginBody, request: Request):
    ip=(request.client.host if request.client else "unknown")+"|"+body.email.lower()
    now_ts=datetime.utcnow().timestamp()
    attempts=[t for t in _LOGIN_FAILURES.get(ip,[]) if now_ts-t < _LOGIN_WINDOW_SECONDS]
    if len(attempts)>=_LOGIN_MAX_FAILURES:
        raise HTTPException(429,"Too many failed sign-in attempts. Try again in 15 minutes.")
    async with AsyncSessionLocal() as s:
        user=(await s.execute(select(HospitalUser).where(HospitalUser.email==body.email.lower()))).scalar_one_or_none()
        if not user or not user.active or not _verify_password(body.password,user.password_hash):
            attempts.append(now_ts); _LOGIN_FAILURES[ip]=attempts
            await audit({"email":body.email.lower()[:120],"role":"anonymous"},"auth.login_failed","session",None,{"attempts_in_window":len(attempts)})
            raise HTTPException(401,"Incorrect email or password")
        _LOGIN_FAILURES.pop(ip,None)
        # Upgrade a legacy PBKDF2 hash after successful authentication.
        if not user.password_hash.startswith("pbkdf2_sha256$"):
            user.password_hash=_hash_password(body.password); await s.commit()
        return {"access_token":_token(user),"token_type":"bearer","user":{"id":user.id,"name":user.name,"email":user.email,"role":user.role}}
@router.get("/auth/me")
async def me(user=Depends(current_user)): return user
@router.get("/users")
async def list_users(user=Depends(current_user)):
    if user["role"]!="admin": raise HTTPException(403,"Administrator access required")
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(HospitalUser).order_by(HospitalUser.name))).scalars().all()
        return [{"id":x.id,"email":x.email,"name":x.name,"role":x.role,"active":x.active,"created_at":x.created_at} for x in rows]
@router.post("/users")
async def create_user(body:dict,user=Depends(current_user)):
    if user["role"]!="admin": raise HTTPException(403,"Administrator access required")
    email=str(body.get("email","")).strip().lower(); name=str(body.get("name","")).strip(); role=str(body.get("role","")).strip(); password=str(body.get("password", ""))
    if not email or "@" not in email or not name or role not in ROLE_PERMISSIONS or len(password)<12: raise HTTPException(400,"Provide a valid email, name, supported role, and password of at least 12 characters")
    async with AsyncSessionLocal() as s:
        if (await s.execute(select(HospitalUser).where(HospitalUser.email==email))).scalar_one_or_none(): raise HTTPException(409,"A user with this email already exists")
        x=HospitalUser(email=email,name=name,role=role,password_hash=_hash_password(password)); s.add(x); await s.commit(); await s.refresh(x)
        out={"id":x.id,"email":x.email,"name":x.name,"role":x.role,"active":x.active}
    await audit(user,"user.created","hospital_user",x.id,{"role":role}); return out

@router.get("/patients")
async def patients(q:Optional[str]=None,user=Depends(require("patients:read"))):
    async with AsyncSessionLocal() as s:
        stmt=select(PatientProfile).where(PatientProfile.active==True).order_by(PatientProfile.updated_at.desc()).limit(200)
        if q: stmt=select(PatientProfile).where(PatientProfile.active==True,or_(PatientProfile.mrn.ilike(f"%{q}%"),PatientProfile.first_name.ilike(f"%{q}%"),PatientProfile.last_name.ilike(f"%{q}%"),PatientProfile.phone.ilike(f"%{q}%"))).order_by(PatientProfile.updated_at.desc()).limit(200)
        rows=(await s.execute(stmt)).scalars().all(); out=[serialize(x,PATIENT_FIELDS) for x in rows]
    await audit(user,"patient_registry.viewed","patient_registry",None,{"query_used":bool(q),"result_count":len(out)})
    return out
@router.post("/patients")
async def create_patient(body:PatientCreate,user=Depends(require("patients:write"))):
    async with AsyncSessionLocal() as s:
        clauses=[]
        if body.phone: clauses.append(PatientProfile.phone==body.phone)
        if body.dob: clauses.append((PatientProfile.first_name.ilike(body.first_name)) & (PatientProfile.last_name.ilike(body.last_name)) & (PatientProfile.dob==body.dob))
        matches=(await s.execute(select(PatientProfile).where(PatientProfile.active==True,or_(*clauses)).limit(5))).scalars().all() if clauses else []
        if matches: return {"duplicate_candidates":[{"id":p.id,"mrn":p.mrn,"name":f"{p.first_name} {p.last_name}","dob":p.dob,"phone":p.phone} for p in matches],"requires_confirmation":True}
        p=PatientProfile(mrn="MRN-"+datetime.utcnow().strftime("%y%m%d")+"-"+uuid.uuid4().hex[:6].upper(),**{k:v for k,v in body.model_dump().items() if k not in {"emergency_contact","demographics","medical_history","chronic_conditions","allergies","medication_history","diagnoses","procedures","consents","privacy_preferences"}},emergency_contact=dump(body.emergency_contact),demographics=dump(body.demographics),medical_history=dump(body.medical_history),chronic_conditions=dump(body.chronic_conditions),allergies=dump(body.allergies),medication_history=dump(body.medication_history),diagnoses=dump(body.diagnoses),procedures=dump(body.procedures),consents=dump(body.consents),privacy_preferences=dump(body.privacy_preferences))
        s.add(p); await s.commit(); await s.refresh(p); result=serialize(p,PATIENT_FIELDS)
    await audit(user,"patient.created","patient",p.id,{"mrn":p.mrn}); return result
@router.get("/patients/{patient_id}")
async def patient_detail(patient_id,user=Depends(require("patients:read"))):
    async with AsyncSessionLocal() as s:
        p=await s.get(PatientProfile,patient_id)
        if not p: raise HTTPException(404,"Patient not found")
        visits=(await s.execute(select(PatientVisit).where(PatientVisit.patient_id==patient_id).order_by(PatientVisit.visit_date.desc()))).scalars().all()
        out={"patient":serialize(p,PATIENT_FIELDS),"visits":[serialize(v,"id visit_date department clinician visit_type status reason summary".split()) for v in visits]}
    await audit(user,"patient.record_viewed","patient",patient_id)
    return out
@router.get("/patients/{patient_id}/journey")
async def patient_journey(patient_id: str, user=Depends(require("patients:read"))):
    """Return a patient-centred, MRN-linked timeline across clinical modules.

    Data is read from the same patient_id foreign reference used by each module;
    the MRN is included as the human-facing cross-module identifier.
    """
    events=[]
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile,patient_id)
        if not patient:
            raise HTTPException(404,"Patient not found")
        mrn=patient.mrn
        patient_name=f"{patient.first_name} {patient.last_name}".strip()

        def add(kind,title,status,when,detail,source_id):
            if when:
                events.append({"type":kind,"title":title,"status":status,"occurred_at":when,
                               "detail":detail or "","source_id":source_id,"patient_id":patient_id,"mrn":mrn})

        add("registration","Patient registered", "active" if patient.active else "inactive",patient.created_at,
            "Unique master record number created",patient.id)
        visits=(await s.execute(select(PatientVisit).where(PatientVisit.patient_id==patient_id))).scalars().all()
        for x in visits: add("visit",f"{x.visit_type or 'Patient'} visit · {x.department or 'Unassigned department'}",x.status,x.visit_date,x.reason or x.summary,x.id)

        if "triage:read" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(TriageCase).where(TriageCase.patient_id==patient_id))).scalars().all()
            for x in rows: add("triage","Emergency triage assessment",x.escalation_status,x.created_at,
                f"Acuity: {x.acuity}. Symptoms: {', '.join(load(x.symptoms,[]))}. Warnings: {', '.join(load(x.warning_flags,[]))}",x.id)
            reassessments=(await s.execute(select(TriageReassessment).join(TriageCase,TriageReassessment.triage_case_id==TriageCase.id).where(TriageCase.patient_id==patient_id))).scalars().all()
            for x in reassessments: add("triage_reassessment","Triage reassessment","recorded",x.created_at,
                f"Reassessed by {x.reassessed_by}. Warnings: {', '.join(load(x.warning_flags,[]))}",x.id)

        if "queue:read" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(QueueTicket).where(QueueTicket.patient_id==patient_id))).scalars().all()
            for x in rows: add("queue",f"OPD queue · token {x.token}",x.status,x.checked_in_at,
                f"Department: {x.department}. Priority: {x.priority}",x.id)

        if "notes:write" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(ClinicalNote).where(ClinicalNote.patient_id==patient_id))).scalars().all()
            for x in rows: add("clinical_note",f"Clinical note · {x.note_type}",x.status,x.created_at,
                f"Author: {x.author}. {('Signed by '+x.signed_by) if x.signed_by else 'Awaiting clinician signature'}",x.id)

        if "labs:read" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(LabOrder).where(LabOrder.patient_id==patient_id))).scalars().all()
            for x in rows: add("lab_order",f"Lab order · {x.test_name}",x.status,x.ordered_at,
                f"Priority: {x.priority}. Sample: {x.sample_id or 'Not registered'}",x.id)
            results=(await s.execute(select(LabResult).where(LabResult.patient_id==patient_id))).scalars().all()
            for x in results: add("lab_result","Laboratory result", "critical — acknowledgement required" if x.critical and not x.acknowledged_at else x.flag,x.created_at,
                f"Result: {x.result_value} {x.unit}. Reference range: {x.reference_range or 'Not supplied'}",x.id)

        if "prescriptions:read" in ROLE_PERMISSIONS.get(user["role"],set()) or "prescriptions:write" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(Prescription).where(Prescription.patient_id==patient_id))).scalars().all()
            for x in rows: add("prescription",f"Prescription · {x.medication} {x.strength or ''}".strip(),x.status,x.created_at,
                f"Dose: {x.dose or 'Not specified'}. Frequency: {x.frequency or 'Not specified'}",x.id)

        if "admissions:write" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(Admission).where(Admission.patient_id==patient_id))).scalars().all()
            for x in rows:
                add("admission",f"Admission requested · {x.ward}","requested",x.created_at,"Admission request created",x.id)
                if x.admitted_at: add("admission","Patient admitted", "admitted",x.admitted_at,f"Ward: {x.ward}. Bed: {x.bed_id or 'Not assigned'}",x.id+"-admitted")
                if x.discharged_at: add("discharge","Discharge recorded","discharged",x.discharged_at,x.discharge_summary or "No discharge summary supplied",x.id+"-discharged")

        if "vitals:read" in ROLE_PERMISSIONS.get(user["role"],set()) or user["role"]=="admin":
            rows=(await s.execute(select(VitalObservation).where(VitalObservation.patient_id==patient_id))).scalars().all()
            for x in rows: add("monitoring","Patient observation",x.alert_level,x.recorded_at,
                f"HR: {x.heart_rate or '—'} · BP: {x.systolic_bp or '—'}/{x.diastolic_bp or '—'} · SpO₂: {x.spo2 or '—'} · Source: {x.source}",x.id)

        events.sort(key=lambda x:x["occurred_at"] or "")
        summary={"visits":len(visits),"timeline_events":len(events),"open_triage":sum(1 for e in events if e["type"]=="triage" and e["status"]!="acknowledged_by_human"),
                 "pending_labs":sum(1 for e in events if e["type"]=="lab_order" and e["status"]!="resulted"),
                 "active_admissions":sum(1 for e in events if e["type"]=="admission" and e["status"]=="admitted")}
    await audit(user,"patient.journey_viewed","patient",patient_id,{"mrn":mrn,"event_count":len(events)})
    return {"patient":{"id":patient_id,"mrn":mrn,"name":patient_name},"summary":summary,"events":events,
            "notice":"Timeline aggregates records linked by the internal patient ID and displays the patient's MRN. Visibility is limited by the signed-in role. This is a workflow view, not a clinical summary or care recommendation."}

@router.put("/patients/{patient_id}")
async def update_patient(patient_id:str,body:PatientCreate,user=Depends(require("patients:write"))):
    async with AsyncSessionLocal() as s:
        p=await s.get(PatientProfile,patient_id)
        if not p: raise HTTPException(404,"Patient not found")
        for k,v in body.model_dump(exclude_unset=True).items(): setattr(p,k,dump(v) if isinstance(v,(dict,list)) else v)
        p.updated_at=now(); await s.commit(); await s.refresh(p); result=serialize(p,PATIENT_FIELDS)
    await audit(user,"patient.updated","patient",patient_id); return result
@router.post("/patients/{patient_id}/visits")
async def add_visit(patient_id:str,body:dict,user=Depends(require("patients:write"))):
    async with AsyncSessionLocal() as s:
        if not await s.get(PatientProfile,patient_id): raise HTTPException(404,"Patient not found")
        v=PatientVisit(patient_id=patient_id,department=body.get("department"),clinician=body.get("clinician"),visit_type=body.get("visit_type","OPD"),status=body.get("status","completed"),reason=body.get("reason",""),summary=body.get("summary","")); s.add(v); await s.commit(); await s.refresh(v)
        out=serialize(v,"id patient_id visit_date department clinician visit_type status reason summary".split())
    await audit(user,"visit.created","visit",v.id); return out

@router.get("/triage")
async def triage_list(user=Depends(require("triage:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(TriageCase).order_by(TriageCase.created_at.desc()).limit(200))).scalars().all()
        return [serialize(x,"id patient_id patient_name symptoms vitals nurse_assessment acuity warning_flags escalation_status assigned_to reassessment_due created_at updated_at".split()) for x in rows]
@router.post("/triage")
async def create_triage(body:TriageCreate,user=Depends(require("triage:write"))):
    ev=triage_rules.evaluate(body.symptoms,body.vitals); flags=ev["emergency_flags"]
    emergency=bool(flags); acuity="emergency_escalation" if emergency else body.acuity
    async with AsyncSessionLocal() as s:
        linked_patient=await s.get(PatientProfile,body.patient_id) if body.patient_id else None
        if body.patient_id and not linked_patient: raise HTTPException(404,"Patient not found — select a registered MRN")
        if not linked_patient: raise HTTPException(400,"Triage must be linked to a registered patient MRN")
        linked_name=f"{linked_patient.first_name} {linked_patient.last_name}".strip()
        t=TriageCase(patient_id=linked_patient.id,patient_name=linked_name,symptoms=dump(body.symptoms),vitals=dump(body.vitals),nurse_assessment=body.nurse_assessment,acuity=acuity,warning_flags=dump(flags),escalation_status="awaiting_human_acknowledgement" if emergency else "pending",assigned_to=body.assigned_to)
        s.add(t)
        if emergency:
            s.add(NotificationRow(id=uid("NTF"),workflow_id=None,recipient="emergency department / triage lead",channel="internal",message=f"Immediate human triage escalation required for case {t.id}.",status="pending_acknowledgement",sent_at=now()))
        await s.commit(); await s.refresh(t); out=serialize(t,"id patient_id patient_name symptoms vitals nurse_assessment acuity warning_flags escalation_status assigned_to reassessment_due created_at updated_at".split())
    await audit(user,"triage.created","triage",t.id,{"flags":flags,"human_escalation":emergency})
    return {**out,"human_escalation_required":emergency,"safety_message":"Immediate in-person emergency assessment and escalation are required. This system does not diagnose, downgrade acuity, or authorize discharge." if emergency else "A qualified clinician must complete and own the triage decision."}
@router.post("/triage/{case_id}/acknowledge")
async def acknowledge_triage(case_id:str,body:ReviewBody,user=Depends(require("triage:write"))):
    async with AsyncSessionLocal() as s:
        t=await s.get(TriageCase,case_id)
        if not t: raise HTTPException(404,"Triage case not found")
        t.escalation_status="acknowledged_by_human"; t.assigned_to=user["name"]; t.updated_at=now(); await s.commit()
    await audit(user,"triage.escalation_acknowledged","triage",case_id); return {"id":case_id,"escalation_status":"acknowledged_by_human"}
@router.post("/triage/{case_id}/reassess")
async def reassess_triage(case_id:str,body:dict,user=Depends(require("triage:write"))):
    async with AsyncSessionLocal() as s:
        t=await s.get(TriageCase,case_id)
        if not t: raise HTTPException(404,"Triage case not found")
        updated_vitals=body.get("vitals",load(t.vitals,{})); assessment=body.get("nurse_assessment",t.nurse_assessment)
        flags=triage_rules.evaluate(load(t.symptoms,[]),updated_vitals)["emergency_flags"]
        t.vitals=dump(updated_vitals); t.nurse_assessment=assessment; t.reassessment_due=body.get("reassessment_due"); t.updated_at=now()
        previous_flags=load(t.warning_flags,[]); t.warning_flags=dump(list(dict.fromkeys(previous_flags+flags)))
        if flags:
            t.escalation_status="awaiting_human_acknowledgement"
            s.add(NotificationRow(id=uid("NTF"),workflow_id=None,recipient="emergency department / triage lead",channel="internal",message=f"New warning during triage reassessment for case {case_id}; immediate human review required.",status="pending_acknowledgement",sent_at=now()))
        s.add(TriageReassessment(triage_case_id=case_id,vitals=dump(updated_vitals),nurse_assessment=assessment,acuity=t.acuity,warning_flags=dump(flags),reassessed_by=user["name"]))
        await s.commit()
    await audit(user,"triage.reassessed","triage",case_id,{"vitals":updated_vitals,"new_warning_flags":flags,"nurse_assessment":assessment})
    return {"id":case_id,"updated_at":t.updated_at,"new_warning_flags":flags,"human_escalation_required":bool(flags)}

@router.get("/triage/{case_id}/history")
async def triage_history(case_id:str,user=Depends(require("triage:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(TriageReassessment).where(TriageReassessment.triage_case_id==case_id).order_by(TriageReassessment.created_at.asc()))).scalars().all()
        return [serialize(x,"id triage_case_id vitals nurse_assessment acuity warning_flags reassessed_by created_at".split()) for x in rows]

@router.get("/workbench/summary")
async def workbench_summary(user=Depends(current_user)):
    async with AsyncSessionLocal() as s:
        counts={"patients":await s.scalar(select(func.count()).select_from(PatientProfile)),"triage_open":await s.scalar(select(func.count()).select_from(TriageCase).where(TriageCase.escalation_status!="acknowledged_by_human")),"queue_waiting":await s.scalar(select(func.count()).select_from(QueueTicket).where(QueueTicket.status=="waiting")),"labs_pending":await s.scalar(select(func.count()).select_from(LabOrder).where(LabOrder.status!="resulted")),"beds_available":await s.scalar(select(func.count()).select_from(Bed).where(Bed.status=="available")),"critical_alerts":await s.scalar(select(func.count()).select_from(VitalObservation).where(VitalObservation.alert_level=="critical",VitalObservation.acknowledged_at==None))}
        return {"role":user["role"],"metrics":counts,"workspace":"doctor" if user["role"]=="doctor" else "nurse" if user["role"]=="nurse" else "reception" if user["role"]=="receptionist" else user["role"]}

@router.get("/workbench/tasks")
async def workbench_tasks(user=Depends(current_user)):
    tasks=[]
    async with AsyncSessionLocal() as s:
        if user["role"] in {"admin","doctor","nurse"}:
            triages=(await s.execute(select(TriageCase).where(TriageCase.escalation_status=="awaiting_human_acknowledgement").order_by(TriageCase.created_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"triage_escalation","title":f"Acknowledge triage escalation — {x.patient_name}","status":x.escalation_status,"created_at":x.created_at,"severity":"urgent"} for x in triages]
            notes=(await s.execute(select(ClinicalNote).where(ClinicalNote.status=="draft").order_by(ClinicalNote.created_at.desc()).limit(30))).scalars().all()
            if user["role"] in {"admin","doctor"}:
                tasks += [{"id":x.id,"type":"clinical_note","title":f"Review and sign {x.note_type} note", "status":x.status,"created_at":x.created_at,"severity":"normal"} for x in notes]
        if user["role"] in {"admin","doctor","lab_technician"}:
            critical=(await s.execute(select(LabResult).where(LabResult.critical==True,LabResult.acknowledged_at==None).order_by(LabResult.created_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"critical_lab_result","title":"Acknowledge critical laboratory result","status":"pending_acknowledgement","created_at":x.created_at,"severity":"urgent"} for x in critical]
        if user["role"] in {"admin","nurse","receptionist"}:
            admissions=(await s.execute(select(Admission).where(Admission.status=="requested").order_by(Admission.created_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"admission_request","title":f"Admission request — {x.patient_name}","status":x.status,"created_at":x.created_at,"severity":"normal"} for x in admissions]
        if user["role"] in {"admin","doctor","nurse"}:
            vital_alerts=(await s.execute(select(VitalObservation).where(VitalObservation.alert_level=="critical",VitalObservation.acknowledged_at==None).order_by(VitalObservation.recorded_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"vital_alert","title":"Acknowledge configured vital-sign alert","status":"pending_acknowledgement","created_at":x.recorded_at,"severity":"urgent"} for x in vital_alerts]
        if user["role"] in {"admin","nurse","doctor","receptionist"}:
            waiting=(await s.execute(select(QueueTicket).where(QueueTicket.status=="waiting").order_by(QueueTicket.checked_in_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"queue_waiting","title":f"OPD waiting — {x.patient_name}","status":x.status,"created_at":x.checked_in_at,"severity":"normal"} for x in waiting]
        if user["role"] in {"admin","pharmacist"}:
            rxs=(await s.execute(select(Prescription).where(Prescription.status.in_(["reviewed","pharmacist_verified"])).order_by(Prescription.created_at.asc()).limit(30))).scalars().all()
            tasks += [{"id":x.id,"type":"rx_verification" if x.status=="reviewed" else "rx_dispense","title":("Verify prescription — " if x.status=="reviewed" else "Dispense prescription — ")+x.medication,"status":x.status,"created_at":x.created_at,"severity":"normal"} for x in rxs]
            for st in (await s.execute(select(MedicationStock))).scalars().all():
                es=expiry_status(st.expiry_date)
                if es=="expired" and (st.quantity or 0)>0: tasks.append({"id":st.id,"type":"inventory_alert","title":f"Expired stock on shelf — {st.name} {st.strength or ''} ({st.batch_number or 'no batch'})".strip(),"status":"expired","created_at":st.updated_at,"severity":"urgent"})
                elif (st.quantity or 0)<=(st.reorder_level or 0): tasks.append({"id":st.id,"type":"inventory_alert","title":f"Low stock — {st.name} {st.strength or ''}".strip(),"status":"low_stock","created_at":st.updated_at,"severity":"normal"})
    return sorted(tasks,key=lambda x:(0 if x["severity"]=="urgent" else 1,x.get("created_at") or ""))

@router.post("/notes")
async def create_note(body:NoteCreate,user=Depends(require("notes:write"))):
    async with AsyncSessionLocal() as s:
        if not await s.get(PatientProfile,body.patient_id): raise HTTPException(404,"Patient not found")
        n=ClinicalNote(patient_id=body.patient_id,author=user["name"],role=user["role"],note_type=body.note_type,subjective=body.subjective,objective=body.objective,assessment=body.assessment,plan=body.plan,generated_draft=body.generated_draft,status="draft"); s.add(n); await s.commit(); await s.refresh(n); out=serialize(n,"id patient_id author role note_type subjective objective assessment plan generated_draft status signed_by signed_at created_at".split())
    await audit(user,"clinical_note.draft_created","clinical_note",n.id); return out
@router.get("/patients/{patient_id}/notes")
async def patient_notes(patient_id,user=Depends(require("patients:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(ClinicalNote).where(ClinicalNote.patient_id==patient_id).order_by(ClinicalNote.created_at.desc()))).scalars().all()
        return [serialize(x,"id patient_id author role note_type subjective objective assessment plan generated_draft status signed_by signed_at created_at".split()) for x in rows]
@router.post("/notes/{note_id}/sign")
async def sign_note(note_id:str,user=Depends(require("notes:write"))):
    if user["role"] not in {"doctor","admin"}: raise HTTPException(403,"Only an authorized clinician can sign notes")
    async with AsyncSessionLocal() as s:
        n=await s.get(ClinicalNote,note_id)
        if not n: raise HTTPException(404,"Note not found")
        if n.status=="signed": raise HTTPException(409,"Note is already signed")
        n.status="signed"; n.signed_by=user["name"]; n.signed_at=now(); await s.commit()
    await audit(user,"clinical_note.signed","clinical_note",note_id); return {"id":note_id,"status":"signed","signed_by":user["name"]}
@router.post("/queue")
async def queue_add(body:QueueCreate,user=Depends(require("queue:write"))):
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile,body.patient_id)
        if not patient: raise HTTPException(404,"Patient not found — select a registered patient MRN")
        latest=await s.scalar(select(func.max(QueueTicket.token)).where(QueueTicket.department==body.department)); token=(latest or 0)+1
        linked_name=f"{patient.first_name} {patient.last_name}".strip()
        q=QueueTicket(patient_id=patient.id,patient_name=linked_name,doctor_id=body.doctor_id,department=body.department,token=token,priority=body.priority,appointment_id=body.appointment_id); s.add(q); await s.commit(); await s.refresh(q); out=serialize(q,"id patient_id patient_name doctor_id department token priority status checked_in_at called_at completed_at appointment_id".split())
    await audit(user,"queue.checked_in","queue_ticket",q.id); return out
@router.get("/queue")
async def queue_list(user=Depends(require("queue:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(QueueTicket).where(QueueTicket.status.notin_(["completed","cancelled","no_show"])))).scalars().all()
        priority_order={"urgent_clinician_assessed":0,"authorized_priority":1,"routine":2}
        rows=sorted(rows,key=lambda x:(x.department,priority_order.get(x.priority,2),x.token))
        per_patient=max(1,int(os.getenv("QUEUE_ESTIMATED_MINUTES_PER_PATIENT","12")))
        positions={}
        out=[]
        for x in rows:
            position=positions.get(x.department,0)
            positions[x.department]=position+1
            item=serialize(x,"id patient_id patient_name doctor_id department token priority status checked_in_at called_at completed_at appointment_id".split())
            item["estimated_wait_minutes"]=position*per_patient
            out.append(item)
        return out
@router.patch("/queue/{ticket_id}")
async def queue_status(ticket_id:str,body:StatusBody,user=Depends(require("queue:write"))):
    if body.status not in {"waiting","called","in_consultation","completed","no_show","cancelled"}: raise HTTPException(400,"Invalid queue status")
    async with AsyncSessionLocal() as s:
        q=await s.get(QueueTicket,ticket_id)
        if not q: raise HTTPException(404,"Queue ticket not found")
        q.status=body.status
        if body.status=="called": q.called_at=now()
        if body.status=="completed": q.completed_at=now()
        await s.commit()
    await audit(user,"queue.status_changed","queue_ticket",ticket_id,{"status":body.status}); return {"id":ticket_id,"status":body.status}

@router.post("/labs/orders")
async def lab_order(body:LabOrderCreate,user=Depends(require("labs:write"))):
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile,body.patient_id)
        if not patient: raise HTTPException(404,"Patient not found — select a registered patient MRN")
        linked_name=f"{patient.first_name} {patient.last_name}".strip()
        o=LabOrder(**{**body.model_dump(),"patient_name":linked_name,"ordered_by":user["name"]}); s.add(o); await s.commit(); await s.refresh(o); out=serialize(o,"id patient_id patient_name test_name ordered_by priority status sample_id collected_at collected_by ordered_at updated_at".split())
    await audit(user,"lab_order.created","lab_order",o.id); return out
@router.get("/labs/orders")
async def labs_list(user=Depends(require("labs:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(LabOrder).order_by(LabOrder.ordered_at.desc()).limit(300))).scalars().all(); return [serialize(x,"id patient_id patient_name test_name ordered_by priority status sample_id collected_at collected_by ordered_at updated_at".split()) for x in rows]
@router.patch("/labs/orders/{order_id}/collect")
async def lab_collect(order_id:str,body:dict,user=Depends(require("labs:write"))):
    async with AsyncSessionLocal() as s:
        o=await s.get(LabOrder,order_id)
        if not o: raise HTTPException(404,"Lab order not found")
        o.status="sample_collected"; o.sample_id=body.get("sample_id") or uid("SMP"); o.collected_at=now(); o.collected_by=user["name"]; o.updated_at=now(); await s.commit()
    await audit(user,"lab.sample_collected","lab_order",order_id); return {"id":order_id,"status":"sample_collected","sample_id":o.sample_id}
@router.post("/labs/results")
async def lab_result(body:LabResultCreate,user=Depends(require("labs:write"))):
    async with AsyncSessionLocal() as s:
        o=await s.get(LabOrder,body.order_id)
        if not o: raise HTTPException(404,"Lab order not found")
        if o.patient_id != body.patient_id: raise HTTPException(409,"Result patient does not match the linked lab order")
        if o.status=="resulted": raise HTTPException(409,"This order already has a result; corrections need a separate, audited workflow")
        result_data=body.model_dump()
        if not result_data.get("reference_range") and result_data.get("unit"):
            from db.clinical import LabReferenceRange
            from datetime import date
            patient=await s.get(PatientProfile,o.patient_id)
            age_years=None
            if patient and patient.dob:
                try:
                    dob=date.fromisoformat(patient.dob[:10]); today=date.today()
                    age_years=today.year-dob.year-((today.month,today.day)<(dob.month,dob.day))
                except ValueError: pass
            candidates=(await s.execute(select(LabReferenceRange).where(LabReferenceRange.status=="approved",LabReferenceRange.analyte.ilike(o.test_name),func.lower(LabReferenceRange.unit)==result_data["unit"].strip().lower()).order_by(LabReferenceRange.approved_at.desc()))).scalars().all()
            patient_sex=(patient.sex or "unknown").lower() if patient else "unknown"
            approved=next((candidate for candidate in candidates
                if (candidate.sex or "any").lower() in {"any",patient_sex}
                and (candidate.age_min_years is None or (age_years is not None and age_years>=candidate.age_min_years))
                and (candidate.age_max_years is None or (age_years is not None and age_years<=candidate.age_max_years))),None)
            if approved:
                result_data["reference_range"]=f"{approved.lower_bound if approved.lower_bound is not None else '—'}–{approved.upper_bound if approved.upper_bound is not None else '—'} {approved.unit} (source: {approved.source})"
                try:
                    numeric=float(result_data["result_value"])
                    if approved.lower_bound is not None and numeric < approved.lower_bound: result_data["flag"]="low"
                    elif approved.upper_bound is not None and numeric > approved.upper_bound: result_data["flag"]="high"
                    else: result_data["flag"]="within_range"
                except (TypeError,ValueError):
                    result_data["flag"]="unreviewed"
        r=LabResult(**result_data); s.add(r); o.status="resulted"; o.updated_at=now()
        if body.critical:
            s.add(NotificationRow(id=uid("NTF"),workflow_id=None,recipient="authorized clinical team",channel="internal",message=f"Critical laboratory result entered for patient {body.patient_id}; result {r.id} requires acknowledgement.",status="pending_acknowledgement",sent_at=now()))
        await s.commit(); await s.refresh(r); out=serialize(r,"id order_id patient_id result_value unit reference_range flag report_text report_file_name critical acknowledged_by acknowledged_at verified_by verified_at created_at".split())
    await audit(user,"lab.result_entered","lab_result",r.id,{"critical":r.critical}); return out
@router.get("/labs/results")
async def lab_results(user=Depends(require("labs:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(LabResult).order_by(LabResult.created_at.desc()).limit(300))).scalars().all(); return [serialize(x,"id order_id patient_id result_value unit reference_range flag report_text report_file_name critical acknowledged_by acknowledged_at verified_by verified_at created_at".split()) for x in rows]
@router.post("/labs/results/{result_id}/acknowledge")
async def acknowledge_result(result_id:str,body:ReviewBody,user=Depends(require("labs:write"))):
    async with AsyncSessionLocal() as s:
        r=await s.get(LabResult,result_id)
        if not r: raise HTTPException(404,"Result not found")
        r.acknowledged_by=user["name"]; r.acknowledged_at=now(); await s.commit()
    await audit(user,"lab.critical_result_acknowledged","lab_result",result_id); return {"id":result_id,"acknowledged_by":user["name"]}

# Illustrative cross-reactivity hints only (warning-only, never a clearance). Hospital-approved databases remain authoritative.
_ALLERGY_CLASSES={"penicillin":["penicillin","amoxicillin","ampicillin","amoxiclav","co-amoxiclav","piperacillin","cloxacillin","flucloxacillin"],
 "sulfa":["sulfa","sulfamethoxazole","cotrimoxazole","co-trimoxazole","sulfasalazine"],"nsaid":["nsaid","ibuprofen","diclofenac","naproxen","aspirin","ketorolac"],
 "cephalosporin":["cephalosporin","cefixime","ceftriaxone","cefuroxime","cephalexin","cefazolin"],"macrolide":["macrolide","azithromycin","clarithromycin","erythromycin"]}
def _allergy_matches(allergies,med):
    med=(med or "").strip().lower(); out=[]
    if not med: return out
    for a in allergies:
        if not isinstance(a,str) or not a.strip(): continue
        al=a.strip().lower()
        if al==med or al in med or med in al: out.append(a); continue
        for cls,members in _ALLERGY_CLASSES.items():
            if (al in members or cls in al) and any(m in med for m in members): out.append(f"{a} (possible {cls}-class cross-reactivity)"); break
    return list(dict.fromkeys(out))

@router.post("/prescriptions")
async def prescription(body:PrescriptionCreate,user=Depends(require("prescriptions:write"))):
    allergy_warnings=[]
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile,body.patient_id)
        if not patient: raise HTTPException(404,"Patient not found")
        allergy_list=load(patient.allergies,[])
        med=body.medication.strip().lower()
        if not med: raise HTTPException(400,"Medication name is required")
        allergy_warnings=_allergy_matches(allergy_list,med)
        p=Prescription(**{**body.model_dump(),"prescribed_by":user["name"],"status":"draft","allergy_warnings":dump(allergy_warnings)}); s.add(p); await s.commit(); await s.refresh(p); out=serialize(p,"id patient_id medication strength dose route frequency duration quantity instructions prescribed_by status reviewed_by reviewed_at created_at allergy_warnings pharmacist_reviewed_by pharmacist_reviewed_at pharmacist_note dispensed_by dispensed_at".split())
    await audit(user,"prescription.draft_created","prescription",p.id,{"allergy_warning_count":len(allergy_warnings)})
    return {**out,"allergy_warnings":allergy_warnings,"requires_clinician_review":True if allergy_warnings else False,"notice":"Draft only. Validate allergies and interactions against approved clinical databases before prescribing."}
@router.get("/prescriptions")
async def prescriptions(user=Depends(require("prescriptions:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(Prescription).order_by(Prescription.created_at.desc()).limit(300))).scalars().all(); return [serialize(x,"id patient_id medication strength dose route frequency duration quantity instructions prescribed_by status reviewed_by reviewed_at created_at allergy_warnings pharmacist_reviewed_by pharmacist_reviewed_at pharmacist_note dispensed_by dispensed_at".split()) for x in rows]
@router.post("/prescriptions/{rx_id}/review")
async def review_rx(rx_id:str,body:ReviewBody,user=Depends(current_user)):
    if user["role"] not in {"doctor","admin"}: raise HTTPException(403,"Only an authorized prescriber can review a prescription")
    async with AsyncSessionLocal() as s:
        p=await s.get(Prescription,rx_id)
        if not p: raise HTTPException(404,"Prescription not found")
        if p.status!="draft": raise HTTPException(409,f"Prescription is already {p.status}")
        p.status="reviewed"; p.reviewed_by=user["name"]; p.reviewed_at=now(); await s.commit()
    await audit(user,"prescription.reviewed","prescription",rx_id); return {"id":rx_id,"status":"reviewed"}
def expiry_status(date_str):
    """expired | expiring_soon | ok | unknown, using the configured warning window (default 90 days)."""
    from datetime import date, timedelta
    try: d=date.fromisoformat((date_str or "")[:10])
    except ValueError: return "unknown"
    today=date.today()
    if d<today: return "expired"
    return "expiring_soon" if d<=today+timedelta(days=int(os.getenv("INVENTORY_EXPIRY_WARNING_DAYS","90"))) else "ok"

@router.get("/inventory")
async def inventory(user=Depends(require("inventory:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(MedicationStock).order_by(MedicationStock.name))).scalars().all()
        return [serialize(x,"id name strength batch_number quantity reorder_level expiry_date location updated_at".split())|{"low_stock":(x.quantity or 0)<=(x.reorder_level or 0),"expiry_status":expiry_status(x.expiry_date)} for x in rows]
@router.patch("/inventory/{item_id}")
async def stock_update(item_id:str,body:StockUpdateBody,user=Depends(require("inventory:write"))):
    async with AsyncSessionLocal() as s:
        x=await s.get(MedicationStock,item_id)
        if not x: raise HTTPException(404,"Stock item not found")
        x.quantity=body.quantity
        if body.reorder_level is not None:x.reorder_level=body.reorder_level
        if body.expiry_date is not None:x.expiry_date=body.expiry_date
        x.updated_at=now(); await s.commit()
    await audit(user,"inventory.updated","medication_stock",item_id,{"quantity":body.quantity}); return {"id":item_id,"quantity":body.quantity}

@router.get("/beds")
async def beds(user=Depends(require("beds:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(Bed).order_by(Bed.ward,Bed.bed_number))).scalars().all(); return [serialize(x,"id bed_number ward bed_type status patient_id admission_id cleaning_started_at updated_at".split()) for x in rows]
@router.post("/admissions")
async def admission(body:AdmissionCreate,user=Depends(require("admissions:write"))):
    async with AsyncSessionLocal() as s:
        patient=await s.get(PatientProfile,body.patient_id)
        if not patient: raise HTTPException(404,"Patient not found — select a registered patient MRN")
        if (await s.execute(select(Admission.id).where(Admission.patient_id==patient.id,Admission.status.in_(["requested","admitted"])).limit(1))).first(): raise HTTPException(409,"This patient already has an active admission")
        linked_name=f"{patient.first_name} {patient.last_name}".strip()
        a=Admission(**{**body.model_dump(),"patient_name":linked_name,"requested_by":user["name"]}); s.add(a); await s.commit(); await s.refresh(a); out=serialize(a,"id patient_id patient_name ward bed_id requested_by status admitted_at discharged_at discharge_summary created_at".split())
    await audit(user,"admission.requested","admission",a.id); return out
@router.get("/admissions")
async def admissions(user=Depends(require("beds:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(Admission).order_by(Admission.created_at.desc()).limit(200))).scalars().all(); return [serialize(x,"id patient_id patient_name ward bed_id requested_by status admitted_at discharged_at discharge_summary created_at".split()) for x in rows]
@router.post("/admissions/{admission_id}/assign-bed")
async def assign_bed(admission_id:str,body:BedAssignBody,user=Depends(require("admissions:write"))):
    async with AsyncSessionLocal() as s:
        a=await s.get(Admission,admission_id); b=await s.get(Bed,body.bed_id)
        if not a or not b: raise HTTPException(404,"Admission or bed not found")
        if b.status!="available": raise HTTPException(409,"Bed is not available")
        if b.ward!=a.ward: raise HTTPException(409,"Bed does not belong to the requested ward")
        b.status="occupied"; b.patient_id=a.patient_id; b.admission_id=a.id; b.updated_at=now(); a.bed_id=b.id; a.status="admitted"; a.admitted_at=now(); await s.commit()
    await audit(user,"admission.bed_assigned","admission",admission_id,{"bed_id":body.bed_id}); return {"admission_id":admission_id,"bed_id":body.bed_id,"status":"admitted"}
@router.post("/admissions/{admission_id}/discharge")
async def discharge_patient(admission_id:str,body:dict,user=Depends(current_user)):
    if user["role"] not in {"doctor","admin"}: raise HTTPException(403,"Only an authorized clinician can complete discharge")
    async with AsyncSessionLocal() as s:
        a=await s.get(Admission,admission_id)
        if not a: raise HTTPException(404,"Admission not found")
        if a.status!="admitted": raise HTTPException(409,"Only admitted patients can be discharged")
        a.status="discharged"; a.discharged_at=now(); a.discharge_summary=body.get("discharge_summary","")
        if a.bed_id:
            b=await s.get(Bed,a.bed_id)
            if b: b.status="cleaning"; b.cleaning_started_at=now(); b.updated_at=now()
        await s.commit()
    await audit(user,"admission.discharged","admission",admission_id)
    return {"id":admission_id,"status":"discharged","discharged_at":a.discharged_at,"bed_status":"cleaning" if a.bed_id else None}

@router.post("/beds/{bed_id}/cleaning")
async def bed_cleaning(bed_id:str,body:StatusBody,user=Depends(require("admissions:write"))):
    if body.status not in {"cleaning","available"}: raise HTTPException(400,"Status must be cleaning or available")
    async with AsyncSessionLocal() as s:
        b=await s.get(Bed,bed_id)
        if not b: raise HTTPException(404,"Bed not found")
        if b.status=="occupied" and body.status=="available": raise HTTPException(409,"An occupied bed must be discharged and cleaned before it can become available")
        b.status=body.status; b.updated_at=now()
        if body.status=="available": b.patient_id=None; b.admission_id=None; b.cleaning_started_at=None
        else:b.cleaning_started_at=now()
        await s.commit()
    await audit(user,"bed.status_changed","bed",bed_id,{"status":body.status}); return {"id":bed_id,"status":body.status}

@router.post("/vitals")
async def record_vitals(body:VitalsCreate,user=Depends(require("vitals:write"))):
    if (body.source or "").lower().startswith("device"): raise HTTPException(400,"Source 'device:*' is reserved for authenticated device ingest")
    flags=vital_flags(body.model_dump())  # illustrative configurable rules; replace with hospital-approved protocols
    level="critical" if flags else "none"
    async with AsyncSessionLocal() as s:
        if not await s.get(PatientProfile,body.patient_id): raise HTTPException(404,"Patient not found")
        v=VitalObservation(**{**body.model_dump(),"recorded_by":user["name"]},alert_level=level,alert_flags=dump(flags)); s.add(v)
        if flags:
            s.add(NotificationRow(id=uid("NTF"),workflow_id=None,recipient="authorized clinical team",channel="internal",message=f"Configured vital-sign alert for patient {body.patient_id}; human review required.",status="pending_acknowledgement",sent_at=now()))
        await s.commit(); await s.refresh(v); out=serialize(v,"id patient_id source heart_rate systolic_bp diastolic_bp spo2 temperature respiratory_rate glucose notes recorded_by recorded_at alert_level alert_flags acknowledged_by acknowledged_at".split())
    await ws_manager.emit_monitor("vitals_recorded",out)
    await audit(user,"vitals.recorded","vital_observation",v.id,{"alert_level":level,"flags":flags}); return {**out,"human_review_required":bool(flags),"notice":"Illustrative thresholds only. Confirm against approved hospital protocols and device validation."}
@router.get("/vitals/{patient_id}")
async def patient_vitals(patient_id:str,user=Depends(require("vitals:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(VitalObservation).where(VitalObservation.patient_id==patient_id).order_by(VitalObservation.recorded_at.desc()).limit(100))).scalars().all(); return [serialize(x,"id patient_id source heart_rate systolic_bp diastolic_bp spo2 temperature respiratory_rate glucose notes recorded_by recorded_at alert_level alert_flags acknowledged_by acknowledged_at".split()) for x in rows]

@router.post("/vitals/{observation_id}/acknowledge")
async def acknowledge_vital(observation_id:str,user=Depends(require("vitals:write"))):
    async with AsyncSessionLocal() as s:
        v=await s.get(VitalObservation,observation_id)
        if not v: raise HTTPException(404,"Vital observation not found")
        v.acknowledged_by=user["name"]; v.acknowledged_at=now(); await s.commit()
    await audit(user,"vitals.alert_acknowledged","vital_observation",observation_id)
    return {"id":observation_id,"acknowledged_by":user["name"],"acknowledged_at":v.acknowledged_at}

@router.post("/attachments")
async def upload_attachment(patient_id:str,category:str="clinical_document",file:UploadFile=File(...),user=Depends(require("attachments:write"))):
    allowed={"application/pdf":".pdf","image/png":".png","image/jpeg":".jpg"}
    if file.content_type not in allowed: raise HTTPException(415,"Only PDF, PNG, and JPEG files are accepted")
    data=await file.read(10*1024*1024+1)
    if len(data)>10*1024*1024: raise HTTPException(413,"File exceeds 10 MB")
    magic={"application/pdf":(b"%PDF-",),"image/png":(b"\x89PNG\r\n\x1a\n",),"image/jpeg":(b"\xff\xd8\xff",)}
    if not data.startswith(magic[file.content_type]): raise HTTPException(415,"File content does not match its declared type")
    async with AsyncSessionLocal() as s:
        if not await s.get(PatientProfile,patient_id): raise HTTPException(404,"Patient not found")
    encryption_enabled=bool(os.getenv("MEDIFLOW_UPLOAD_ENCRYPTION_KEY"))
    safe_name=uuid.uuid4().hex+(".enc" if encryption_enabled else allowed[file.content_type]); path=os.path.join(UPLOAD_DIR,safe_name)
    stored_data=_upload_encrypt(data)
    with open(path,"wb") as f:f.write(stored_data)
    async with AsyncSessionLocal() as s:
        record=PatientAttachment(patient_id=patient_id,category=category,original_name=file.filename or "uploaded-file",stored_name=safe_name,content_type=file.content_type,size_bytes=len(data),uploaded_by=user["email"])
        s.add(record); await s.commit(); await s.refresh(record)
    await audit(user,"attachment.uploaded","patient_attachment",record.id,{"patient_id":patient_id,"category":category,"original_name":file.filename,"content_type":file.content_type,"size":len(data)})
    return {"id":record.id,"patient_id":patient_id,"category":category,"file_name":record.original_name,"content_type":record.content_type,"size":record.size_bytes,"storage":"local-private-upload-directory","message":"Attachment stored locally. Configure private object storage, malware scanning, retention, and access controls before production."}

@router.get("/patients/{patient_id}/attachments")
async def patient_attachments(patient_id:str,user=Depends(require("patients:read"))):
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(PatientAttachment).where(PatientAttachment.patient_id==patient_id).order_by(PatientAttachment.created_at.desc()))).scalars().all()
        return [serialize(x,"id patient_id category original_name content_type size_bytes uploaded_by created_at".split()) for x in rows]

@router.get("/attachments/{attachment_id}/download")
async def download_attachment(attachment_id:str,user=Depends(require("attachments:read"))):
    async with AsyncSessionLocal() as s:
        record=await s.get(PatientAttachment,attachment_id)
        if not record: raise HTTPException(404,"Attachment not found")
        stored_name=record.stored_name; original_name=record.original_name; content_type=record.content_type
    path=os.path.join(UPLOAD_DIR,stored_name)
    if not os.path.isfile(path): raise HTTPException(404,"Attachment file is missing from storage")
    await audit(user,"attachment.downloaded","patient_attachment",attachment_id)
    if stored_name.endswith(".enc"):
        with open(path,"rb") as f: payload=_upload_decrypt(f.read())
        return Response(content=payload,media_type=content_type,headers={"Content-Disposition":f'attachment; filename="{original_name}"'})
    return FileResponse(path,media_type=content_type,filename=original_name)

@router.get("/operations/copilot")
async def operations_copilot(question:Optional[str]=None,user=Depends(require("ops:read"))):
    async with AsyncSessionLocal() as s:
        metrics={"registered_patients":await s.scalar(select(func.count()).select_from(PatientProfile)),"waiting_patients":await s.scalar(select(func.count()).select_from(QueueTicket).where(QueueTicket.status=="waiting")),"active_triage_escalations":await s.scalar(select(func.count()).select_from(TriageCase).where(TriageCase.escalation_status=="awaiting_human_acknowledgement")),"pending_lab_orders":await s.scalar(select(func.count()).select_from(LabOrder).where(LabOrder.status!="resulted")),"available_beds":await s.scalar(select(func.count()).select_from(Bed).where(Bed.status=="available")),"occupied_beds":await s.scalar(select(func.count()).select_from(Bed).where(Bed.status=="occupied")),"low_stock_items":await s.scalar(select(func.count()).select_from(MedicationStock).where(MedicationStock.quantity<=MedicationStock.reorder_level)),"unacknowledged_critical_vitals":await s.scalar(select(func.count()).select_from(VitalObservation).where(VitalObservation.alert_level=="critical",VitalObservation.acknowledged_at==None))}
        insights=[{"severity":"urgent","message":f"{metrics['active_triage_escalations']} triage escalations require human acknowledgement."} for _ in [0] if metrics['active_triage_escalations']>0]+[{"severity":"warning","message":f"{metrics['pending_lab_orders']} lab orders are not yet resulted."} for _ in [0] if metrics['pending_lab_orders']>0]+[{"severity":"warning","message":f"{metrics['low_stock_items']} medication items are at or below reorder level."} for _ in [0] if metrics['low_stock_items']>0]
        q=(question or "").lower(); answer="Here is the current authorized operational snapshot."
        if any(k in q for k in ["waiting","queue","opd"]): answer=f"There are {metrics['waiting_patients']} patients currently waiting in the OPD queue."
        elif any(k in q for k in ["bed","icu","admission"]): answer=f"There are {metrics['available_beds']} available beds and {metrics['occupied_beds']} occupied beds."
        elif any(k in q for k in ["lab","test","report"]): answer=f"There are {metrics['pending_lab_orders']} lab orders that have not yet been resulted."
        elif any(k in q for k in ["triage","emergency","alert"]): answer=f"There are {metrics['active_triage_escalations']} triage escalations awaiting acknowledgement and {metrics['unacknowledged_critical_vitals']} unacknowledged critical vital alerts."
        elif any(k in q for k in ["stock","medicine","medication","pharmacy"]): answer=f"There are {metrics['low_stock_items']} medication stock items at or below their reorder level."
        answer_source="rule-based"
        if q.strip():
            phrased=await llm_text(f"Question: {question}\nFacts (JSON): {json.dumps(metrics)}\nAnswer in two sentences using only these facts.","You phrase hospital operations statistics. Use only numbers present in the facts. Never give patient-specific or clinical advice.",150)
            if phrased and grounded(phrased,json.dumps(metrics)+" "+question+" "+answer): answer=phrased.strip(); answer_source="ollama (grounded to metrics)"
        return {"generated_at":now(),"scope":"aggregated operational metrics only","question":question,"answer_source":answer_source,"answer":answer,"metrics":metrics,"insights":insights,"disclaimer":"Operational summaries only; no patient-specific data or clinical recommendations are generated."}
@router.get("/audit")
async def audit_events(limit:int=100,user=Depends(current_user)):
    if user["role"]!="admin": raise HTTPException(403,"Administrator access required")
    async with AsyncSessionLocal() as s:
        rows=(await s.execute(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(min(limit,500)))).scalars().all(); return [serialize(x,"id actor role action resource_type resource_id created_at".split())|{"details":load(x.details,{})} for x in rows]
