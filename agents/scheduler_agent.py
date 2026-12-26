"""Scheduler Agent — books a real slot row in the slots table via MCP."""
from datetime import datetime, timedelta
from models.schemas import WorkflowState, AppointmentDetails, UrgencyLevel
from agents.base import BaseAgent


class SchedulerAgent(BaseAgent):
    name = "scheduler_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        if not state.doctor_assignment:
            raise ValueError("Doctor assignment required")

        urgency   = (state.triage_result.urgency if state.triage_result else "routine")
        doctor_id = state.doctor_assignment.doctor_id
        patient_id = state.patient_data.patient_id if state.patient_data else "unknown"

        # Safety gate: an emergency must never be converted into a routine appointment.
        # The workflow is handed to a human emergency team instead of booking an OPD slot.
        if urgency == UrgencyLevel.EMERGENCY or urgency == "emergency":
            apt = AppointmentDetails(
                appointment_id=f"ESC-{state.workflow_id}",
                doctor_id=doctor_id,
                doctor_name=state.doctor_assignment.doctor_name,
                date_time="Immediate in-person emergency escalation",
                slot="Human escalation required",
                location="Emergency Department",
                status="escalation_required",
            )
            notify = await self.call_mcp("notification_system", {
                "action": "send_notification",
                "workflow_id": state.workflow_id,
                "recipient": "Emergency Department / triage lead",
                "channel": "internal",
                "message": f"Immediate human emergency assessment required for workflow {state.workflow_id}. Routine OPD booking was intentionally bypassed.",
            })
            if not notify.success:
                raise RuntimeError(f"Emergency escalation notification failed: {notify.error}")
            state.appointment = apt
            return state

        # Get availability from real DB for non-emergency pathways.
        resp = await self.call_mcp("scheduling_system", {
            "action": "get_availability",
            "doctor_id": doctor_id,
        })
        if not resp.success:
            raise ValueError(f"Availability lookup failed: {resp.error}")
        available = resp.data.get("available_slots", []) if resp.data else []

        # Pick slot based on urgency
        if urgency == UrgencyLevel.EMERGENCY or urgency == "emergency":
            slot_info = available[0] if available else None
        elif urgency == UrgencyLevel.MODERATE or urgency == "moderate":
            slot_info = available[0] if available else None
        else:
            slot_info = available[2] if len(available) > 2 else (available[0] if available else None)

        # Book the slot in DB
        book_params = {
            "action": "book_slot",
            "doctor_id": doctor_id,
            "patient_id": patient_id,
        }
        if slot_info:
            book_params["slot_id"] = slot_info["slot_id"]

        book_resp = await self.call_mcp("scheduling_system", book_params)
        if not book_resp.success:
            raise ValueError(f"Booking failed: {book_resp.error}")

        booking = book_resp.data
        apt = AppointmentDetails(
            appointment_id=booking["appointment_id"],
            doctor_id=doctor_id,
            doctor_name=state.doctor_assignment.doctor_name,
            date_time=f"{booking['date']} {booking['slot']}",
            slot=booking["slot"],
        )

        # Persist appointment record
        save_resp = await self.call_mcp("scheduling_system", {
            "action": "save_appointment",
            "appointment_id": apt.appointment_id,
            "workflow_id": state.workflow_id,
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "doctor_name": apt.doctor_name,
            "date": booking["date"],
            "time": booking["slot"],
        })
        if not save_resp.success:
            raise ValueError(f"Appointment persistence failed: {save_resp.error}")

        # Notification persisted in DB
        patient_name = state.patient_data.name if state.patient_data else "Patient"
        notify_resp = await self.call_mcp("notification_system", {
            "action": "send_notification",
            "workflow_id": state.workflow_id,
            "recipient": patient_name,
            "channel": "sms",
            "message": (
                f"Dear {patient_name}, your appointment is confirmed with "
                f"{apt.doctor_name} on {booking['date']} at {booking['slot']}. "
                f"Ref: {apt.appointment_id}"
            ),
        })
        if not notify_resp.success:
            raise ValueError(f"Notification persistence failed: {notify_resp.error}")

        state.appointment = apt
        return state

    def _describe_output(self, state):
        a = state.appointment
        return f"{a.appointment_id} — {a.date_time}" if a else "none"
