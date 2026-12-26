"""Triage Agent — rule-based first, then Ollama refines if available."""
from models.schemas import WorkflowState, TriageResult, UrgencyLevel
from agents.base import BaseAgent
from agents.ollama_client import call_llm_json

EMERGENCY_KW = {
    "chest pain","heart attack","stroke","unconscious","unresponsive","seizure","can't breathe","difficulty breathing","shortness of breath","severe shortness of breath",
    "cannot breathe","breathing difficulty","breathing issues","severe pain",
    "heavy bleeding","paralysis","overdose","poisoning","choking","anaphylaxis",
    "palpitation","cardiac","pulmonary","collapsed","fainting","critical",
    "accident","trauma","fracture head","loss of consciousness",
}
MODERATE_KW = {
    "fever","infection","moderate pain","injury","fracture","broken bone",
    "sprain","allergic","persistent cough","vomiting","dizziness","migraine",
    "high blood pressure","diabetes","asthma","rash","swelling","inflammation",
    "dehydration","back pain","joint pain","anxiety attack",
}
SPEC_MAP = {
    "chest":"cardiology","heart":"cardiology","cardiac":"cardiology","palpitation":"cardiology",
    "breathing":"pulmonology","lung":"pulmonology","asthma":"pulmonology","breathe":"pulmonology",
    "head":"neurology","migraine":"neurology","seizure":"neurology","stroke":"neurology","numbness":"neurology",
    "stomach":"gastroenterology","abdomen":"gastroenterology","nausea":"gastroenterology","vomit":"gastroenterology",
    "bone":"orthopedics","fracture":"orthopedics","joint":"orthopedics","knee":"orthopedics","back":"orthopedics",
}


class TriageAgent(BaseAgent):
    name = "triage_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        if not state.patient_data:
            raise ValueError("Patient data required before triage")

        text = (state.instruction + " " + " ".join(state.patient_data.symptoms)).lower()

        # Rule-based
        em_hits = [kw for kw in EMERGENCY_KW if kw in text]
        mo_hits  = [kw for kw in MODERATE_KW  if kw in text]

        if em_hits:
            rule_urgency = UrgencyLevel.EMERGENCY
            confidence   = min(0.95, 0.70 + len(em_hits) * 0.05)
        elif mo_hits:
            rule_urgency = UrgencyLevel.MODERATE
            confidence   = min(0.85, 0.60 + len(mo_hits) * 0.05)
        else:
            rule_urgency = UrgencyLevel.ROUTINE
            confidence   = 0.70

        # Specialization from rules
        spec = "general"
        for kw, s in SPEC_MAP.items():
            if kw in text:
                spec = s
                break

        reasoning = f"Rule-based: matched {'emergency' if em_hits else 'moderate' if mo_hits else 'no'} keywords: {(em_hits+mo_hits)[:3]}"

        # Try Ollama for refinement
        parsed = await call_llm_json(
            prompt=f"""Classify this medical case urgency.

Patient complaint: "{state.instruction}"
Extracted symptoms: {state.patient_data.symptoms}
Rule-based classification: {rule_urgency}

Return JSON:
{{
  "urgency": "emergency|moderate|routine",
  "confidence": 0.0-1.0,
  "reasoning": "brief clinical reasoning",
  "specialization": "cardiology|neurology|pulmonology|gastroenterology|orthopedics|general"
}}""",
            system="You are an emergency triage physician. Classify urgency conservatively — when in doubt, escalate. Return valid JSON only.",
            max_tokens=200,
        )

        if parsed:
            u = parsed.get("urgency","").lower()
            if u in ("emergency","moderate","routine"):
                # Only downgrade if confident; never ignore emergency signals
                if u == "emergency" or rule_urgency != UrgencyLevel.EMERGENCY:
                    rule_urgency = UrgencyLevel(u)
            try:
                confidence = max(0.0, min(1.0, float(parsed.get("confidence", confidence))))
            except (TypeError, ValueError):
                confidence = confidence
            if isinstance(parsed.get("reasoning"), str) and parsed.get("reasoning").strip():
                reasoning = parsed["reasoning"].strip()
            parsed_spec = parsed.get("specialization")
            if isinstance(parsed_spec, str) and parsed_spec.strip():
                candidate_spec = parsed_spec.strip().lower()
                if candidate_spec in SPEC_MAP.values() or candidate_spec == "general":
                    spec = candidate_spec

        state.triage_result = TriageResult(
            urgency=rule_urgency,
            confidence=confidence,
            reasoning=reasoning,
            keywords_found=em_hits + mo_hits,
            recommended_specialization=spec,
        )
        return state

    def _describe_output(self, state):
        t = state.triage_result
        return f"{t.urgency} | {t.recommended_specialization} | {t.confidence:.0%}" if t else "none"
