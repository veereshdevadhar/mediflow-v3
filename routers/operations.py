"""MediFlow v3.3 operations: appointments, bed transfers, medication lookup, inventory, pharmacist verification/dispensing."""
from datetime import datetime, date, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from db.store import AsyncSessionLocal
from db.clinical import (PatientProfile, QueueTicket, Prescription, MedicationStock, Bed, Admission, BedTransfer,
                         HospitalUser, Appointment, now, uid)
from routers.hospital import require, current_user, audit, serialize, expiry_status

router = APIRouter(prefix="/api/v1", tags=["Operations"])
APPT_FIELDS = "id patient_id patient_name doctor_id doctor_name department scheduled_at duration_minutes reason status reschedule_count previous_scheduled_at cancel_reason queue_ticket_id created_by created_at updated_at".split()
ACTIVE = ["scheduled", "checked_in"]

def _parse_slot(value: str) -> datetime:
    try: dt = datetime.fromisoformat((value or "").strip())
    except ValueError: raise HTTPException(400, "scheduled_at must look like 2026-11-20T10:30")
    return dt.replace(second=0, microsecond=0, tzinfo=None)

def _fmt(dt: datetime) -> str: return dt.strftime("%Y-%m-%dT%H:%M")

async def _conflict(s, doctor_id, start, minutes, ignore_id=None):
    if not doctor_id: return None
    rows = (await s.execute(select(Appointment).where(Appointment.doctor_id == doctor_id, Appointment.status.in_(ACTIVE),
            Appointment.scheduled_at >= _fmt(start - timedelta(hours=12)), Appointment.scheduled_at <= _fmt(start + timedelta(hours=12))))).scalars().all()
    end = start + timedelta(minutes=minutes)
    for r in rows:
        if r.id == ignore_id: continue
        o_start = datetime.fromisoformat(r.scheduled_at); o_end = o_start + timedelta(minutes=r.duration_minutes or 15)
        if start < o_end and o_start < end: return r
    return None

class AppointmentBody(BaseModel):
    patient_id: str; doctor_id: Optional[str] = None; department: str = "General Medicine"
    scheduled_at: str; duration_minutes: int = Field(default=15, ge=5, le=240); reason: str = Field(default="", max_length=500)

class RescheduleBody(BaseModel):
    scheduled_at: str; duration_minutes: Optional[int] = Field(default=None, ge=5, le=240)

class CancelBody(BaseModel):
    reason: str = Field(min_length=3, max_length=300); no_show: bool = False

@router.get("/appointments/doctors")
async def appointment_doctors(user=Depends(require("appointments:read"))):
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(HospitalUser).where(HospitalUser.role == "doctor", HospitalUser.active == True).order_by(HospitalUser.name))).scalars().all()
        return [{"id": r.id, "name": r.name} for r in rows]

@router.post("/appointments")
async def create_appointment(body: AppointmentBody, user=Depends(require("appointments:write"))):
    start = _parse_slot(body.scheduled_at)
    if start < datetime.now() - timedelta(minutes=5): raise HTTPException(400, "Appointments cannot be booked in the past")
    async with AsyncSessionLocal() as s:
        patient = await s.get(PatientProfile, body.patient_id)
        if not patient: raise HTTPException(404, "Patient not found — select a registered MRN")
        doctor = None
        if body.doctor_id:
            doctor = await s.get(HospitalUser, body.doctor_id)
            if not doctor or doctor.role != "doctor" or not doctor.active: raise HTTPException(404, "Doctor not found")
        clash = await _conflict(s, body.doctor_id, start, body.duration_minutes)
        if clash: raise HTTPException(409, f"{doctor.name} already has an appointment at {clash.scheduled_at.replace('T', ' ')}")
        same = (await s.execute(select(Appointment.id).where(Appointment.patient_id == patient.id, Appointment.status.in_(ACTIVE), Appointment.scheduled_at == _fmt(start)))).first()
        if same: raise HTTPException(409, "This patient already has an appointment at that time")
        a = Appointment(patient_id=patient.id, patient_name=f"{patient.first_name} {patient.last_name}".strip(), doctor_id=body.doctor_id, doctor_name=doctor.name if doctor else None,
                        department=body.department, scheduled_at=_fmt(start), duration_minutes=body.duration_minutes, reason=body.reason, created_by=user["name"])
        s.add(a); await s.commit(); await s.refresh(a); out = serialize(a, APPT_FIELDS)
    await audit(user, "appointment.created", "appointment", a.id, {"scheduled_at": a.scheduled_at}); return out

@router.get("/appointments")
async def list_appointments(day: Optional[str] = None, patient_id: Optional[str] = None, status: Optional[str] = None, doctor_id: Optional[str] = None,
                            user=Depends(require("appointments:read"))):
    async with AsyncSessionLocal() as s:
        q = select(Appointment)
        if day: q = q.where(Appointment.scheduled_at.like(day[:10] + "%"))
        if patient_id: q = q.where(Appointment.patient_id == patient_id)
        if status: q = q.where(Appointment.status == status)
        if doctor_id: q = q.where(Appointment.doctor_id == doctor_id)
        rows = (await s.execute(q.order_by(Appointment.scheduled_at).limit(500))).scalars().all()
        return [serialize(r, APPT_FIELDS) for r in rows]

@router.post("/appointments/{appointment_id}/reschedule")
async def reschedule_appointment(appointment_id: str, body: RescheduleBody, user=Depends(require("appointments:write"))):
    start = _parse_slot(body.scheduled_at)
    if start < datetime.now() - timedelta(minutes=5): raise HTTPException(400, "Appointments cannot be moved into the past")
    async with AsyncSessionLocal() as s:
        a = await s.get(Appointment, appointment_id)
        if not a: raise HTTPException(404, "Appointment not found")
        if a.status != "scheduled": raise HTTPException(409, f"Only scheduled appointments can be rescheduled (this one is {a.status})")
        minutes = body.duration_minutes or a.duration_minutes or 15
        clash = await _conflict(s, a.doctor_id, start, minutes, ignore_id=a.id)
        if clash: raise HTTPException(409, f"{a.doctor_name} already has an appointment at {clash.scheduled_at.replace('T', ' ')}")
        a.previous_scheduled_at = a.scheduled_at; a.scheduled_at = _fmt(start); a.duration_minutes = minutes
        a.reschedule_count = (a.reschedule_count or 0) + 1; a.updated_at = now(); await s.commit(); out = serialize(a, APPT_FIELDS)
    await audit(user, "appointment.rescheduled", "appointment", appointment_id, {"from": out["previous_scheduled_at"], "to": out["scheduled_at"]}); return out

@router.post("/appointments/{appointment_id}/cancel")
async def cancel_appointment(appointment_id: str, body: CancelBody, user=Depends(require("appointments:write"))):
    async with AsyncSessionLocal() as s:
        a = await s.get(Appointment, appointment_id)
        if not a: raise HTTPException(404, "Appointment not found")
        if a.status not in ACTIVE: raise HTTPException(409, f"Appointment is already {a.status}")
        a.status = "no_show" if body.no_show else "cancelled"; a.cancel_reason = body.reason; a.updated_at = now(); await s.commit(); out = serialize(a, APPT_FIELDS)
    await audit(user, "appointment." + out["status"], "appointment", appointment_id); return out

@router.post("/appointments/{appointment_id}/check-in")
async def checkin_appointment(appointment_id: str, user=Depends(require("appointments:write"))):
    async with AsyncSessionLocal() as s:
        a = await s.get(Appointment, appointment_id)
        if not a: raise HTTPException(404, "Appointment not found")
        if a.status != "scheduled": raise HTTPException(409, f"Only scheduled appointments can be checked in (this one is {a.status})")
        if a.scheduled_at[:10] != date.today().isoformat(): raise HTTPException(409, "Check-in is only available on the day of the appointment")
        latest = await s.scalar(select(func.max(QueueTicket.token)).where(QueueTicket.department == a.department))
        q = QueueTicket(patient_id=a.patient_id, patient_name=a.patient_name, doctor_id=a.doctor_id, department=a.department, token=(latest or 0) + 1, priority="routine", appointment_id=a.id)
        s.add(q); await s.flush(); a.status = "checked_in"; a.queue_ticket_id = q.id; a.updated_at = now(); await s.commit()
        out = {**serialize(a, APPT_FIELDS), "token": q.token}
    await audit(user, "appointment.checked_in", "appointment", appointment_id, {"queue_ticket_id": out["queue_ticket_id"]}); return out

# ---------------------------------------------------------------- bed transfer
class TransferBody(BaseModel):
    bed_id: str; reason: str = Field(min_length=3, max_length=300)

@router.post("/admissions/{admission_id}/transfer")
async def transfer_bed(admission_id: str, body: TransferBody, user=Depends(require("admissions:write"))):
    if user["role"] not in {"doctor", "nurse", "admin"}: raise HTTPException(403, "Only clinical staff can transfer an admitted patient")
    async with AsyncSessionLocal() as s:
        a = await s.get(Admission, admission_id)
        if not a: raise HTTPException(404, "Admission not found")
        if a.status != "admitted" or not a.bed_id: raise HTTPException(409, "Only admitted patients with an assigned bed can be transferred")
        if body.bed_id == a.bed_id: raise HTTPException(409, "Patient is already in that bed")
        new = await s.get(Bed, body.bed_id); old = await s.get(Bed, a.bed_id)
        if not new: raise HTTPException(404, "Target bed not found")
        if new.status != "available": raise HTTPException(409, "Target bed is not available")
        from_ward = old.ward if old else a.ward
        if old: old.status = "cleaning"; old.patient_id = None; old.admission_id = None; old.cleaning_started_at = now(); old.updated_at = now()
        new.status = "occupied"; new.patient_id = a.patient_id; new.admission_id = a.id; new.updated_at = now()
        a.bed_id = new.id; a.ward = new.ward
        tr = BedTransfer(admission_id=a.id, patient_id=a.patient_id, from_bed_id=old.id if old else None, to_bed_id=new.id, from_ward=from_ward, to_ward=new.ward, reason=body.reason, transferred_by=user["name"])
        s.add(tr); await s.commit(); await s.refresh(tr)
        out = {"id": tr.id, "admission_id": a.id, "from_bed": old.bed_number if old else None, "to_bed": new.bed_number, "from_ward": from_ward, "to_ward": new.ward, "reason": tr.reason, "transferred_by": tr.transferred_by, "transferred_at": tr.transferred_at}
    await audit(user, "admission.bed_transferred", "admission", admission_id, {"to_bed": out["to_bed"], "from_ward": from_ward, "to_ward": out["to_ward"]}); return out

@router.get("/admissions/{admission_id}/transfers")
async def list_transfers(admission_id: str, user=Depends(require("beds:read"))):
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(BedTransfer).where(BedTransfer.admission_id == admission_id).order_by(BedTransfer.transferred_at))).scalars().all()
        beds = {b.id: b.bed_number for b in (await s.execute(select(Bed))).scalars().all()}
        return [{"id": r.id, "from_bed": beds.get(r.from_bed_id), "to_bed": beds.get(r.to_bed_id), "from_ward": r.from_ward, "to_ward": r.to_ward, "reason": r.reason, "transferred_by": r.transferred_by, "transferred_at": r.transferred_at} for r in rows]

# ---------------------------------------------------------------- medication lookup + inventory
@router.get("/medications/lookup")
async def medication_lookup(q: str, user=Depends(require("inventory:read"))):
    q = q.strip()
    if len(q) < 2: raise HTTPException(400, "Type at least two characters")
    async with AsyncSessionLocal() as s:
        rows = (await s.execute(select(MedicationStock).where(MedicationStock.name.ilike(f"%{q}%")).order_by(MedicationStock.name, MedicationStock.expiry_date))).scalars().all()
    groups = {}
    for r in rows:
        g = groups.setdefault((r.name, r.strength or ""), {"name": r.name, "strength": r.strength, "total_quantity": 0, "dispensable_quantity": 0, "low_stock": False, "batches": []})
        st = expiry_status(r.expiry_date); g["total_quantity"] += r.quantity or 0
        if st != "expired": g["dispensable_quantity"] += r.quantity or 0
        g["low_stock"] = g["low_stock"] or (r.quantity or 0) <= (r.reorder_level or 0)
        g["batches"].append({"id": r.id, "batch_number": r.batch_number, "quantity": r.quantity, "expiry_date": r.expiry_date, "expiry_status": st, "location": r.location})
    return {"query": q, "results": list(groups.values()), "notice": "Hospital inventory availability only. This is not a drug monograph; use the hospital-approved formulary and interaction reference for clinical information."}

class StockCreateBody(BaseModel):
    name: str = Field(min_length=2, max_length=120); strength: str = Field(default="", max_length=60); batch_number: str = Field(default="", max_length=60)
    quantity: int = Field(ge=0, le=1_000_000); reorder_level: int = Field(default=10, ge=0); expiry_date: str; location: str = Field(default="Main Pharmacy", max_length=80)

@router.post("/inventory")
async def create_stock(body: StockCreateBody, user=Depends(require("inventory:write"))):
    try: exp = date.fromisoformat(body.expiry_date[:10])
    except ValueError: raise HTTPException(400, "expiry_date must be YYYY-MM-DD")
    async with AsyncSessionLocal() as s:
        dup = (await s.execute(select(MedicationStock.id).where(func.lower(MedicationStock.name) == body.name.strip().lower(), MedicationStock.strength == body.strength, MedicationStock.batch_number == body.batch_number))).first()
        if dup: raise HTTPException(409, "This medication, strength and batch already exist — update its quantity instead")
        x = MedicationStock(name=body.name.strip(), strength=body.strength, batch_number=body.batch_number, quantity=body.quantity, reorder_level=body.reorder_level, expiry_date=exp.isoformat(), location=body.location)
        s.add(x); await s.commit(); await s.refresh(x)
        out = serialize(x, "id name strength batch_number quantity reorder_level expiry_date location updated_at".split()) | {"low_stock": x.quantity <= x.reorder_level, "expiry_status": expiry_status(x.expiry_date)}
    await audit(user, "inventory.created", "medication_stock", x.id, {"name": x.name, "quantity": x.quantity}); return out

@router.get("/inventory/alerts")
async def inventory_alerts(user=Depends(require("inventory:read"))):
    async with AsyncSessionLocal() as s: rows = (await s.execute(select(MedicationStock))).scalars().all()
    out = {"expired": [], "expiring_soon": [], "low_stock": []}; today = date.today()
    for r in rows:
        item = {"id": r.id, "name": r.name, "strength": r.strength, "batch_number": r.batch_number, "quantity": r.quantity, "reorder_level": r.reorder_level, "expiry_date": r.expiry_date}
        st = expiry_status(r.expiry_date)
        try: item["days_to_expiry"] = (date.fromisoformat(r.expiry_date[:10]) - today).days
        except Exception: item["days_to_expiry"] = None
        if st == "expired": out["expired"].append(item)
        elif st == "expiring_soon": out["expiring_soon"].append(item)
        if (r.quantity or 0) <= (r.reorder_level or 0): out["low_stock"].append(item)
    out["expiry_warning_days"] = int(__import__("os").getenv("INVENTORY_EXPIRY_WARNING_DAYS", "90")); out["counts"] = {k: len(out[k]) for k in ("expired", "expiring_soon", "low_stock")}
    return out

# ---------------------------------------------------------------- pharmacist verification + dispensing
class PharmacistReviewBody(BaseModel):
    decision: str = Field(pattern="^(verify|query)$"); note: str = Field(default="", max_length=500)

class DispenseBody(BaseModel):
    stock_id: Optional[str] = None; acknowledge_allergy_warnings: bool = False

@router.post("/prescriptions/{rx_id}/pharmacist-review")
async def pharmacist_review(rx_id: str, body: PharmacistReviewBody, user=Depends(require("prescriptions:dispense"))):
    if body.decision == "query" and len(body.note.strip()) < 3: raise HTTPException(400, "Explain the query for the prescriber")
    async with AsyncSessionLocal() as s:
        p = await s.get(Prescription, rx_id)
        if not p: raise HTTPException(404, "Prescription not found")
        if p.status != "reviewed": raise HTTPException(409, "A prescriber must review the prescription first" if p.status == "draft" else f"Prescription is already {p.status}")
        p.status = "pharmacist_verified" if body.decision == "verify" else "pharmacist_query"
        p.pharmacist_reviewed_by = user["name"]; p.pharmacist_reviewed_at = now(); p.pharmacist_note = body.note; await s.commit(); status = p.status
    await audit(user, "prescription.pharmacist_" + body.decision, "prescription", rx_id); return {"id": rx_id, "status": status}

@router.post("/prescriptions/{rx_id}/dispense")
async def dispense(rx_id: str, body: DispenseBody, user=Depends(require("prescriptions:dispense"))):
    from db.clinical import load
    async with AsyncSessionLocal() as s:
        p = await s.get(Prescription, rx_id)
        if not p: raise HTTPException(404, "Prescription not found")
        if p.status != "pharmacist_verified": raise HTTPException(409, "Prescription must be pharmacist-verified before dispensing")
        if load(p.allergy_warnings, []) and not body.acknowledge_allergy_warnings: raise HTTPException(409, "Allergy warnings were recorded for this prescription; confirm they were reviewed")
        qty = p.quantity or 0
        if qty <= 0: raise HTTPException(400, "Prescription has no quantity to dispense")
        if body.stock_id:
            stock = await s.get(MedicationStock, body.stock_id)
            if not stock or stock.name.lower() != (p.medication or "").lower(): raise HTTPException(404, "Stock batch does not match this medication")
            candidates = [stock]
        else:
            rows = (await s.execute(select(MedicationStock).where(func.lower(MedicationStock.name) == (p.medication or "").lower()).order_by(MedicationStock.expiry_date))).scalars().all()
            candidates = [r for r in rows if not p.strength or (r.strength or "").lower() == p.strength.lower()] or rows
        usable = [r for r in candidates if expiry_status(r.expiry_date) != "expired" and (r.quantity or 0) >= qty]
        if not usable: raise HTTPException(409, "No unexpired stock batch has enough quantity")
        chosen = usable[0]; chosen.quantity -= qty; chosen.updated_at = now()   # earliest-expiry first
        p.status = "dispensed"; p.dispensed_by = user["name"]; p.dispensed_at = now(); p.dispensed_stock_id = chosen.id
        await s.commit(); out = {"id": rx_id, "status": "dispensed", "batch_number": chosen.batch_number, "remaining_quantity": chosen.quantity, "dispensed_at": p.dispensed_at}
    await audit(user, "prescription.dispensed", "prescription", rx_id, {"quantity": qty, "stock_id": chosen.id}); return out
