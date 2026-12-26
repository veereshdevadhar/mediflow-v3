"""Medical Records Agent — generates real clinical summary via Ollama, persists to DB."""
from datetime import datetime
from models.schemas import WorkflowState, MedicalRecord
from agents.base import BaseAgent
from agents.ollama_client import call_llm_text
from db.store import AsyncSessionLocal, MedicalRecordRow


class MedicalRecordsAgent(BaseAgent):
    name = "medical_records_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        p = state.patient_data
        t = state.triage_result
        d = state.doctor_assignment
        a = state.appointment
        if not p:
            raise ValueError("Patient data required")

        # Try Ollama for a real clinical summary
        summary = await call_llm_text(
            prompt=f"""Write a concise clinical case summary for medical records.

Patient: {p.name}, Age: {p.age or 'unknown'}
Chief complaint: {p.description}
Symptoms: {', '.join(p.symptoms)}
Triage: {t.urgency if t else 'unknown'} (confidence {f'{t.confidence:.0%}' if t else 'unknown'})
Assigned: {d.doctor_name if d else 'TBD'} — {d.specialization if d else ''}
Appointment: {a.date_time if a else 'TBD'}

Write 2-3 sentences in professional clinical language. No bullet points.""",
            system="You are a medical records officer. Write professional, concise clinical summaries.",
            max_tokens=250,
        )

        if not summary:
            summary = (
                f"Patient {p.name} presented with {', '.join(p.symptoms[:3])}. "
                f"Classified as {t.urgency if t else 'routine'} by triage. "
                f"Case assigned to {d.doctor_name if d else 'pending'} "
                f"({d.specialization if d else 'general'})."
            )
        if t and str(getattr(t.urgency, "value", t.urgency)) == "emergency":
            # Do not describe an emergency escalation as a routine appointment.
            summary = (
                f"Patient {p.name} reported {', '.join(p.symptoms[:4])}. "
                "Rule-based warning signals indicate emergency escalation. "
                "Immediate in-person assessment by the hospital emergency team is required; "
                "no routine outpatient appointment was booked by this workflow. "
                "A qualified clinician must assess the patient and determine next steps."
            )

        diag_notes = (
            f"Triage: {t.urgency if t else 'N/A'} | "
            f"Confidence: {t.confidence:.0%} | "
            f"Specialization: {t.recommended_specialization if t else 'general'} | "
            f"Keywords: {', '.join((t.keywords_found or [])[:4]) if t else 'none'}"
        )

        record = MedicalRecord(
            patient_id=p.patient_id,
            summary=summary,
            diagnosis_notes=diag_notes,
        )

        # Persist directly to medical_records table
        async with AsyncSessionLocal() as s:
            s.add(MedicalRecordRow(
                id=record.record_id,
                workflow_id=state.workflow_id,
                patient_id=p.patient_id,
                summary=summary,
                diagnosis_notes=diag_notes,
                urgency=t.urgency if t else "routine",
                specialization=t.recommended_specialization if t else "general",
                created_at=datetime.utcnow().isoformat(),
            ))
            await s.commit()

        state.medical_record = record
        return state

    def _describe_output(self, state):
        r = state.medical_record
        return f"{r.record_id}: {r.summary[:70]}..." if r else "none"
