#!/usr/bin/env python3
"""
MediFlow v3 — CLI demo runner
Runs the full pipeline and prints results. No web server needed.
Usage: python run_demo.py ["your symptom description"]
"""
import asyncio, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./demo_run.db")
os.environ.setdefault("MEDIFLOW_SEED_SAMPLE_DATA", "true")

INSTRUCTION = sys.argv[1] if len(sys.argv) > 1 else "I have chest pain and breathing issues"


async def main():
    from db.store import init_db, WorkflowStore
    from mcp.registry import mcp_registry
    from models.schemas import WorkflowState
    from agents.orchestrator import run_pipeline
    from agents.ollama_client import check_ollama_available

    print("\n" + "═"*62)
    print("  ⚕  MediFlow v3 — Integrated Hospital Operations Demo")
    print("═"*62)

    await init_db()
    mcp_registry.initialize()

    ollama_ok = await check_ollama_available()
    if ollama_ok:
        import os as _os
        model = _os.getenv("OLLAMA_MODEL", "llama3")
        print(f"  AI Engine : Ollama ({model}) ✓")
    else:
        print("  AI Engine : Rule-based fallback (Ollama not detected)")
        print("  Tip       : Run 'ollama pull llama3' to enable full LLM mode")

    print(f"\n  Request   : \"{INSTRUCTION}\"")
    print("\n  Starting pipeline...\n")

    state = WorkflowState(instruction=INSTRUCTION)
    await WorkflowStore.create(state.workflow_id, state.instruction, state.model_dump(mode="json"))

    result = await run_pipeline(state)

    print("\n" + "─"*62)
    print(f"  Workflow  : {result.workflow_id}")
    print(f"  Status    : {result.status.upper()}")
    print("─"*62)

    if result.patient_data:
        p = result.patient_data
        print(f"\n  Patient   : {p.name}")
        print(f"  Symptoms  : {', '.join(p.symptoms)}")

    if result.triage_result:
        t = result.triage_result
        print(f"\n  Triage    : {t.urgency.upper()}  ({t.confidence:.0%} confidence)")
        print(f"  Specialty : {t.recommended_specialization}")
        print(f"  Reasoning : {t.reasoning[:100]}")

    if result.doctor_assignment:
        d = result.doctor_assignment
        print(f"\n  Doctor    : {d.doctor_name}")
        print(f"  Dept      : {d.specialization}")
        print(f"  Slots     : {d.availability}")

    if result.appointment:
        a = result.appointment
        marker = "[EMERGENCY ESCALATION — NO OPD BOOKING]" if a.status == "escalation_required" else "[SAVED TO DB]"
        print(f"\n  Appt ID   : {a.appointment_id}  {marker}")
        print(f"  DateTime  : {a.date_time}")
        print(f"  Location  : {a.location}")

    if result.medical_record:
        r = result.medical_record
        print(f"\n  Record    : {r.record_id}  [SAVED TO DB]")
        print(f"  Summary   : {r.summary[:120]}...")

    if result.validation:
        v = result.validation
        print(f"\n  Validated : {'✓ PASS' if v.is_valid else '✗ ISSUES'}")
        print(f"  Complete  : {v.completeness_score:.0%}")
        if v.requires_human_review:
            print(f"  Review    : ⚠  {v.review_reason}")

    print(f"\n  Agent steps ({len(result.agent_logs)}):")
    for log in result.agent_logs:
        sym = "✓" if log.status == "completed" else "✗" if log.status == "failed" else "?"
        dur = f"{log.duration_ms}ms" if log.duration_ms else ""
        print(f"    {sym}  {log.agent_name:<35} {dur}")

    print("\n" + "═"*62)
    print("  Data persisted to: demo_run.db")
    print("  Start UI with:   uvicorn main:app --port 8000 --reload")
    print("                   cd frontend && npm run dev")
    print("═"*62 + "\n")

if __name__ == "__main__":
    asyncio.run(main())
