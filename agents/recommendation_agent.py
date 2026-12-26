"""AI Recommendation Agent — safe, actionable care-pathway guidance after triage."""
from models.schemas import WorkflowState, AIRecommendation, UrgencyLevel
from agents.base import BaseAgent
from agents.ollama_client import call_llm_json
from db.store import WorkflowStore

class AIRecommendationAgent(BaseAgent):
    name = "ai_recommendation_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        if not state.patient_data or not state.triage_result:
            raise ValueError("Patient and triage data required before recommendation")
        triage = state.triage_result
        symptoms = state.patient_data.symptoms or []
        urgency = triage.urgency.value if hasattr(triage.urgency, "value") else str(triage.urgency)

        if urgency == UrgencyLevel.EMERGENCY.value:
            title, priority = "Urgent evaluation recommended", "urgent"
            actions = ["Seek immediate in-person medical evaluation for the reported symptoms.", "If symptoms are severe, rapidly worsening, or life-threatening, contact local emergency services.", "Do not rely on this application for emergency diagnosis or treatment decisions."]
            questions = ["When did the symptoms start?", "Are symptoms worsening or associated with fainting, severe breathlessness, or heavy bleeding?"]
        elif urgency == UrgencyLevel.MODERATE.value:
            title, priority = "Prompt specialist evaluation recommended", "high"
            actions = [f"Arrange a timely evaluation with a {triage.recommended_specialization} clinician.", "Track symptom duration, triggers, severity, and changes before the visit.", "Bring current medications, allergies, and relevant prior reports to the appointment."]
            questions = ["How long have the symptoms been present?", "What makes the symptoms better or worse?"]
        else:
            title, priority = "Routine care pathway recommended", "standard"
            actions = [f"Consider a routine consultation with a {triage.recommended_specialization} clinician if symptoms persist.", "Monitor symptom frequency, severity, and triggers.", "Seek earlier care if symptoms become severe or new warning signs appear."]
            questions = ["How frequently do the symptoms occur?", "Have there been recent changes in medication, lifestyle, or health history?"]

        summary = f"Based on the triage pathway ({urgency}) and recommended specialization ({triage.recommended_specialization}), the system suggests these next-care steps."
        rationale = f"Triage confidence is {triage.confidence:.0%}; matched signals: {', '.join(triage.keywords_found[:4]) or 'none'}."
        source, confidence = "rule-based", min(0.95, max(0.70, triage.confidence))

        parsed = await call_llm_json(
            prompt=f"Create a concise healthcare care-pathway recommendation. Do not diagnose, prescribe, or invent tests/medications. Align with the supplied urgency and specialty.\nPatient complaint: {state.instruction}\nSymptoms: {symptoms}\nUrgency: {urgency}\nSpecialization: {triage.recommended_specialization}\nReturn JSON with: title, summary, priority (urgent|high|standard), recommended_actions (3 strings), questions_to_discuss (2 strings), rationale, confidence (0-1).",
            system="You are a cautious healthcare workflow assistant. Provide navigation and preparation guidance only, never a diagnosis or treatment prescription. For emergency cases, prioritize immediate in-person care. Return JSON only.", max_tokens=350)
        if parsed:
            if isinstance(parsed.get("title"), str) and parsed["title"].strip(): title = parsed["title"].strip()
            if isinstance(parsed.get("summary"), str) and parsed["summary"].strip(): summary = parsed["summary"].strip()
            if parsed.get("priority") in ("urgent", "high", "standard"): priority = parsed["priority"]
            if isinstance(parsed.get("recommended_actions"), list) and parsed["recommended_actions"]: actions = [str(x) for x in parsed["recommended_actions"][:4]]
            if isinstance(parsed.get("questions_to_discuss"), list) and parsed["questions_to_discuss"]: questions = [str(x) for x in parsed["questions_to_discuss"][:3]]
            if isinstance(parsed.get("rationale"), str) and parsed["rationale"].strip(): rationale = parsed["rationale"].strip()
            try: confidence = max(0.0, min(1.0, float(parsed.get("confidence", confidence))))
            except (TypeError, ValueError): pass
            source = "ollama"

        # Emergency safety content is deterministic and cannot be softened by an LLM.
        if urgency == UrgencyLevel.EMERGENCY.value:
            title = "Immediate emergency assessment required"
            priority = "urgent"
            actions = [
                "Escalate immediately to the hospital emergency team for in-person assessment.",
                "If the patient is outside a hospital and symptoms may be life-threatening, contact local emergency services now.",
                "Do not use routine appointment booking or this application to delay emergency care.",
            ]
            confidence = max(confidence, triage.confidence)
            source = "rule-based-safety-override"

        state.ai_recommendation = AIRecommendation(title=title, summary=summary, priority=priority,
            recommended_actions=actions, questions_to_discuss=questions, rationale=rationale, confidence=confidence, source=source)
        await WorkflowStore.save_recommendation(state.workflow_id, state.ai_recommendation.model_dump(mode="json"), state.patient_data.patient_id)
        return state

    def _describe_output(self, state):
        r = state.ai_recommendation
        return f"{r.priority} | {r.confidence:.0%} | {r.source}" if r else "none"
