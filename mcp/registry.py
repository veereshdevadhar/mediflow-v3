"""
Real MCP tool servers — all data persists to SQLite.
No in-memory dicts, no mock data.
"""
import uuid
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
from sqlalchemy import select, update, and_

from db.store import AsyncSessionLocal, DoctorRecord, SlotRecord, AppointmentRecord, PatientRecord, MedicalRecordRow, NotificationRow


@dataclass
class MCPResponse:
    success: bool
    data: Any
    error: Optional[str] = None
    tool_name: str = ""


# ── Patient Database MCP ───────────────────────────────────────────────────────

class PatientDatabaseMCP:
    name = "patient_database"

    async def execute(self, params: Dict[str, Any]) -> MCPResponse:
        action = params.get("action")

        if action == "store_patient":
            d = params["data"]
            async with AsyncSessionLocal() as s:
                # Upsert
                existing = await s.execute(
                    select(PatientRecord).where(PatientRecord.id == params["patient_id"])
                )
                if existing.scalar_one_or_none():
                    await s.execute(
                        update(PatientRecord)
                        .where(PatientRecord.id == params["patient_id"])
                        .values(
                            workflow_id=d.get("workflow_id", ""),
                            name=d.get("name"), symptoms=json.dumps(d.get("symptoms", [])),
                            description=d.get("description",""), age=d.get("age"),
                            contact=d.get("contact"),
                        )
                    )
                else:
                    s.add(PatientRecord(
                        id=params["patient_id"],
                        workflow_id=d.get("workflow_id", ""),
                        name=d.get("name"), symptoms=json.dumps(d.get("symptoms", [])),
                        description=d.get("description",""), age=d.get("age"),
                        contact=d.get("contact"),
                        created_at=datetime.utcnow().isoformat(),
                    ))
                await s.commit()
            return MCPResponse(success=True, data={"stored": True, "patient_id": params["patient_id"]}, tool_name=self.name)

        elif action == "get_patient":
            async with AsyncSessionLocal() as s:
                r = await s.execute(select(PatientRecord).where(PatientRecord.id == params["patient_id"]))
                row = r.scalar_one_or_none()
                if not row:
                    return MCPResponse(success=False, error="Not found", tool_name=self.name)
                try:
                    symptoms = json.loads(row.symptoms) if row.symptoms else []
                except (TypeError, json.JSONDecodeError):
                    symptoms = []
                return MCPResponse(success=True, data={
                    "id": row.id, "name": row.name,
                    "symptoms": symptoms,
                    "description": row.description, "age": row.age,
                    "contact": row.contact,
                }, tool_name=self.name)

        elif action == "list_patients":
            async with AsyncSessionLocal() as s:
                r = await s.execute(select(PatientRecord).order_by(PatientRecord.created_at.desc()).limit(50))
                rows = r.scalars().all()
                return MCPResponse(success=True, data=[
                    {"id": row.id, "name": row.name, "workflow_id": row.workflow_id}
                    for row in rows
                ], tool_name=self.name)

        return MCPResponse(success=False, error=f"Unknown action: {action}", tool_name=self.name)


# ── Scheduling MCP ─────────────────────────────────────────────────────────────

SPEC_ALIASES = {
    "cardiology": ["cardiology","cardiac","heart","cardio"],
    "neurology": ["neurology","neuro","neurological"],
    "pulmonology": ["pulmonology","pulmo","respiratory","lung"],
    "orthopedics": ["orthopedics","ortho","bone","joint"],
    "gastroenterology": ["gastroenterology","gastro","stomach","abdomen"],
    "general": ["general","gp","family"],
}


class SchedulingMCP:
    name = "scheduling_system"

    async def execute(self, params: Dict[str, Any]) -> MCPResponse:
        action = params.get("action")

        if action == "get_doctors":
            spec = params.get("specialization", "general").lower()
            # Find matching specialization
            matched_spec = "general"
            for canonical, aliases in SPEC_ALIASES.items():
                if any(alias in spec for alias in aliases):
                    matched_spec = canonical
                    break

            async with AsyncSessionLocal() as s:
                r = await s.execute(
                    select(DoctorRecord)
                    .where(and_(DoctorRecord.specialization == matched_spec, DoctorRecord.active == True))
                )
                doctors = r.scalars().all()
                if not doctors:
                    # Fallback to general
                    r = await s.execute(
                        select(DoctorRecord).where(DoctorRecord.specialization == "general")
                    )
                    doctors = r.scalars().all()

                # Get next available slots for each doctor
                today = datetime.utcnow().date().strftime("%Y-%m-%d")
                result = []
                for doc in doctors:
                    sr = await s.execute(
                        select(SlotRecord)
                        .where(and_(
                            SlotRecord.doctor_id == doc.id,
                            SlotRecord.date >= today,
                            SlotRecord.booked == False,
                        ))
                        .order_by(SlotRecord.date, SlotRecord.time)
                        .limit(5)
                    )
                    slots = sr.scalars().all()
                    result.append({
                        "id": doc.id, "name": doc.name,
                        "specialization": doc.specialization,
                        "qualifications": doc.qualifications,
                        "experience_yrs": doc.experience_yrs,
                        "available_slots": [{"date": s.date, "time": s.time, "slot_id": s.id} for s in slots],
                    })
            return MCPResponse(success=True, data=result, tool_name=self.name)

        elif action == "get_availability":
            doctor_id = params["doctor_id"]
            from_date = params.get("from_date", datetime.utcnow().date().strftime("%Y-%m-%d"))
            async with AsyncSessionLocal() as s:
                r = await s.execute(
                    select(SlotRecord)
                    .where(and_(
                        SlotRecord.doctor_id == doctor_id,
                        SlotRecord.date >= from_date,
                        SlotRecord.booked == False,
                    ))
                    .order_by(SlotRecord.date, SlotRecord.time)
                    .limit(10)
                )
                slots = r.scalars().all()
                return MCPResponse(success=True, data={
                    "available_slots": [{"date": sl.date, "time": sl.time, "slot_id": sl.id} for sl in slots]
                }, tool_name=self.name)

        elif action == "book_slot":
            doctor_id  = params["doctor_id"]
            slot_id    = params.get("slot_id")
            patient_id = params.get("patient_id", "unknown")

            async with AsyncSessionLocal() as s:
                if slot_id:
                    # Book specific slot
                    r = await s.execute(
                        select(SlotRecord).where(and_(
                            SlotRecord.id == slot_id,
                            SlotRecord.doctor_id == doctor_id,
                            SlotRecord.booked == False,
                        ))
                    )
                    slot = r.scalar_one_or_none()
                else:
                    # Pick next available
                    today = datetime.utcnow().date().strftime("%Y-%m-%d")
                    r = await s.execute(
                        select(SlotRecord).where(and_(
                            SlotRecord.doctor_id == doctor_id,
                            SlotRecord.date >= today,
                            SlotRecord.booked == False,
                        )).order_by(SlotRecord.date, SlotRecord.time).limit(1)
                    )
                    slot = r.scalar_one_or_none()

                if not slot:
                    return MCPResponse(success=False, error="No available slot", tool_name=self.name)

                # Atomically claim the slot. This prevents two concurrent workflows
                # from both successfully booking the same slot.
                result = await s.execute(
                    update(SlotRecord)
                    .where(and_(
                        SlotRecord.id == slot.id,
                        SlotRecord.doctor_id == doctor_id,
                        SlotRecord.booked == False,
                    ))
                    .values(booked=True, patient_id=patient_id)
                )
                if result.rowcount != 1:
                    await s.rollback()
                    return MCPResponse(success=False, error="Slot was booked by another request", tool_name=self.name)

                await s.commit()

                apt_id = f"APT-{str(uuid.uuid4())[:8].upper()}"
                return MCPResponse(success=True, data={
                    "appointment_id": apt_id,
                    "doctor_id": doctor_id,
                    "date": slot.date,
                    "slot": slot.time,
                    "slot_id": slot.id,
                    "confirmed": True,
                }, tool_name=self.name)

        elif action == "save_appointment":
            async with AsyncSessionLocal() as s:
                s.add(AppointmentRecord(
                    id=params["appointment_id"],
                    workflow_id=params.get("workflow_id",""),
                    patient_id=params.get("patient_id",""),
                    doctor_id=params["doctor_id"],
                    doctor_name=params.get("doctor_name",""),
                    date=params["date"],
                    time=params["time"],
                    location=params.get("location","MediFlow Clinic"),
                    status="confirmed",
                    created_at=datetime.utcnow().isoformat(),
                ))
                await s.commit()
            return MCPResponse(success=True, data={"saved": True}, tool_name=self.name)

        return MCPResponse(success=False, error=f"Unknown action: {action}", tool_name=self.name)


# ── Notification MCP ───────────────────────────────────────────────────────────

class NotificationMCP:
    name = "notification_system"

    async def execute(self, params: Dict[str, Any]) -> MCPResponse:
        action = params.get("action")

        if action == "send_notification":
            row = NotificationRow(
                id=str(uuid.uuid4()),
                workflow_id=params.get("workflow_id"),
                recipient=params.get("recipient",""),
                channel=params.get("channel","sms"),
                message=params.get("message",""),
                status="sent",
                sent_at=datetime.utcnow().isoformat(),
            )
            async with AsyncSessionLocal() as s:
                s.add(row)
                await s.commit()
            return MCPResponse(success=True, data={"id": row.id, "status": "sent"}, tool_name=self.name)

        elif action == "flag_for_review":
            row = NotificationRow(
                id=str(uuid.uuid4()),
                workflow_id=params.get("workflow_id"),
                recipient="admin",
                channel="review_queue",
                message=f"REVIEW REQUIRED: {params.get('reason','')}",
                status="flagged",
                sent_at=datetime.utcnow().isoformat(),
            )
            async with AsyncSessionLocal() as s:
                s.add(row)
                await s.commit()
            return MCPResponse(success=True, data={"id": row.id, "flagged": True}, tool_name=self.name)

        return MCPResponse(success=False, error=f"Unknown action: {action}", tool_name=self.name)


# ── Registry ───────────────────────────────────────────────────────────────────

class MCPRegistry:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools = {}
            cls._instance._ready = False
        return cls._instance

    def initialize(self):
        if self._ready:
            return
        self._tools = {
            "patient_database":  PatientDatabaseMCP(),
            "scheduling_system": SchedulingMCP(),
            "notification_system": NotificationMCP(),
        }
        self._ready = True

    async def call(self, tool_name: str, params: Dict[str, Any]) -> MCPResponse:
        if tool_name not in self._tools:
            return MCPResponse(success=False, error=f"Tool '{tool_name}' not registered")
        return await self._tools[tool_name].execute(params)


mcp_registry = MCPRegistry()
