"""
MediFlow v3 — FastAPI application
WebSocket-first real-time updates + REST API
"""
import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from models.schemas import WorkflowRequest, WorkflowResponse, WorkflowState
from db.store import WorkflowStore, init_db, AsyncSessionLocal, DoctorRecord, AppointmentRecord, PatientRecord, MedicalRecordRow, NotificationRow
from mcp.registry import mcp_registry
from agents.orchestrator import run_pipeline
from agents.ws_manager import ws_manager
from agents.ollama_client import check_ollama_available
from sqlalchemy import select
from db.clinical import init_clinical_db, HospitalUser
from routers.hospital import router as hospital_router, _hash_password, _decode, current_user, require
from routers.integrations import router as integrations_router
from routers.operations import router as operations_router
from routers.ai_assist import router as ai_assist_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("MediFlow v3 starting...")
    if os.getenv("MEDIFLOW_ENV", "development").lower() == "production":
        secret = os.getenv("MEDIFLOW_AUTH_SECRET", "")
        if len(secret) < 32 or "development-only" in secret or "replace-this" in secret:
            raise RuntimeError("Production requires a unique MEDIFLOW_AUTH_SECRET of at least 32 characters")
        if os.getenv("MEDIFLOW_SEED_DEMO_USERS", "false").lower() == "true":
            raise RuntimeError("Demo-user seeding must be disabled in production")
        if os.getenv("MEDIFLOW_SEED_SAMPLE_DATA", "false").lower() == "true":
            raise RuntimeError("Sample-data seeding must be disabled in production")
        upload_key=os.getenv("MEDIFLOW_UPLOAD_ENCRYPTION_KEY", "")
        if len(upload_key) < 40:
            raise RuntimeError("Production requires MEDIFLOW_UPLOAD_ENCRYPTION_KEY (Fernet key)")
        try:
            from cryptography.fernet import Fernet
            Fernet(upload_key.encode())
        except Exception as exc:
            raise RuntimeError("MEDIFLOW_UPLOAD_ENCRYPTION_KEY is not a valid Fernet key") from exc
        db_url = os.getenv("DATABASE_URL", "")
        if not db_url.startswith("postgresql+asyncpg://") or not any(k in db_url for k in ("ssl=require", "ssl=verify-full")):
            raise RuntimeError("Production DATABASE_URL must use PostgreSQL over TLS (ssl=require or ssl=verify-full)")
        origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
        if not origins or any(not x.startswith("https://") or x=="*" for x in origins):
            raise RuntimeError("Production CORS_ORIGINS must contain only explicit HTTPS origins")
        if os.getenv("MEDIFLOW_DRUG_INTERACTION_API_URL", "") and not os.getenv("MEDIFLOW_DRUG_INTERACTION_API_URL", "").startswith("https://"):
            raise RuntimeError("Production drug interaction provider must use HTTPS")
        if os.getenv("MEDIFLOW_DICOMWEB_BASE_URL", "") and not os.getenv("MEDIFLOW_DICOMWEB_BASE_URL", "").startswith("https://"):
            raise RuntimeError("Production PACS endpoint must use HTTPS")
    await init_db()
    await init_clinical_db()
    if os.getenv("MEDIFLOW_SEED_DEMO_USERS", "false").lower() == "true":
        async with AsyncSessionLocal() as session:
            demo_users = [
                ("admin@mediflow.local", "MediFlow Administrator", "admin", "Admin@123"),
                ("doctor@mediflow.local", "Dr. Demo", "doctor", "Doctor@123"),
                ("nurse@mediflow.local", "Nurse Demo", "nurse", "Nurse@123"),
                ("reception@mediflow.local", "Reception Demo", "receptionist", "Reception@123"),
                ("lab@mediflow.local", "Lab Technician", "lab_technician", "Lab@123"),
                ("pharmacy@mediflow.local", "Pharmacist Demo", "pharmacist", "Pharmacy@123"),
            ]
            for email, name, role, password in demo_users:
                existing = await session.execute(select(HospitalUser).where(HospitalUser.email == email))
                if not existing.scalar_one_or_none():
                    session.add(HospitalUser(email=email, name=name, role=role, password_hash=_hash_password(password)))
            await session.commit()
    mcp_registry.initialize()
    ollama_ok = await check_ollama_available()
    if ollama_ok:
        logger.info(f"Ollama ready — model: {os.getenv('OLLAMA_MODEL','llama3')}")
    else:
        logger.warning("Ollama not available — using rule-based fallback (still fully functional)")
    logger.info("Ready.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title="MediFlow API v3",
    description="Integrated hospital operations platform with role-based clinical workflows and retained multi-agent orchestration",
    version="3.2.0",
    lifespan=lifespan,
)

app.include_router(hospital_router)
app.include_router(integrations_router)
app.include_router(operations_router)
app.include_router(ai_assist_router)

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if os.getenv("MEDIFLOW_ENV", "development").lower() == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Background task ────────────────────────────────────────────────────────────

async def _run_workflow(workflow_id: str, state_dict: dict):
    try:
        state = WorkflowState(**state_dict)
        await run_pipeline(state)
    except Exception as e:
        logger.error(f"Workflow {workflow_id} crashed: {e}")
        try:
            data = await WorkflowStore.get(workflow_id)
            if data:
                data["status"] = "failed"
                data["errors"] = data.get("errors", []) + [str(e)]
                await WorkflowStore.update(workflow_id, data)
                await ws_manager.emit("workflow_failed", {"error": str(e)}, workflow_id)
        except Exception:
            pass


# ── WebSocket endpoints ────────────────────────────────────────────────────────

@app.websocket("/ws/monitor")
async def ws_monitor(websocket: WebSocket, token: str = Query(default="")):
    """Bedside-monitoring live channel: pushes every recorded/ingested observation to authorised clinical roles."""
    try:
        claims = _decode(token)
    except HTTPException:
        await websocket.close(code=4401); return
    from routers.hospital import ROLE_PERMISSIONS
    perms = ROLE_PERMISSIONS.get(claims.get("role"), set())
    if "*" not in perms and "vitals:read" not in perms:
        await websocket.close(code=4403); return
    await ws_manager.connect_monitor(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_monitor(websocket)


@app.websocket("/ws/{workflow_id}")
async def ws_workflow(websocket: WebSocket, workflow_id: str, token: str = Query(default="")):
    """Per-workflow WebSocket — receives all agent events for that workflow."""
    try:
        _decode(token)
    except HTTPException:
        await websocket.close(code=4401)
        return
    await ws_manager.connect(websocket, workflow_id)
    try:
        # Send current state immediately on connect
        state = await WorkflowStore.get(workflow_id)
        if state:
            await websocket.send_json({"event": "current_state", "workflow_id": workflow_id, "data": state})
        while True:
            await websocket.receive_text()  # Keep alive (client pings)
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, workflow_id)


@app.websocket("/ws")
async def ws_global(websocket: WebSocket, token: str = Query(default="")):
    """Global dashboard WebSocket — receives workflow_created / workflow_updated events."""
    try:
        _decode(token)
    except HTTPException:
        await websocket.close(code=4401)
        return
    await ws_manager.connect(websocket, workflow_id=None)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, workflow_id=None)


# ── Workflow REST API ──────────────────────────────────────────────────────────

@app.post("/workflow/run", response_model=WorkflowResponse, tags=["Workflow"])
async def run_workflow_endpoint(request: WorkflowRequest, background_tasks: BackgroundTasks, user=Depends(current_user)):
    """Submit a new healthcare workflow. Returns immediately; updates via WebSocket."""
    state = WorkflowState(instruction=request.instruction)

    if request.patient_name:
        from models.schemas import PatientData
        state.patient_data = PatientData(
            name=request.patient_name,
            age=request.patient_age,
            contact=request.patient_contact,
            description=request.instruction,
        )

    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))
    background_tasks.add_task(_run_workflow, state.workflow_id, state.model_dump(mode="json"))

    return WorkflowResponse(
        workflow_id=state.workflow_id,
        status="pending",
        message=f"Workflow {state.workflow_id} started. Connect to ws://host/ws/{state.workflow_id} for live updates.",
    )


@app.get("/workflow/{workflow_id}", tags=["Workflow"])
async def get_workflow(workflow_id: str, user=Depends(current_user)):
    state = await WorkflowStore.get(workflow_id)
    if not state:
        raise HTTPException(404, f"Workflow {workflow_id} not found")
    return state


@app.get("/workflow/{workflow_id}/audit", tags=["Audit"])
async def get_audit(workflow_id: str, user=Depends(current_user)):
    state = await WorkflowStore.get(workflow_id)
    if not state:
        raise HTTPException(404, "Not found")
    logs = await WorkflowStore.get_audit_logs(workflow_id)
    return {"workflow_id": workflow_id, "audit_logs": logs}


@app.get("/workflows", tags=["Workflow"])
async def list_workflows(user=Depends(current_user)):
    workflows = await WorkflowStore.list_all()
    total     = len(workflows)
    completed = sum(1 for w in workflows if w["status"] == "completed")
    failed    = sum(1 for w in workflows if w["status"] == "failed")
    pending   = sum(1 for w in workflows if w["status"] in ("pending", "running"))
    flagged   = sum(1 for w in workflows if w["status"] == "awaiting_review")
    return {
        "workflows": workflows,
        "metrics": {
            "total": total, "completed": completed,
            "failed": failed, "pending": pending, "flagged": flagged,
        },
    }


@app.post("/workflow/{workflow_id}/review", tags=["Review"])
async def review_workflow(workflow_id: str, action: str, reviewer: str = "admin", user=Depends(current_user)):
    if user["role"] not in {"admin", "doctor"}:
        raise HTTPException(403, "Only an authorized reviewer can review workflows")
    if action not in ("approve", "reject"):
        raise HTTPException(400, "action must be approve or reject")
    state = await WorkflowStore.get(workflow_id)
    if not state:
        raise HTTPException(404, "Not found")
    state["status"] = "completed" if action == "approve" else "failed"
    await WorkflowStore.update(workflow_id, state)
    reviewer = user["name"]
    await WorkflowStore.log_audit(workflow_id, "human_reviewer", action, {"reviewer": reviewer})
    await ws_manager.emit("workflow_reviewed", {"action": action, "reviewer": reviewer}, workflow_id)
    await ws_manager.emit_global("workflow_updated", {"workflow_id": workflow_id, "status": state["status"]})
    return {"workflow_id": workflow_id, "action": action, "status": state["status"]}


# ── Data endpoints ─────────────────────────────────────────────────────────────

@app.get("/doctors", tags=["Data"])
async def list_doctors(specialization: str = None, user=Depends(current_user)):
    """List all seeded doctors from the real DB."""
    async with AsyncSessionLocal() as s:
        q = select(DoctorRecord).where(DoctorRecord.active == True)
        if specialization:
            q = q.where(DoctorRecord.specialization == specialization)
        r = await s.execute(q.order_by(DoctorRecord.specialization, DoctorRecord.name))
        rows = r.scalars().all()
        return [
            {"id": d.id, "name": d.name, "specialization": d.specialization,
             "qualifications": d.qualifications, "experience_yrs": d.experience_yrs}
            for d in rows
        ]


@app.get("/patients", tags=["Data"])
async def list_patients(user=Depends(require("patients:read"))):
    """List all real patients stored via MCP."""
    async with AsyncSessionLocal() as s:
        r = await s.execute(select(PatientRecord).order_by(PatientRecord.created_at.desc()).limit(50))
        rows = r.scalars().all()
        return [{"id": p.id, "name": p.name, "workflow_id": p.workflow_id,
                 "description": p.description, "created_at": p.created_at} for p in rows]


@app.get("/appointments", tags=["Data"])
async def list_appointments(user=Depends(require("triage:read"))):
    """List all real appointments from DB."""
    async with AsyncSessionLocal() as s:
        r = await s.execute(select(AppointmentRecord).order_by(AppointmentRecord.created_at.desc()).limit(50))
        rows = r.scalars().all()
        return [{"id": a.id, "patient_id": a.patient_id, "doctor_name": a.doctor_name,
                 "date": a.date, "time": a.time, "status": a.status} for a in rows]


@app.get("/records", tags=["Data"])
async def list_medical_records(user=Depends(require("triage:read"))):
    """List all real medical records from DB."""
    async with AsyncSessionLocal() as s:
        r = await s.execute(select(MedicalRecordRow).order_by(MedicalRecordRow.created_at.desc()).limit(50))
        rows = r.scalars().all()
        return [{"id": rec.id, "patient_id": rec.patient_id, "urgency": rec.urgency,
                 "summary": rec.summary, "created_at": rec.created_at} for rec in rows]


@app.get("/recommendations", tags=["Data"])
async def list_recommendations(user=Depends(require("triage:read"))):
    return await WorkflowStore.list_recommendations(100)


@app.get("/notifications", tags=["Data"])
async def list_notifications(user=Depends(require("triage:read"))):
    """List all notifications (SMS, review flags) stored in DB."""
    async with AsyncSessionLocal() as s:
        r = await s.execute(select(NotificationRow).order_by(NotificationRow.sent_at.desc()).limit(100))
        rows = r.scalars().all()
        return [{"id": n.id, "workflow_id": n.workflow_id, "recipient": n.recipient,
                 "channel": n.channel, "message": n.message, "status": n.status,
                 "sent_at": n.sent_at} for n in rows]


@app.get("/health", tags=["System"])
async def health():
    ollama_ok = await check_ollama_available()
    db_ok = True
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(select(1))
    except Exception:
        db_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "service": "MediFlow v3",
        "database": "connected" if db_ok else "unavailable",
        "ollama": "connected" if ollama_ok else "unavailable (rule-based fallback active)",
        "ollama_model": os.getenv("OLLAMA_MODEL", "llama3"),
    }


@app.get("/system/stats", tags=["System"])
async def system_stats(user=Depends(current_user)):
    """Real counts from the actual database."""
    async with AsyncSessionLocal() as s:
        from sqlalchemy import func, select as sel
        wf_count  = (await s.execute(sel(func.count()).select_from(DoctorRecord))).scalar()
        apt_count = (await s.execute(sel(func.count()).select_from(AppointmentRecord))).scalar()
        pat_count = (await s.execute(sel(func.count()).select_from(PatientRecord))).scalar()
        rec_count = (await s.execute(sel(func.count()).select_from(MedicalRecordRow))).scalar()
        notif_count = (await s.execute(sel(func.count()).select_from(NotificationRow))).scalar()
    workflows = await WorkflowStore.list_all()
    return {
        "doctors_in_db":      wf_count,
        "appointments_in_db": apt_count,
        "patients_in_db":     pat_count,
        "medical_records":    rec_count,
        "notifications":      notif_count,
        "total_workflows":    len(workflows),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
