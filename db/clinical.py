"""Clinical and hospital-operations persistence for MediFlow v3.

All records are demo-grade workflow data. Clinical decisions remain with licensed staff.
"""
import json, uuid, os
from datetime import datetime
from sqlalchemy import Column, String, Text, Integer, Boolean, Float, UniqueConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession
from db.store import Base, engine, AsyncSessionLocal


def uid(prefix): return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"
def now(): return datetime.utcnow().isoformat(timespec="seconds")
def dump(value): return json.dumps(value if value is not None else {}, default=str)
def load(value, fallback=None):
    try: return json.loads(value) if value else (fallback if fallback is not None else {})
    except Exception: return fallback if fallback is not None else {}

class PatientProfile(Base):
    __tablename__ = "patient_profiles"
    id=Column(String,primary_key=True,default=lambda:uid("PAT")); mrn=Column(String,unique=True,index=True,nullable=False)
    first_name=Column(String,nullable=False); last_name=Column(String,default=""); dob=Column(String); sex=Column(String); blood_group=Column(String)
    phone=Column(String); email=Column(String); address=Column(Text); emergency_contact=Column(Text); demographics=Column(Text)
    medical_history=Column(Text); chronic_conditions=Column(Text); allergies=Column(Text); medication_history=Column(Text)
    diagnoses=Column(Text); procedures=Column(Text); consents=Column(Text); privacy_preferences=Column(Text)
    created_at=Column(String,default=now); updated_at=Column(String,default=now); active=Column(Boolean,default=True)

class PatientVisit(Base):
    __tablename__="patient_visits"
    id=Column(String,primary_key=True,default=lambda:uid("VIS")); patient_id=Column(String,index=True,nullable=False)
    visit_date=Column(String,default=now); department=Column(String); clinician=Column(String); visit_type=Column(String); status=Column(String,default="completed")
    reason=Column(Text); summary=Column(Text); created_at=Column(String,default=now)

class TriageCase(Base):
    __tablename__="triage_cases"
    id=Column(String,primary_key=True,default=lambda:uid("TRI")); patient_id=Column(String,index=True); patient_name=Column(String)
    symptoms=Column(Text); vitals=Column(Text); nurse_assessment=Column(Text); acuity=Column(String,default="needs_assessment",index=True)
    warning_flags=Column(Text); escalation_status=Column(String,default="pending",index=True); assigned_to=Column(String)
    reassessment_due=Column(String); created_at=Column(String,default=now); updated_at=Column(String,default=now); closed_at=Column(String)

class TriageReassessment(Base):
    __tablename__="triage_reassessments"
    id=Column(String,primary_key=True,default=lambda:uid("TRR")); triage_case_id=Column(String,index=True,nullable=False)
    vitals=Column(Text); nurse_assessment=Column(Text); acuity=Column(String); warning_flags=Column(Text)
    reassessed_by=Column(String); created_at=Column(String,default=now)

class QueueTicket(Base):
    __tablename__="queue_tickets"
    id=Column(String,primary_key=True,default=lambda:uid("Q")); patient_id=Column(String,index=True); patient_name=Column(String)
    doctor_id=Column(String); department=Column(String); token=Column(Integer); priority=Column(String,default="routine")
    status=Column(String,default="waiting",index=True); checked_in_at=Column(String,default=now); called_at=Column(String); completed_at=Column(String)
    appointment_id=Column(String)

class ClinicalNote(Base):
    __tablename__="clinical_notes"
    id=Column(String,primary_key=True,default=lambda:uid("NOTE")); patient_id=Column(String,index=True); author=Column(String); role=Column(String)
    note_type=Column(String,default="progress"); subjective=Column(Text); objective=Column(Text); assessment=Column(Text); plan=Column(Text)
    generated_draft=Column(Boolean,default=False); status=Column(String,default="draft",index=True); signed_by=Column(String); signed_at=Column(String)
    created_at=Column(String,default=now); updated_at=Column(String,default=now)

class LabOrder(Base):
    __tablename__="lab_orders"
    id=Column(String,primary_key=True,default=lambda:uid("LAB")); patient_id=Column(String,index=True); patient_name=Column(String)
    test_name=Column(String,nullable=False); ordered_by=Column(String); priority=Column(String,default="routine"); status=Column(String,default="ordered",index=True)
    sample_id=Column(String); collected_at=Column(String); collected_by=Column(String); ordered_at=Column(String,default=now); updated_at=Column(String,default=now)

class LabResult(Base):
    __tablename__="lab_results"
    id=Column(String,primary_key=True,default=lambda:uid("RES")); order_id=Column(String,index=True); patient_id=Column(String,index=True)
    result_value=Column(String); unit=Column(String); reference_range=Column(String); flag=Column(String,default="unreviewed")
    report_text=Column(Text); report_file_name=Column(String); critical=Column(Boolean,default=False); acknowledged_by=Column(String); acknowledged_at=Column(String)
    verified_by=Column(String); verified_at=Column(String); created_at=Column(String,default=now)

class Prescription(Base):
    __tablename__="prescriptions"
    id=Column(String,primary_key=True,default=lambda:uid("RX")); patient_id=Column(String,index=True); medication=Column(String,nullable=False)
    strength=Column(String); dose=Column(String); route=Column(String); frequency=Column(String); duration=Column(String); quantity=Column(Integer)
    instructions=Column(Text); prescribed_by=Column(String); status=Column(String,default="draft",index=True); reviewed_by=Column(String); reviewed_at=Column(String)
    created_at=Column(String,default=now)
    # v3.3: allergy findings persisted for the pharmacist, plus pharmacist verification and dispensing trail.
    allergy_warnings=Column(Text); pharmacist_reviewed_by=Column(String); pharmacist_reviewed_at=Column(String); pharmacist_note=Column(Text)
    dispensed_by=Column(String); dispensed_at=Column(String); dispensed_stock_id=Column(String)

class MedicationStock(Base):
    __tablename__="medication_stock"
    id=Column(String,primary_key=True,default=lambda:uid("MED")); name=Column(String,nullable=False,index=True); strength=Column(String)
    batch_number=Column(String); quantity=Column(Integer,default=0); reorder_level=Column(Integer,default=10); expiry_date=Column(String)
    location=Column(String); updated_at=Column(String,default=now)

class Bed(Base):
    __tablename__="beds"
    id=Column(String,primary_key=True,default=lambda:uid("BED")); bed_number=Column(String,unique=True,index=True); ward=Column(String); bed_type=Column(String,default="general")
    status=Column(String,default="available",index=True); patient_id=Column(String); admission_id=Column(String); cleaning_started_at=Column(String); updated_at=Column(String,default=now)

class Admission(Base):
    __tablename__="admissions"
    id=Column(String,primary_key=True,default=lambda:uid("ADM")); patient_id=Column(String,index=True); patient_name=Column(String); ward=Column(String)
    bed_id=Column(String); requested_by=Column(String); status=Column(String,default="requested",index=True); admitted_at=Column(String); discharged_at=Column(String)
    discharge_summary=Column(Text); created_at=Column(String,default=now)

class VitalObservation(Base):
    __tablename__="vital_observations"
    id=Column(String,primary_key=True,default=lambda:uid("VIT")); patient_id=Column(String,index=True); source=Column(String,default="manual")
    heart_rate=Column(Float); systolic_bp=Column(Float); diastolic_bp=Column(Float); spo2=Column(Float); temperature=Column(Float)
    respiratory_rate=Column(Float); glucose=Column(Float); notes=Column(Text); recorded_by=Column(String); recorded_at=Column(String,default=now)
    alert_level=Column(String,default="none"); alert_flags=Column(Text); acknowledged_by=Column(String); acknowledged_at=Column(String)

class HospitalUser(Base):
    __tablename__="hospital_users"
    id=Column(String,primary_key=True,default=lambda:uid("USR")); email=Column(String,unique=True,index=True); name=Column(String)
    role=Column(String,index=True); password_hash=Column(String); active=Column(Boolean,default=True); created_at=Column(String,default=now)

class AuditEvent(Base):
    __tablename__="clinical_audit_events"
    id=Column(String,primary_key=True,default=lambda:uid("AUD")); actor=Column(String); role=Column(String); action=Column(String,index=True)
    resource_type=Column(String); resource_id=Column(String); details=Column(Text); created_at=Column(String,default=now)

def sync_missing_columns(sync_conn):
    """Add columns introduced after a database was first created (idempotent; additive only).
    Used on start-up for local/dev databases and by Alembic revision 0002 for managed upgrades."""
    from sqlalchemy import inspect, text
    insp=inspect(sync_conn); added=[]
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name): continue
        existing={c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in existing: continue
            ddl_type=col.type.compile(dialect=sync_conn.dialect)
            sync_conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl_type}')); added.append(f"{table.name}.{col.name}")
    return added

async def init_clinical_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(sync_missing_columns)
    if os.getenv("MEDIFLOW_SEED_SAMPLE_DATA", "false").lower() == "true":
        async with AsyncSessionLocal() as s:
            # Demo inventory/bed seed is idempotent and clearly labelled as sample data.
            from sqlalchemy import select
            if not (await s.execute(select(Bed.id).limit(1))).first():
                for ward, prefix, count, kind in [("General Ward","GW",12,"general"),("ICU","ICU",4,"icu"),("Maternity","MAT",4,"maternity")]:
                    for n in range(1,count+1): s.add(Bed(bed_number=f"{prefix}-{n:02d}",ward=ward,bed_type=kind,status="available"))
            if not (await s.execute(select(MedicationStock.id).limit(1))).first():
                for name,strength,qty,reorder,expiry in [("Paracetamol","500 mg",240,40,"2027-12-31"),("Amoxicillin","250 mg",85,20,"2027-06-30"),("Salbutamol inhaler","100 mcg",18,8,"2027-03-31"),("Normal Saline","500 ml",60,15,"2027-09-30")]:
                    s.add(MedicationStock(name=name,strength=strength,quantity=qty,reorder_level=reorder,expiry_date=expiry,location="Main Pharmacy"))
            await s.commit()


class PatientAttachment(Base):
    __tablename__="patient_attachments"
    id=Column(String,primary_key=True,default=lambda:uid("ATT")); patient_id=Column(String,index=True,nullable=False)
    category=Column(String,default="clinical_document"); original_name=Column(String); stored_name=Column(String,unique=True)
    content_type=Column(String); size_bytes=Column(Integer); uploaded_by=Column(String); created_at=Column(String,default=now)

class LabReferenceRange(Base):
    __tablename__ = "lab_reference_ranges"
    id = Column(String, primary_key=True, default=lambda: uid("RNG"))
    analyte = Column(String, nullable=False, index=True)
    specimen = Column(String, default="")
    unit = Column(String, nullable=False)
    sex = Column(String, default="any")
    age_min_years = Column(Float)
    age_max_years = Column(Float)
    lower_bound = Column(Float)
    upper_bound = Column(Float)
    source = Column(Text, nullable=False)
    status = Column(String, default="pending_approval", index=True)
    approved_by = Column(String)
    approved_at = Column(String)
    created_by = Column(String)
    created_at = Column(String, default=now)

class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    id = Column(String, primary_key=True, default=lambda: uid("MSG"))
    patient_id = Column(String, index=True)
    channel = Column(String, nullable=False)
    recipient_masked = Column(String)
    provider = Column(String)
    provider_message_id = Column(String)
    status = Column(String, default="queued")
    error_code = Column(String)
    created_by = Column(String)
    created_at = Column(String, default=now)

class DeviceIngestEvent(Base):
    __tablename__ = "device_ingest_events"
    id = Column(String, primary_key=True, default=lambda: uid("DEV"))
    source_id = Column(String, index=True, nullable=False)
    patient_id = Column(String, index=True, nullable=False)
    observation_id = Column(String, index=True)
    nonce = Column(String, unique=True, index=True)
    received_at = Column(String, default=now)
    status = Column(String, default="accepted")


class Appointment(Base):
    __tablename__ = "appointments_v3"
    id = Column(String, primary_key=True, default=lambda: uid("APT"))
    patient_id = Column(String, index=True, nullable=False); patient_name = Column(String)
    doctor_id = Column(String, index=True); doctor_name = Column(String); department = Column(String, default="General Medicine")
    scheduled_at = Column(String, index=True, nullable=False)   # naive local clinic time, ISO-8601 "YYYY-MM-DDTHH:MM"
    duration_minutes = Column(Integer, default=15); reason = Column(Text)
    status = Column(String, default="scheduled", index=True)   # scheduled | checked_in | completed | cancelled | no_show
    reschedule_count = Column(Integer, default=0); previous_scheduled_at = Column(String); cancel_reason = Column(Text)
    queue_ticket_id = Column(String); created_by = Column(String); created_at = Column(String, default=now); updated_at = Column(String, default=now)

class BedTransfer(Base):
    __tablename__ = "bed_transfers"
    id = Column(String, primary_key=True, default=lambda: uid("TRF"))
    admission_id = Column(String, index=True, nullable=False); patient_id = Column(String, index=True)
    from_bed_id = Column(String); to_bed_id = Column(String); from_ward = Column(String); to_ward = Column(String)
    reason = Column(Text); transferred_by = Column(String); transferred_at = Column(String, default=now)
