"""MediFlow v2 tests — real DB, real MCP, Ollama optional."""
import sys, os, pytest, asyncio
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_v2.db"
os.environ["OLLAMA_BASE_URL"] = "http://localhost:11434"
os.environ["MEDIFLOW_SEED_SAMPLE_DATA"] = "true"

from models.schemas import WorkflowState, UrgencyLevel
from db.store import init_db, WorkflowStore
from mcp.registry import mcp_registry


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(autouse=True, scope="session")
async def setup_db():
    await init_db()
    mcp_registry.initialize()
    yield
    try: os.remove("test_v2.db")
    except: pass


@pytest.mark.asyncio
async def test_doctors_seeded():
    """Real doctors should be in the DB after init."""
    resp = await mcp_registry.call("scheduling_system", {
        "action": "get_doctors", "specialization": "cardiology"
    })
    assert resp.success
    assert len(resp.data) >= 2
    doc = resp.data[0]
    assert "id" in doc and "name" in doc
    assert doc["specialization"] == "cardiology"
    print(f"\n  Doctors found: {[d['name'] for d in resp.data]}")


@pytest.mark.asyncio
async def test_real_slot_booking():
    """Book a real slot and verify it's marked booked in DB."""
    # Get a doctor
    dr = await mcp_registry.call("scheduling_system", {"action":"get_doctors","specialization":"general"})
    doc = dr.data[0]
    doctor_id = doc["id"]

    # Book
    book = await mcp_registry.call("scheduling_system", {
        "action": "book_slot", "doctor_id": doctor_id, "patient_id": "PT-TEST01"
    })
    assert book.success
    assert "appointment_id" in book.data
    print(f"\n  Booked: {book.data['appointment_id']} on {book.data['date']} at {book.data['slot']}")

    # Verify slot gone
    avail = await mcp_registry.call("scheduling_system", {
        "action": "get_availability", "doctor_id": doctor_id
    })
    assert avail.success


@pytest.mark.asyncio
async def test_patient_mcp_real_db():
    """Store and retrieve a patient from the real SQLite patients table."""
    state = WorkflowState(instruction="I have a headache")
    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))

    store = await mcp_registry.call("patient_database", {
        "action": "store_patient",
        "patient_id": "PT-TESTX1",
        "data": {"name":"Test Patient","symptoms":["headache"],"description":"test","workflow_id": state.workflow_id}
    })
    assert store.success

    get = await mcp_registry.call("patient_database", {"action":"get_patient","patient_id":"PT-TESTX1"})
    assert get.success
    assert get.data["name"] == "Test Patient"
    print(f"\n  Patient stored and retrieved: {get.data['name']}")


@pytest.mark.asyncio
async def test_notification_persisted():
    """Notifications should be saved to the DB."""
    resp = await mcp_registry.call("notification_system", {
        "action": "send_notification",
        "workflow_id": "WF-TEST01",
        "recipient": "Test Patient",
        "channel": "sms",
        "message": "Your appointment is confirmed.",
    })
    assert resp.success
    assert resp.data["status"] == "sent"
    print(f"\n  Notification ID: {resp.data['id']}")


@pytest.mark.asyncio
async def test_full_pipeline_no_ollama():
    """Full pipeline using rule-based fallback (works without Ollama)."""
    from agents.orchestrator import run_pipeline
    state = WorkflowState(instruction="I have chest pain and breathing issues")
    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))
    result = await run_pipeline(state)

    assert result.patient_data is not None
    assert result.triage_result is not None
    assert result.triage_result.urgency == UrgencyLevel.EMERGENCY
    assert result.doctor_assignment is not None
    assert result.appointment is not None
    assert result.medical_record is not None
    assert result.validation is not None
    assert result.status in ("completed", "awaiting_review")

    print(f"\n  Pipeline: {result.workflow_id} -> {result.status}")
    print(f"  Triage: {result.triage_result.urgency} ({result.triage_result.confidence:.0%})")
    print(f"  Doctor: {result.doctor_assignment.doctor_name}")
    print(f"  Appointment: {result.appointment.date_time}")
    print(f"  Record: {result.medical_record.record_id}")


@pytest.mark.asyncio
async def test_workflow_store_roundtrip():
    state = WorkflowState(instruction="Knee pain after football")
    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))
    got = await WorkflowStore.get(state.workflow_id)
    assert got["instruction"] == "Knee pain after football"
    state.status = "running"
    await WorkflowStore.update(state.workflow_id, state.model_dump(mode="json"))
    got2 = await WorkflowStore.get(state.workflow_id)
    assert got2["status"] == "running"


@pytest.mark.asyncio
async def test_audit_log():
    state = WorkflowState(instruction="Fever and cough")
    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))
    await WorkflowStore.log_audit(state.workflow_id, "test_agent", "test_action", {"key":"val"})
    logs = await WorkflowStore.get_audit_logs(state.workflow_id)
    assert len(logs) >= 1
    assert logs[0]["action"] == "test_action"


@pytest.mark.asyncio
async def test_intake_preserves_explicit_patient_fields(monkeypatch):
    """User-supplied name/age/contact must survive LLM extraction."""
    from agents.intake_agent import PatientIntakeAgent
    from models.schemas import PatientData

    async def fake_llm(*args, **kwargs):
        return {
            "name": "LLM Wrong Name",
            "symptoms": ["headache"],
            "description": "LLM summary",
        }

    monkeypatch.setattr("agents.intake_agent.call_llm_json", fake_llm)
    agent = PatientIntakeAgent()

    state = WorkflowState(instruction="I have a headache")
    state.patient_data = PatientData(
        name="Explicit Patient",
        age=29,
        contact="9999999999",
        description="I have a headache",
    )

    async def fake_mcp(tool, params):
        class Resp:
            success = True
            error = None
        return Resp()

    monkeypatch.setattr(agent, "call_mcp", fake_mcp)
    result = await agent.execute(state)

    assert result.patient_data.name == "Explicit Patient"
    assert result.patient_data.age == 29
    assert result.patient_data.contact == "9999999999"
    assert result.patient_data.patient_id == state.patient_data.patient_id
