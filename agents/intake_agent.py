"""Patient Intake Agent — uses Ollama for NLP extraction, falls back to regex."""
import re
from typing import List
from models.schemas import WorkflowState, PatientData
from agents.base import BaseAgent
from agents.ollama_client import call_llm_json

SYMPTOM_KW = [
    "pain","ache","fever","cough","breathe","breathing","chest","head","headache",
    "nausea","vomit","dizzy","dizziness","fatigue","tired","swelling","rash",
    "bleeding","injury","fracture","broken","burn","unconscious","seizure",
    "allergy","asthma","diabetes","pressure","heart","palpitation","stroke",
    "paralysis","vision","hearing","throat","stomach","abdomen","back",
    "shoulder","knee","ankle","wrist","numbness","tingling","cold","flu",
    "infection","inflammation","anxiety","depression","insomnia",
]


class PatientIntakeAgent(BaseAgent):
    name = "patient_intake_agent"

    async def execute(self, state: WorkflowState) -> WorkflowState:
        instruction = state.instruction
        lower = instruction.lower()

        # Rule-based symptom extraction (always runs)
        found = list({kw for kw in SYMPTOM_KW if kw in lower})

        # Try name extraction
        m = re.search(r"(?:my name is|i am|i'm|patient[:\s]+)\s*([A-Z][a-z]+(?: [A-Z][a-z]+)?)", instruction)
        name_fallback = m.group(1) if m else None

        # Try Ollama
        parsed = await call_llm_json(
            prompt=f"""Extract medical info from this patient request.

Request: "{instruction}"

Return JSON:
{{
  "name": "patient name or null",
  "symptoms": ["symptom1", "symptom2"],
  "description": "one sentence clinical summary"
}}""",
            system="You are a medical intake assistant. Return valid JSON only. No extra text.",
            max_tokens=200,
        )

        # Explicit fields supplied by the API are authoritative. Do not let an
        # LLM response erase name/age/contact entered by the user.
        existing = state.patient_data
        parsed_symptoms = parsed.get("symptoms") if isinstance(parsed.get("symptoms"), list) else None
        parsed_name = parsed.get("name") if isinstance(parsed.get("name"), str) else None
        parsed_description = parsed.get("description") if isinstance(parsed.get("description"), str) else None

        symptoms = parsed_symptoms or found or ["unspecified complaint"]
        name = (
            existing.name if existing and existing.name and existing.name != "Unknown Patient"
            else parsed_name or name_fallback or "Unknown Patient"
        )
        description = (
            parsed_description or
            (existing.description if existing and existing.description else instruction[:200])
        )

        # Keep the original patient id when the request already supplied patient data.
        patient_kwargs = {
            "name": name,
            "symptoms": list(dict.fromkeys(str(x).strip() for x in symptoms if str(x).strip())),
            "description": description,
            "age": existing.age if existing else None,
            "contact": existing.contact if existing else None,
        }
        if existing:
            patient_kwargs["patient_id"] = existing.patient_id
        patient = PatientData(**patient_kwargs)

        # Persist via MCP (real DB row)
        resp = await self.call_mcp("patient_database", {
            "action": "store_patient",
            "patient_id": patient.patient_id,
            "data": {**patient.model_dump(mode="json"), "workflow_id": state.workflow_id},
        })
        if not resp.success:
            raise RuntimeError(f"Patient persistence failed: {resp.error}")

        state.patient_data = patient
        return state

    def _describe_output(self, state):
        if state.patient_data:
            s = state.patient_data.symptoms
            return f"Extracted {len(s)} symptoms: {', '.join(s[:4])}"
        return "No patient data"
