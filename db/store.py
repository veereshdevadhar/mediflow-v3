"""
Real persistent SQLite database — no mock data.
All patients, doctors, slots, appointments, notifications stored as proper rows.
"""
import json, uuid, os
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import (
    Column, String, Text, DateTime, Integer, Float, Boolean,
    select, update, insert, delete, and_
)
from sqlalchemy.orm import DeclarativeBase

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite+aiosqlite:///./mediflow.db"
)

# Ensure PostgreSQL uses the asyncpg driver
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://",
        "postgresql+asyncpg://",
        1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+asyncpg://",
        1
    )

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# ── Real tables ────────────────────────────────────────────────────────────────

class WorkflowRecord(Base):
    __tablename__ = "workflows"
    id           = Column(String, primary_key=True)
    instruction  = Column(Text, nullable=False)
    status       = Column(String, default="pending")
    created_at   = Column(String)
    updated_at   = Column(String)
    state_json   = Column(Text, default="{}")
    current_agent= Column(String, nullable=True)


class PatientRecord(Base):
    __tablename__ = "patients"
    id          = Column(String, primary_key=True)
    workflow_id = Column(String, nullable=False)
    name        = Column(String)
    symptoms    = Column(Text)          # JSON list
    description = Column(Text)
    age         = Column(Integer, nullable=True)
    contact     = Column(String, nullable=True)
    created_at  = Column(String)


class DoctorRecord(Base):
    __tablename__ = "doctors"
    id             = Column(String, primary_key=True)
    name           = Column(String, nullable=False)
    specialization = Column(String, nullable=False)
    qualifications = Column(String)
    experience_yrs = Column(Integer, default=5)
    active         = Column(Boolean, default=True)


class SlotRecord(Base):
    __tablename__ = "slots"
    id         = Column(String, primary_key=True)
    doctor_id  = Column(String, nullable=False)
    date       = Column(String, nullable=False)   # YYYY-MM-DD
    time       = Column(String, nullable=False)   # HH:MM
    booked     = Column(Boolean, default=False)
    patient_id = Column(String, nullable=True)


class RecommendationRecord(Base):
    __tablename__ = "recommendations"
    id = Column(String, primary_key=True)
    workflow_id = Column(String, nullable=False)
    patient_id = Column(String, nullable=True)
    title = Column(String)
    summary = Column(Text)
    priority = Column(String)
    actions = Column(Text, default="[]")
    questions = Column(Text, default="[]")
    rationale = Column(Text)
    safety_note = Column(Text)
    confidence = Column(Float, default=0.0)
    source = Column(String, default="rule-based")
    created_at = Column(String)


class AppointmentRecord(Base):
    __tablename__ = "appointments"
    id          = Column(String, primary_key=True)
    workflow_id = Column(String, nullable=False)
    patient_id  = Column(String, nullable=False)
    doctor_id   = Column(String, nullable=False)
    doctor_name = Column(String)
    date        = Column(String)
    time        = Column(String)
    location    = Column(String, default="MediFlow Clinic")
    status      = Column(String, default="confirmed")
    created_at  = Column(String)


class MedicalRecordRow(Base):
    __tablename__ = "medical_records"
    id             = Column(String, primary_key=True)
    workflow_id    = Column(String, nullable=False)
    patient_id     = Column(String, nullable=False)
    summary        = Column(Text)
    diagnosis_notes= Column(Text)
    urgency        = Column(String)
    specialization = Column(String)
    created_at     = Column(String)


class NotificationRow(Base):
    __tablename__ = "notifications"
    id          = Column(String, primary_key=True)
    workflow_id = Column(String, nullable=True)
    recipient   = Column(String)
    channel     = Column(String)
    message     = Column(Text)
    status      = Column(String, default="sent")
    sent_at     = Column(String)


class AuditRow(Base):
    __tablename__ = "audit_logs"
    id          = Column(String, primary_key=True)
    workflow_id = Column(String, nullable=False)
    agent_name  = Column(String, nullable=False)
    action      = Column(String, nullable=False)
    details     = Column(Text, default="{}")
    timestamp   = Column(String)
    duration_ms = Column(Integer, nullable=True)
    success     = Column(Boolean, default=True)


# ── Seed data ──────────────────────────────────────────────────────────────────

SEED_DOCTORS = [
    {"id":"DR001","name":"Dr. Arjun Mehta",    "specialization":"cardiology",       "qualifications":"MBBS, MD Cardiology","experience_yrs":15},
    {"id":"DR002","name":"Dr. Priya Sharma",   "specialization":"cardiology",       "qualifications":"MBBS, DM Cardiology","experience_yrs":10},
    {"id":"DR003","name":"Dr. Rahul Verma",    "specialization":"general",          "qualifications":"MBBS, MD General Medicine","experience_yrs":8},
    {"id":"DR004","name":"Dr. Sunita Patel",   "specialization":"general",          "qualifications":"MBBS, DNB","experience_yrs":12},
    {"id":"DR005","name":"Dr. Vikram Nair",    "specialization":"neurology",        "qualifications":"MBBS, DM Neurology","experience_yrs":14},
    {"id":"DR006","name":"Dr. Anjali Singh",   "specialization":"pulmonology",      "qualifications":"MBBS, MD Pulmonology","experience_yrs":9},
    {"id":"DR007","name":"Dr. Suresh Kumar",   "specialization":"orthopedics",      "qualifications":"MBBS, MS Ortho","experience_yrs":11},
    {"id":"DR008","name":"Dr. Meena Iyer",     "specialization":"gastroenterology", "qualifications":"MBBS, DM Gastro","experience_yrs":13},
    {"id":"DR009","name":"Dr. Kavya Reddy",    "specialization":"neurology",        "qualifications":"MBBS, MD Neuro","experience_yrs":7},
    {"id":"DR010","name":"Dr. Anil Krishnan",  "specialization":"general",          "qualifications":"MBBS, FCPS","experience_yrs":20},
]

SLOT_TIMES = ["08:00","09:00","10:00","11:00","12:00","14:00","15:00","16:00","17:00"]


async def seed_doctors_and_slots(session: AsyncSession):
    """Seed doctors once and ensure every doctor has a rolling 7-day slot horizon."""
    result = await session.execute(select(DoctorRecord).limit(1))
    if not result.scalar_one_or_none():
        for d in SEED_DOCTORS:
            session.add(DoctorRecord(**d, active=True))
        await session.flush()

    doctors_result = await session.execute(select(DoctorRecord).where(DoctorRecord.active == True))
    doctors = doctors_result.scalars().all()
    if not doctors:
        return

    today = datetime.utcnow().date()
    end_date = today + timedelta(days=6)
    existing_result = await session.execute(
        select(SlotRecord.doctor_id, SlotRecord.date, SlotRecord.time)
        .where(and_(SlotRecord.date >= today.strftime("%Y-%m-%d"),
                    SlotRecord.date <= end_date.strftime("%Y-%m-%d")))
    )
    existing = set(existing_result.all())

    for doc in doctors:
        for day_offset in range(7):
            date_str = (today + timedelta(days=day_offset)).strftime("%Y-%m-%d")
            for t in SLOT_TIMES:
                key = (doc.id, date_str, t)
                if key not in existing:
                    session.add(SlotRecord(
                        id=str(uuid.uuid4()),
                        doctor_id=doc.id,
                        date=date_str,
                        time=t,
                        booked=False,
                    ))

    await session.commit()


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    if os.getenv("MEDIFLOW_SEED_SAMPLE_DATA", "false").lower() == "true":
        async with AsyncSessionLocal() as session:
            await seed_doctors_and_slots(session)


# ── Workflow context store ─────────────────────────────────────────────────────

class WorkflowStore:

    @staticmethod
    async def create(workflow_id: str, instruction: str, state: dict):
        async with AsyncSessionLocal() as s:
            s.add(WorkflowRecord(
                id=workflow_id, instruction=instruction, status="pending",
                created_at=datetime.utcnow().isoformat(),
                updated_at=datetime.utcnow().isoformat(),
                state_json=json.dumps(state, default=str),
            ))
            await s.commit()

    @staticmethod
    async def get(workflow_id: str) -> Optional[dict]:
        async with AsyncSessionLocal() as s:
            r = await s.execute(select(WorkflowRecord).where(WorkflowRecord.id == workflow_id))
            rec = r.scalar_one_or_none()
            return json.loads(rec.state_json) if rec else None

    @staticmethod
    async def update(workflow_id: str, state: dict):
        data = json.dumps(state, default=str)
        async with AsyncSessionLocal() as s:
            await s.execute(
                update(WorkflowRecord)
                .where(WorkflowRecord.id == workflow_id)
                .values(
                    state_json=data,
                    status=state.get("status","running"),
                    current_agent=state.get("current_agent"),
                    updated_at=datetime.utcnow().isoformat(),
                )
            )
            await s.commit()

    @staticmethod
    async def list_all() -> List[dict]:
        async with AsyncSessionLocal() as s:
            r = await s.execute(
                select(WorkflowRecord).order_by(WorkflowRecord.created_at.desc()).limit(100)
            )
            rows = r.scalars().all()
            return [
                {"workflow_id": rec.id, "instruction": rec.instruction,
                 "status": rec.status, "created_at": rec.created_at,
                 "updated_at": rec.updated_at, "current_agent": rec.current_agent}
                for rec in rows
            ]

    @staticmethod
    async def save_recommendation(workflow_id: str, recommendation: dict, patient_id: str = None):
        async with AsyncSessionLocal() as s:
            existing = await s.execute(select(RecommendationRecord).where(RecommendationRecord.workflow_id == workflow_id))
            row = existing.scalar_one_or_none()
            values = dict(workflow_id=workflow_id, patient_id=patient_id,
                title=recommendation.get("title", "AI Care Recommendation"), summary=recommendation.get("summary", ""),
                priority=recommendation.get("priority", "standard"), actions=json.dumps(recommendation.get("recommended_actions", [])),
                questions=json.dumps(recommendation.get("questions_to_discuss", [])), rationale=recommendation.get("rationale", ""),
                safety_note=recommendation.get("safety_note", ""), confidence=float(recommendation.get("confidence", 0.0) or 0.0),
                source=recommendation.get("source", "rule-based"))
            if row:
                for k, v in values.items(): setattr(row, k, v)
            else:
                s.add(RecommendationRecord(id=str(uuid.uuid4()), created_at=datetime.utcnow().isoformat(), **values))
            await s.commit()

    @staticmethod
    async def list_recommendations(limit: int = 50) -> List[dict]:
        async with AsyncSessionLocal() as s:
            r = await s.execute(select(RecommendationRecord).order_by(RecommendationRecord.created_at.desc()).limit(limit))
            out = []
            for row in r.scalars().all():
                try: actions=json.loads(row.actions or "[]")
                except Exception: actions=[]
                try: questions=json.loads(row.questions or "[]")
                except Exception: questions=[]
                out.append({"id":row.id,"workflow_id":row.workflow_id,"patient_id":row.patient_id,"title":row.title,
                    "summary":row.summary,"priority":row.priority,"recommended_actions":actions,"questions_to_discuss":questions,
                    "rationale":row.rationale,"safety_note":row.safety_note,"confidence":row.confidence,"source":row.source,"created_at":row.created_at})
            return out

    @staticmethod
    async def log_audit(workflow_id: str, agent_name: str, action: str,
                        details: dict, duration_ms: int = None, success: bool = True):
        async with AsyncSessionLocal() as s:
            s.add(AuditRow(
                id=str(uuid.uuid4()), workflow_id=workflow_id,
                agent_name=agent_name, action=action,
                details=json.dumps(details, default=str),
                timestamp=datetime.utcnow().isoformat(),
                duration_ms=duration_ms, success=success,
            ))
            await s.commit()

    @staticmethod
    async def get_audit_logs(workflow_id: str) -> List[dict]:
        async with AsyncSessionLocal() as s:
            r = await s.execute(
                select(AuditRow).where(AuditRow.workflow_id == workflow_id)
                .order_by(AuditRow.timestamp.asc())
            )
            return [
                {"id": row.id, "agent_name": row.agent_name, "action": row.action,
                 "details": json.loads(row.details), "timestamp": row.timestamp,
                 "duration_ms": row.duration_ms, "success": row.success}
                for row in r.scalars().all()
            ]
