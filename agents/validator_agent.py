"""Validator Agent — checks completeness, flags review cases, persists notification."""
from models.schemas import WorkflowState, ValidationResult, WorkflowStatus
from agents.base import BaseAgent


class ValidatorAgent(BaseAgent):
    name = "validator_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        issues, review_reasons = [], []

        checks = {
            "Patient data":    bool(state.patient_data),
            "Triage result":   bool(state.triage_result),
            "Doctor assigned": bool(state.doctor_assignment),
            "Appointment":     bool(state.appointment),
            "Medical record":  bool(state.medical_record),
        }
        for label, ok in checks.items():
            if not ok:
                issues.append(f"{label} missing")

        # Escalation checks
        if state.triage_result:
            if state.triage_result.confidence < 0.65:
                review_reasons.append(f"Low triage confidence ({state.triage_result.confidence:.0%})")
            if state.triage_result.urgency == "emergency":
                review_reasons.append("Emergency case — human verification required")

        if state.patient_data:
            if state.patient_data.name == "Unknown Patient":
                review_reasons.append("Patient identity not verified")
            if state.patient_data.symptoms == ["unspecified complaint"]:
                review_reasons.append("Symptoms unclear")

        if state.errors:
            review_reasons.extend([f"Pipeline error: {e[:50]}" for e in state.errors])

        score     = sum(checks.values()) / len(checks)
        needs_rev = bool(review_reasons) or score < 1.0

        state.validation = ValidationResult(
            is_valid=len(issues) == 0,
            issues=issues,
            requires_human_review=needs_rev,
            review_reason="; ".join(review_reasons) if review_reasons else None,
            completeness_score=score,
        )

        if issues:
            state.status = WorkflowStatus.FAILED
        elif needs_rev:
            state.status = WorkflowStatus.AWAITING_REVIEW
            await self.call_mcp("notification_system", {
                "action": "flag_for_review",
                "workflow_id": state.workflow_id,
                "reason": "; ".join(review_reasons),
            })
        else:
            state.status = WorkflowStatus.COMPLETED

        state.current_agent = None
        return state

    def _describe_output(self, state):
        v = state.validation
        return f"valid={v.is_valid} score={v.completeness_score:.0%} review={v.requires_human_review}" if v else "none"
