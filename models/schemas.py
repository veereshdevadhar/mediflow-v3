from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Any, Dict
from enum import Enum
from datetime import datetime
import uuid


class UrgencyLevel(str, Enum):
    EMERGENCY = "emergency"
    MODERATE  = "moderate"
    ROUTINE   = "routine"


class WorkflowStatus(str, Enum):
    PENDING         = "pending"
    RUNNING         = "running"
    COMPLETED       = "completed"
    FAILED          = "failed"
    AWAITING_REVIEW = "awaiting_review"


class AgentStatus(str, Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"


def new_id(prefix=""):
    uid = str(uuid.uuid4())[:8].upper()
    return f"{prefix}{uid}" if prefix else uid


class PatientData(BaseModel):
    patient_id: str = Field(default_factory=lambda: new_id("PT-"))
    name: Optional[str] = "Unknown Patient"
    symptoms: List[str] = Field(default_factory=list)
    description: str = ""
    age: Optional[int] = None
    contact: Optional[str] = None
    extracted_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class TriageResult(BaseModel):
    urgency: UrgencyLevel
    confidence: float
    reasoning: str
    keywords_found: List[str] = Field(default_factory=list)
    recommended_specialization: str


class AIRecommendation(BaseModel):
    title: str
    summary: str
    priority: str = "standard"
    recommended_actions: List[str] = Field(default_factory=list)
    questions_to_discuss: List[str] = Field(default_factory=list)
    rationale: str = ""
    safety_note: str = "This is an AI-generated care-pathway recommendation, not a diagnosis."
    confidence: float = 0.0
    source: str = "rule-based"


class DoctorAssignment(BaseModel):
    doctor_id: str
    doctor_name: str
    specialization: str
    availability: str
    reason: str


class AppointmentDetails(BaseModel):
    appointment_id: str = Field(default_factory=lambda: new_id("APT-"))
    doctor_id: str
    doctor_name: str
    date_time: str
    slot: str
    location: str = "MediFlow Clinic"
    status: str = "confirmed"


class MedicalRecord(BaseModel):
    record_id: str = Field(default_factory=lambda: new_id("REC-"))
    patient_id: str
    summary: str
    diagnosis_notes: str
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class ValidationResult(BaseModel):
    is_valid: bool
    issues: List[str] = Field(default_factory=list)
    requires_human_review: bool
    review_reason: Optional[str] = None
    completeness_score: float


class AgentLog(BaseModel):
    agent_name: str
    status: AgentStatus = AgentStatus.PENDING
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    input_summary: str = ""
    output_summary: str = ""
    error: Optional[str] = None
    duration_ms: Optional[int] = None


class WorkflowState(BaseModel):
    workflow_id: str = Field(default_factory=lambda: new_id("WF-"))
    instruction: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())

    patient_data: Optional[PatientData] = None
    triage_result: Optional[TriageResult] = None
    ai_recommendation: Optional[AIRecommendation] = None
    doctor_assignment: Optional[DoctorAssignment] = None
    appointment: Optional[AppointmentDetails] = None
    medical_record: Optional[MedicalRecord] = None
    validation: Optional[ValidationResult] = None

    agent_logs: List[AgentLog] = Field(default_factory=list)
    execution_plan: List[str] = Field(default_factory=list)
    current_agent: Optional[str] = None
    errors: List[str] = Field(default_factory=list)
    retry_count: int = 0

    model_config = ConfigDict(use_enum_values=True)


class WorkflowRequest(BaseModel):
    instruction: str = Field(..., min_length=5, max_length=1000)
    patient_name: Optional[str] = None
    patient_age: Optional[int] = Field(default=None, ge=0, le=130)
    patient_contact: Optional[str] = None


class WorkflowResponse(BaseModel):
    workflow_id: str
    status: str
    message: str
