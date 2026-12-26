"""Doctor Assignment Agent — fetches real doctors from DB via MCP."""
from models.schemas import WorkflowState, DoctorAssignment
from agents.base import BaseAgent


class DoctorAssignmentAgent(BaseAgent):
    name = "doctor_assignment_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        if not state.triage_result:
            raise ValueError("Triage result required")

        spec = state.triage_result.recommended_specialization
        urgency = state.triage_result.urgency

        resp = await self.call_mcp("scheduling_system", {
            "action": "get_doctors",
            "specialization": spec,
        })

        if not resp.success or not resp.data:
            resp = await self.call_mcp("scheduling_system", {
                "action": "get_doctors",
                "specialization": "general",
            })

        doctors = resp.data or []
        if not doctors:
            raise ValueError("No doctors available")

        # Sort: emergency → most experienced first
        doctors.sort(key=lambda d: d.get("experience_yrs", 0), reverse=(urgency == "emergency"))
        selected = doctors[0]

        slots = selected.get("available_slots", [])
        avail_str = ", ".join(f"{s['date']} {s['time']}" for s in slots[:3]) or "To be confirmed"

        state.doctor_assignment = DoctorAssignment(
            doctor_id=selected["id"],
            doctor_name=selected["name"],
            specialization=selected["specialization"],
            availability=avail_str,
            reason=f"Matched {spec} specialist with {selected.get('experience_yrs',0)} yrs experience",
        )
        return state

    def _describe_output(self, state):
        d = state.doctor_assignment
        return f"{d.doctor_name} ({d.specialization})" if d else "none"
