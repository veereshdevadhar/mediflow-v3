"""Safety invariants for the v3 emergency workflow."""
import pytest
from models.schemas import WorkflowState, PatientData, TriageResult, UrgencyLevel, DoctorAssignment
from agents.triage_agent import TriageAgent
from agents.scheduler_agent import SchedulerAgent

@pytest.mark.asyncio
async def test_triage_never_downgrades_rule_detected_emergency(monkeypatch):
    async def fake_llm(**kwargs):
        return {"urgency":"routine","confidence":0.99,"reasoning":"LLM attempted downgrade","specialization":"general"}
    monkeypatch.setattr("agents.triage_agent.call_llm_json", fake_llm)
    agent=TriageAgent()
    async def fake_mcp(*args,**kwargs):
        class R: success=True; error=None
        return R()
    monkeypatch.setattr(agent,"call_mcp",fake_mcp)
    state=WorkflowState(instruction="I have severe shortness of breath")
    state.patient_data=PatientData(name="Test Patient",symptoms=["shortness of breath"])
    result=await agent.execute(state)
    assert result.triage_result.urgency==UrgencyLevel.EMERGENCY

@pytest.mark.asyncio
async def test_emergency_scheduler_does_not_book_opd_slot(monkeypatch):
    agent=SchedulerAgent()
    calls=[]
    async def fake_mcp(tool,params):
        calls.append((tool,params))
        if tool!="notification_system" or params.get("action")!="send_notification":
            raise AssertionError("Emergency workflow must not call routine scheduling")
        class R: success=True; error=None
        return R()
    monkeypatch.setattr(agent,"call_mcp",fake_mcp)
    state=WorkflowState(instruction="Emergency")
    state.patient_data=PatientData(name="Test Patient")
    state.triage_result=TriageResult(urgency=UrgencyLevel.EMERGENCY,confidence=0.9,reasoning="red flag",recommended_specialization="cardiology")
    state.doctor_assignment=DoctorAssignment(doctor_id="DR001",doctor_name="Dr Demo",specialization="cardiology",availability="",reason="test")
    result=await agent.execute(state)
    assert result.appointment.status=="escalation_required"
    assert "Immediate" in result.appointment.date_time
    assert len(calls)==1 and calls[0][0]=="notification_system"
