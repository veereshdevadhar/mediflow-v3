"""Escalate-only triage signal rules. These can raise attention, never lower a clinician's priority.
Thresholds are illustrative development defaults (env-configurable) and are not approved clinical limits."""
import os

EMERGENCY_TERMS = ["chest pain", "chest tightness", "chest pressure", "difficulty breathing", "difficulty in breathing", "trouble breathing",
    "can't breathe", "cannot breathe", "breathless", "shortness of breath", "dyspnea", "dyspnoea", "unconscious", "unresponsive", "collapsed",
    "syncope", "fainted", "stroke", "facial droop", "slurred speech", "seizure", "convulsion", "severe bleeding", "heavy bleeding",
    "anaphylaxis", "swelling of the throat", "overdose", "suicidal", "vomiting blood", "coughing blood"]
URGENT_TERMS = ["high fever", "persistent vomiting", "severe pain", "abdominal pain", "fracture", "deep cut", "burn", "wheez", "dizziness",
    "palpitations", "dehydration", "blood in stool", "blood in urine", "confusion", "pregnan"]

def _f(name, default): return float(os.getenv(name, default))
def _num(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def evaluate(symptoms, vitals):
    text = " ".join(symptoms or []).lower(); v = vitals or {}
    signals, flags = [], []
    hit = [t for t in EMERGENCY_TERMS if t in text]
    if hit:
        flags.append("symptom_requires_immediate_human_assessment")
        signals.append({"level": "emergency", "kind": "symptom", "detail": "Reported: " + ", ".join(hit)})
    spo2, sbp, hr, rr, temp = (_num(v.get(k)) for k in ("spo2", "systolic_bp", "heart_rate", "respiratory_rate", "temperature"))
    if spo2 is not None and spo2 < _f("TRIAGE_LOW_SPO2_THRESHOLD", "90"):
        flags.append("oxygen_saturation_below_configured_threshold"); signals.append({"level": "emergency", "kind": "vital", "detail": f"SpO₂ {spo2:g}% is below the configured threshold"})
    elif spo2 is not None and spo2 < _f("TRIAGE_BORDERLINE_SPO2_THRESHOLD", "94"):
        signals.append({"level": "urgent", "kind": "vital", "detail": f"SpO₂ {spo2:g}% is borderline"})
    if sbp is not None and sbp < _f("TRIAGE_LOW_SYSTOLIC_BP_THRESHOLD", "90"):
        flags.append("systolic_pressure_below_configured_threshold"); signals.append({"level": "emergency", "kind": "vital", "detail": f"Systolic BP {sbp:g} mmHg is below the configured threshold"})
    if hr is not None and (hr < _f("TRIAGE_LOW_HEART_RATE", "40") or hr > _f("TRIAGE_HIGH_HEART_RATE", "150")):
        flags.append("heart_rate_outside_configured_range"); signals.append({"level": "emergency", "kind": "vital", "detail": f"Heart rate {hr:g} bpm is outside the configured range"})
    elif hr is not None and hr > _f("TRIAGE_ELEVATED_HEART_RATE", "120"):
        signals.append({"level": "urgent", "kind": "vital", "detail": f"Heart rate {hr:g} bpm is elevated"})
    if rr is not None and (rr < _f("TRIAGE_LOW_RESP_RATE", "8") or rr > _f("TRIAGE_HIGH_RESP_RATE", "30")):
        flags.append("respiratory_rate_outside_configured_range"); signals.append({"level": "emergency", "kind": "vital", "detail": f"Respiratory rate {rr:g}/min is outside the configured range"})
    elif rr is not None and rr > _f("TRIAGE_ELEVATED_RESP_RATE", "24"):
        signals.append({"level": "urgent", "kind": "vital", "detail": f"Respiratory rate {rr:g}/min is elevated"})
    if temp is not None and temp >= _f("TRIAGE_HIGH_TEMPERATURE", "40"):
        flags.append("temperature_outside_configured_range"); signals.append({"level": "emergency", "kind": "vital", "detail": f"Temperature {temp:g}°C is very high"})
    elif temp is not None and temp >= _f("TRIAGE_FEVER_TEMPERATURE", "38.5"):
        signals.append({"level": "urgent", "kind": "vital", "detail": f"Temperature {temp:g}°C indicates fever"})
    for t in URGENT_TERMS:
        if t in text and not hit:
            signals.append({"level": "urgent", "kind": "symptom", "detail": f"Reported: {t}"})
    level = "emergency_escalation" if flags else ("urgent" if any(s["level"] == "urgent" for s in signals) else None)
    return {"emergency_flags": flags, "signals": signals, "suggested_acuity": level}

ORDER = {"needs_assessment": 0, "routine": 1, "urgent": 2, "emergency": 3, "emergency_escalation": 3}

def suggestion(symptoms, vitals, assigned=None):
    r = evaluate(symptoms, vitals); sug = r["suggested_acuity"]
    assigned_rank = ORDER.get(assigned or "needs_assessment", 0)
    raises = bool(sug) and ORDER[sug] > assigned_rank
    n = len(r["signals"])
    return {"suggested_acuity": sug, "signals": r["signals"], "emergency_flags": r["emergency_flags"],
        "signal_count": n, "signal_strength": "none" if n == 0 else "single signal" if n == 1 else "multiple signals",
        "would_raise_assigned_priority": raises, "can_only_escalate": True, "requires_human_decision": True,
        "method": "rule-based signals", "notice": "Decision support only. It can raise attention but never lowers a priority you set, and it is not a probability or a diagnosis. A qualified clinician decides."}
