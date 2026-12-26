"""Orchestrator — runs the full pipeline, emits real-time WS events at each step."""
import asyncio
import logging
from datetime import datetime
from models.schemas import WorkflowState, WorkflowStatus
from agents.base import BaseAgent
from agents.intake_agent import PatientIntakeAgent
from agents.triage_agent import TriageAgent
from agents.recommendation_agent import AIRecommendationAgent
from agents.doctor_agent import DoctorAssignmentAgent
from agents.scheduler_agent import SchedulerAgent
from agents.records_agent import MedicalRecordsAgent
from agents.validator_agent import ValidatorAgent
from agents.ws_manager import ws_manager
from db.store import WorkflowStore

logger = logging.getLogger(__name__)
MAX_RETRIES = 2

PIPELINE = [
    PatientIntakeAgent,
    TriageAgent,
    AIRecommendationAgent,
    DoctorAssignmentAgent,
    SchedulerAgent,
    MedicalRecordsAgent,
    ValidatorAgent,
]


async def run_pipeline(state: WorkflowState) -> WorkflowState:
    """Execute the full multi-agent pipeline with retries and real-time WS events."""
    state.status = WorkflowStatus.RUNNING
    state.execution_plan = [A.name for A in PIPELINE]
    await WorkflowStore.update(state.workflow_id, state.model_dump())

    # Broadcast: pipeline starting
    await ws_manager.emit("workflow_started", {
        "workflow_id": state.workflow_id,
        "instruction": state.instruction,
        "plan": state.execution_plan,
    }, state.workflow_id)
    await ws_manager.emit_global("workflow_created", {
        "workflow_id": state.workflow_id,
        "status": "running",
        "instruction": state.instruction[:80],
    })

    logger.info(f"Pipeline starting: {state.workflow_id}")

    pipeline_failed = False

    for AgentClass in PIPELINE:
        agent = AgentClass()
        retries = 0
        while retries <= MAX_RETRIES:
            try:
                state = await agent.run(state)
                break
            except Exception as e:
                retries += 1
                state.retry_count += 1
                logger.warning(f"{agent.name} failed attempt {retries}: {e}")
                if retries > MAX_RETRIES:
                    pipeline_failed = True
                    state.status = WorkflowStatus.FAILED
                    await ws_manager.emit("agent_exhausted", {
                        "agent": agent.name, "error": str(e)
                    }, state.workflow_id)
                    break
                await asyncio.sleep(0.5 * retries)

        if pipeline_failed:
            break

    # Broadcast: pipeline done
    await ws_manager.emit("workflow_completed", {
        "workflow_id": state.workflow_id,
        "status": state.status,
        "patient": state.patient_data.model_dump(mode="json") if state.patient_data else None,
        "triage": state.triage_result.model_dump(mode="json") if state.triage_result else None,
        "recommendation": state.ai_recommendation.model_dump(mode="json") if state.ai_recommendation else None,
        "doctor": state.doctor_assignment.model_dump(mode="json") if state.doctor_assignment else None,
        "appointment": state.appointment.model_dump(mode="json") if state.appointment else None,
        "summary": state.medical_record.summary if state.medical_record else None,
    }, state.workflow_id)

    await ws_manager.emit_global("workflow_updated", {
        "workflow_id": state.workflow_id, "status": state.status,
    })

    await WorkflowStore.update(state.workflow_id, state.model_dump())
    logger.info(f"Pipeline done: {state.workflow_id} → {state.status}")
    return state
