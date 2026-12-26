"""AI-assisted drafting for MediFlow v3.3.

Principles (see docs/CLINICAL_SAFETY.md):
  * every output is a DRAFT for a licensed human; nothing is filed, signed, prescribed or sent automatically;
  * facts come from stored records or from the clinician's own text; nothing is diagnosed or recommended;
  * an optional local LLM (Ollama) may only re-organise/re-phrase and is rejected if it adds numbers or unseen words;
  * the API always states which source produced the draft ("rule-based" or "ollama (grounded)").
"""
import json
from datetime import date, datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from db.store import AsyncSessionLocal
from db.clinical import (PatientProfile, TriageCase, ClinicalNote, LabOrder, LabResult, Prescription, Bed, Admission, VitalObservation, BedTransfer, Appointment, load)
from routers.hospital import require, audit, ROLE_PERMISSIONS
from services import soap, triage_rules
from services.llm_guard import llm_json, llm_text, grounded

router = APIRouter(prefix="/api/v1", tags=["AI Assist (drafts only)"])
SECTION_PLACEHOLDER = "Not provided — clinician review required"

def _can(user, perm):
    perms = ROLE_PERMISSIONS.get(user["role"], set()); return "*" in perms or perm in perms

def _age(dob):
    try:
        d = date.fromisoformat((dob or "")[:10]); t = date.today(); return t.year - d.year - ((t.month, t.day) < (d.month, d.day))
    except ValueError: return None

def _name(p): return f"{p.first_name} {p.last_name}".strip()

# ------------------------------------------------------------------ SOAP drafting
class DraftBody(BaseModel):
    text: str = Field(min_length=3, max_length=8000)

@router.post("/ai/documentation/draft")
async def documentation_draft(body: DraftBody, user=Depends(require("notes:write"))):
    raw = body.text.strip()
    sections, how = soap.structure(raw)
    source, check = "rule-based", "not applicable"
    llm = await llm_json(f"Clinician's note:\n{raw}\n\nReturn JSON with keys subjective, objective, assessment, plan. Move the clinician's own statements into the right section. "
                         "Do not add, infer or correct any fact, number, diagnosis or treatment. Use an empty string when a section has nothing.",
                         "You only re-organise clinician-written text into SOAP sections. You never add content.", 700)
    if llm and all(isinstance(llm.get(k, ""), str) for k in ("subjective", "objective", "assessment", "plan")):
        joined = " ".join(llm.get(k, "") for k in ("subjective", "objective", "assessment", "plan"))
        if grounded(joined, raw):
            sections = {k: (llm.get(k, "").strip() or SECTION_PLACEHOLDER) for k in ("subjective", "objective", "assessment", "plan")}
            source, check = "ollama (grounded to your text)", "passed"
        else: check = "LLM output rejected: it contained content not in your text"
    await audit(user, "ai.documentation_draft", "clinical_note", None, {"source": source, "characters": len(raw)})
    return {"draft": sections, "source": source, "sections_detected": how, "grounding_check": check, "requires_clinician_review": True,
            "notice": "Draft formatting only. Your own wording was sorted into SOAP sections; no diagnosis, treatment or clinical fact was added. Review, edit and sign as an authorised clinician before filing."}

# ------------------------------------------------------------------ patient summary
@router.get("/ai/patients/{patient_id}/summary")
async def patient_summary(patient_id: str, user=Depends(require("patients:read"))):
    sections, lines = {}, []
    async with AsyncSessionLocal() as s:
        p = await s.get(PatientProfile, patient_id)
        if not p: raise HTTPException(404, "Patient not found")
        age = _age(p.dob)
        sections["identity"] = {"mrn": p.mrn, "name": _name(p), "age_years": age, "sex": p.sex, "blood_group": p.blood_group}
        lines.append(f"{_name(p)} ({p.mrn}), {age if age is not None else 'age not recorded'} years, {p.sex or 'sex not recorded'}, blood group {p.blood_group or 'not recorded'}.")
        allergies, chronic, hist = load(p.allergies, []), load(p.chronic_conditions, []), load(p.medical_history, [])
        sections["allergies"] = allergies; sections["chronic_conditions"] = chronic; sections["medical_history"] = hist
        lines.append("Allergies: " + (", ".join(map(str, allergies)) if allergies else "none recorded (absence of a record is not confirmation of no allergy)") + ".")
        if chronic: lines.append("Chronic conditions on record: " + ", ".join(map(str, chronic)) + ".")
        if hist: lines.append("History on record: " + ", ".join(map(str, hist)) + ".")
        if _can(user, "prescriptions:read"):
            rx = (await s.execute(select(Prescription).where(Prescription.patient_id == p.id, Prescription.status != "cancelled").order_by(Prescription.created_at.desc()).limit(8))).scalars().all()
            sections["recent_prescriptions"] = [{"medication": r.medication, "strength": r.strength, "frequency": r.frequency, "status": r.status} for r in rx]
            if rx: lines.append("Recent prescriptions: " + "; ".join(f"{r.medication} {r.strength or ''} {r.frequency or ''} ({r.status})".replace("  ", " ").strip() for r in rx) + ".")
        if _can(user, "vitals:read"):
            v = (await s.execute(select(VitalObservation).where(VitalObservation.patient_id == p.id).order_by(VitalObservation.recorded_at.desc()).limit(1))).scalar_one_or_none()
            if v:
                sections["latest_vitals"] = {"recorded_at": v.recorded_at, "source": v.source, "heart_rate": v.heart_rate, "systolic_bp": v.systolic_bp, "diastolic_bp": v.diastolic_bp, "spo2": v.spo2, "temperature": v.temperature, "respiratory_rate": v.respiratory_rate, "alert_level": v.alert_level}
                bits = [f"HR {v.heart_rate:g}" if v.heart_rate is not None else "", f"BP {v.systolic_bp:g}/{v.diastolic_bp:g}" if v.systolic_bp is not None and v.diastolic_bp is not None else "",
                        f"SpO2 {v.spo2:g}%" if v.spo2 is not None else "", f"temp {v.temperature:g}" if v.temperature is not None else "", f"RR {v.respiratory_rate:g}" if v.respiratory_rate is not None else ""]
                lines.append(f"Latest recorded vitals ({v.recorded_at}, {v.source}): " + ", ".join(b for b in bits if b) + (". A configured alert was raised." if v.alert_level == "critical" else "."))
        if _can(user, "labs:read"):
            res = (await s.execute(select(LabResult, LabOrder).join(LabOrder, LabOrder.id == LabResult.order_id).where(LabResult.patient_id == p.id).order_by(LabResult.created_at.desc()).limit(6))).all()
            sections["recent_labs"] = [{"test": o.test_name, "value": r.result_value, "unit": r.unit, "flag": r.flag, "critical": r.critical, "reported_at": r.created_at} for r, o in res]
            if res: lines.append("Recent results: " + "; ".join(f"{o.test_name} {r.result_value} {r.unit or ''} ({r.flag}{', critical' if r.critical else ''})".replace("  ", " ") for r, o in res) + ".")
            pend = (await s.execute(select(LabOrder).where(LabOrder.patient_id == p.id, LabOrder.status != "resulted"))).scalars().all()
            if pend: lines.append("Awaiting result: " + ", ".join(o.test_name for o in pend) + ".")
        if _can(user, "triage:read"):
            tr = (await s.execute(select(TriageCase).where(TriageCase.patient_id == p.id).order_by(TriageCase.created_at.desc()).limit(1))).scalar_one_or_none()
            if tr: sections["latest_triage"] = {"acuity": tr.acuity, "escalation_status": tr.escalation_status, "created_at": tr.created_at}; lines.append(f"Latest triage ({tr.created_at}): {tr.acuity.replace('_', ' ')}, escalation status {tr.escalation_status.replace('_', ' ')}.")
        if _can(user, "beds:read"):
            ad = (await s.execute(select(Admission).where(Admission.patient_id == p.id, Admission.status.in_(["requested", "admitted"])).limit(1))).scalar_one_or_none()
            if ad:
                bed = await s.get(Bed, ad.bed_id) if ad.bed_id else None
                sections["current_admission"] = {"status": ad.status, "ward": ad.ward, "bed": bed.bed_number if bed else None, "admitted_at": ad.admitted_at}
                lines.append(f"Admission {ad.status} in {ad.ward}" + (f", bed {bed.bed_number}" if bed else "") + ".")
        if _can(user, "appointments:read"):
            ap = (await s.execute(select(Appointment).where(Appointment.patient_id == p.id, Appointment.status == "scheduled", Appointment.scheduled_at >= datetime.now().strftime("%Y-%m-%dT%H:%M")).order_by(Appointment.scheduled_at).limit(3))).scalars().all()
            sections["upcoming_appointments"] = [{"scheduled_at": a.scheduled_at, "doctor": a.doctor_name, "department": a.department} for a in ap]
            if ap: lines.append("Upcoming appointments: " + "; ".join(f"{a.scheduled_at.replace('T', ' ')} with {a.doctor_name or a.department}" for a in ap) + ".")
        if _can(user, "notes:write"):
            n = (await s.execute(select(ClinicalNote).where(ClinicalNote.patient_id == p.id, ClinicalNote.status == "signed").order_by(ClinicalNote.created_at.desc()).limit(1))).scalar_one_or_none()
            if n: sections["last_signed_note"] = {"signed_by": n.signed_by, "signed_at": n.signed_at, "assessment": n.assessment, "plan": n.plan}; lines.append(f"Last signed note by {n.signed_by} on {n.signed_at}.")
    text = "\n".join("• " + l for l in lines); narrative, nsrc = None, "not generated"
    out = await llm_text("Rewrite these record facts as one short readable paragraph. Use only these facts:\n" + text, "You rephrase patient record facts. Never add, infer or interpret anything.", 300)
    if out and grounded(out, text): narrative, nsrc = out.strip(), "ollama (grounded to the record facts)"
    await audit(user, "ai.patient_summary", "patient", patient_id, {"sections": list(sections)})
    return {"patient_id": patient_id, "sections": sections, "summary_text": text, "narrative": narrative, "narrative_source": nsrc,
            "source": "compiled from stored records", "notice": "Record compilation for orientation. It is not a clinical interpretation, risk score or recommendation; verify against the source records. Sections you are not authorised to see are omitted."}

# ------------------------------------------------------------------ discharge summary draft
@router.post("/ai/admissions/{admission_id}/discharge-summary-draft")
async def discharge_summary_draft(admission_id: str, user=Depends(require("notes:write"))):
    async with AsyncSessionLocal() as s:
        a = await s.get(Admission, admission_id)
        if not a: raise HTTPException(404, "Admission not found")
        if a.status not in {"admitted", "discharged"}: raise HTTPException(409, "A discharge summary can only be drafted for an admitted or discharged patient")
        p = await s.get(PatientProfile, a.patient_id); start = a.admitted_at or a.created_at; end = a.discharged_at or "9999"
        notes = (await s.execute(select(ClinicalNote).where(ClinicalNote.patient_id == a.patient_id, ClinicalNote.status == "signed", ClinicalNote.created_at >= start, ClinicalNote.created_at <= end).order_by(ClinicalNote.created_at))).scalars().all()
        labs = (await s.execute(select(LabResult, LabOrder).join(LabOrder, LabOrder.id == LabResult.order_id).where(LabResult.patient_id == a.patient_id, LabResult.created_at >= start, LabResult.created_at <= end).order_by(LabResult.created_at))).all()
        rx = (await s.execute(select(Prescription).where(Prescription.patient_id == a.patient_id, Prescription.created_at >= start, Prescription.created_at <= end, Prescription.status != "cancelled"))).scalars().all()
        vit = (await s.execute(select(VitalObservation).where(VitalObservation.patient_id == a.patient_id, VitalObservation.recorded_at >= start, VitalObservation.recorded_at <= end))).scalars().all()
        beds = {b.id: b.bed_number for b in (await s.execute(select(Bed))).scalars().all()}
        trs = (await s.execute(select(BedTransfer).where(BedTransfer.admission_id == a.id).order_by(BedTransfer.transferred_at))).scalars().all()
    def rng(attr, label, unit=""):
        vals = [getattr(v, attr) for v in vit if getattr(v, attr) is not None]
        return f"{label} {min(vals):g}–{max(vals):g}{unit}" if vals else ""
    ranges = [x for x in (rng("heart_rate", "HR"), rng("systolic_bp", "systolic BP"), rng("spo2", "SpO2", "%"), rng("temperature", "temp"), rng("respiratory_rate", "RR")) if x]
    sec = {
        "patient": f"{_name(p)} ({p.mrn}), {_age(p.dob) if _age(p.dob) is not None else 'age not recorded'} years, {p.sex or 'sex not recorded'}",
        "admission": f"{a.ward}, admitted {a.admitted_at or 'date not recorded'}" + (f", discharged {a.discharged_at}" if a.discharged_at else ", not yet discharged") + (f", current/last bed {beds.get(a.bed_id)}" if a.bed_id else ""),
        "bed_movements": [f"{t.transferred_at}: {t.from_ward} → {t.to_ward} ({t.reason})" for t in trs],
        "allergies": load(p.allergies, []) or "None recorded",
        "recorded_diagnoses": load(p.diagnoses, []) or "None recorded",
        "clinical_course_from_signed_notes": [{"by": n.signed_by, "at": n.signed_at, "assessment": n.assessment, "plan": n.plan} for n in notes] or "No signed notes during this stay",
        "investigations": [f"{o.test_name}: {r.result_value} {r.unit or ''} ({r.flag}{', critical' if r.critical else ''})".replace("  ", " ") for r, o in labs] or "No results recorded during this stay",
        "medications_prescribed_during_stay": [f"{r.medication} {r.strength or ''} {r.dose or ''} {r.frequency or ''} ({r.status})".replace("  ", " ").strip() for r in rx] or "None recorded",
        "vital_sign_ranges_during_stay": ", ".join(ranges) or "No observations recorded",
        "to_be_completed_by_clinician": {"condition_at_discharge": SECTION_PLACEHOLDER, "discharge_medications_and_instructions": SECTION_PLACEHOLDER, "follow_up_plan": SECTION_PLACEHOLDER}}
    def flat(v): return v if isinstance(v, str) else "; ".join(map(str, v)) if isinstance(v, list) else str(v)
    text = "DISCHARGE SUMMARY — DRAFT\n" + "\n".join(f"{k.replace('_', ' ').title()}: " + (flat(v) if k != "clinical_course_from_signed_notes" or isinstance(v, str) else " | ".join(f"{x['at']} {x['by']}: assessment {x['assessment'] or '-'}; plan {x['plan'] or '-'}" for x in v)) for k, v in sec.items() if k != "to_be_completed_by_clinician")
    text += "\n\nTo be completed by the discharging clinician:\n- Condition at discharge: \n- Discharge medications and instructions: \n- Follow-up plan: "
    await audit(user, "ai.discharge_summary_draft", "admission", admission_id)
    return {"admission_id": admission_id, "sections": sec, "draft_text": text, "source": "compiled from stored records", "requires_clinician_completion": True,
            "notice": "Draft assembled from signed notes, results, prescriptions and observations recorded during the stay. Condition at discharge, discharge medications and follow-up must be written by the discharging clinician; nothing here authorises discharge."}

# ------------------------------------------------------------------ follow-up message draft
class FollowUpBody(BaseModel):
    plan_text: str = Field(min_length=3, max_length=1500); follow_up_date: Optional[str] = None

@router.post("/ai/patients/{patient_id}/follow-up-draft")
async def follow_up_draft(patient_id: str, body: FollowUpBody, user=Depends(require("notes:write"))):
    async with AsyncSessionLocal() as s:
        p = await s.get(PatientProfile, patient_id)
        if not p: raise HTTPException(404, "Patient not found")
        nxt = (await s.execute(select(Appointment).where(Appointment.patient_id == p.id, Appointment.status == "scheduled", Appointment.scheduled_at >= datetime.now().strftime("%Y-%m-%dT%H:%M")).order_by(Appointment.scheduled_at).limit(1))).scalar_one_or_none()
    plan = body.plan_text.strip(); simple = await llm_text(f"Rewrite in plain, kind language for a patient. Keep every instruction, number and drug name exactly:\n{plan}", "You simplify wording only. Never add advice.", 250)
    if simple and grounded(simple, plan): plan, src = simple.strip(), "ollama (grounded to clinician text)"
    else: src = "rule-based"
    when = body.follow_up_date or (nxt.scheduled_at.replace("T", " at ") if nxt else None)
    msg = f"Hello {p.first_name},\n\nYour care team asked us to share the following with you:\n{plan}\n" + (f"\nYour follow-up: {when}.\n" if when else "") + \
          "\nIf you feel worse, or have chest pain, trouble breathing or any emergency, please go to the nearest emergency department or call your local emergency number immediately.\n\n— MediFlow care team"
    consents = load(p.consents, {}); consent = bool(consents.get("sms") or consents.get("whatsapp") or consents.get("contact"))
    await audit(user, "ai.follow_up_draft", "patient", patient_id, {"source": src})
    return {"patient_id": patient_id, "message": msg, "source": src, "not_sent": True, "requires_clinician_approval": True, "contact_consent_on_file": consent, "next_appointment": nxt.scheduled_at if nxt else None,
            "notice": "Draft only; nothing has been sent. A clinician must approve the wording, and messages can only go to patients with recorded contact consent through the approved-template channel."}

# ------------------------------------------------------------------ triage decision support (escalate-only)
class TriageSuggestBody(BaseModel):
    symptoms: list[str] = Field(default_factory=list); vitals: dict = Field(default_factory=dict); assigned_acuity: Optional[str] = None

@router.post("/triage/suggest")
async def triage_suggest(body: TriageSuggestBody, user=Depends(require("triage:read"))):
    r = triage_rules.suggestion(body.symptoms, body.vitals, body.assigned_acuity)
    await audit(user, "ai.triage_suggestion", "triage", None, {"suggested": r["suggested_acuity"], "signals": r["signal_count"]}); return r
