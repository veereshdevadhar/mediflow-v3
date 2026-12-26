"""End-to-end tests for the v3.3 features, driven through the real FastAPI app and database."""
import os, uuid, json
from datetime import datetime, timedelta
import pytest
from fastapi.testclient import TestClient

CREDS = {"admin": ("admin@mediflow.local", "Admin@123"), "doctor": ("doctor@mediflow.local", "Doctor@123"), "nurse": ("nurse@mediflow.local", "Nurse@123"),
         "reception": ("reception@mediflow.local", "Reception@123"), "lab": ("lab@mediflow.local", "Lab@123"), "pharmacy": ("pharmacy@mediflow.local", "Pharmacy@123")}

@pytest.fixture(scope="module")
def client():
    from main import app
    with TestClient(app) as c: yield c

@pytest.fixture(scope="module")
def H(client):
    out = {}
    for role, (e, p) in CREDS.items():
        r = client.post("/api/v1/auth/login", json={"email": e, "password": p}); assert r.status_code == 200, r.text
        out[role] = {"Authorization": "Bearer " + r.json()["access_token"]}
    return out

def mk_patient(client, H, **extra):
    body = {"first_name": "T" + uuid.uuid4().hex[:6], "last_name": "Tester", "dob": "1985-04-12", "sex": "female", "phone": "+9198" + str(uuid.uuid4().int)[:8], **extra}
    r = client.post("/api/v1/patients", json=body, headers=H["doctor"]); assert r.status_code in (200, 201), r.text
    return r.json()

def slot(minutes=60 * 48):
    return (datetime.now() + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M")

# ---------------------------------------------------------------- appointments
def test_appointments_create_conflict_reschedule_cancel(client, H):
    p = mk_patient(client, H); p2 = mk_patient(client, H)
    doc = client.get("/api/v1/appointments/doctors", headers=H["reception"]).json()[0]
    t = slot(60 * 72)
    r = client.post("/api/v1/appointments", json={"patient_id": p["id"], "doctor_id": doc["id"], "scheduled_at": t, "reason": "review"}, headers=H["reception"]); assert r.status_code == 200, r.text
    a = r.json(); assert a["status"] == "scheduled" and a["doctor_name"] == doc["name"]
    clash = client.post("/api/v1/appointments", json={"patient_id": p2["id"], "doctor_id": doc["id"], "scheduled_at": t}, headers=H["reception"]); assert clash.status_code == 409
    past = client.post("/api/v1/appointments", json={"patient_id": p["id"], "doctor_id": doc["id"], "scheduled_at": "2020-01-01T10:00"}, headers=H["reception"]); assert past.status_code == 400
    new_t = slot(60 * 73 + 30)
    rs = client.post(f"/api/v1/appointments/{a['id']}/reschedule", json={"scheduled_at": new_t}, headers=H["reception"]); assert rs.status_code == 200
    assert rs.json()["reschedule_count"] == 1 and rs.json()["previous_scheduled_at"] == t
    # the freed slot can now be booked by someone else
    assert client.post("/api/v1/appointments", json={"patient_id": p2["id"], "doctor_id": doc["id"], "scheduled_at": t}, headers=H["reception"]).status_code == 200
    c = client.post(f"/api/v1/appointments/{a['id']}/cancel", json={"reason": "patient asked"}, headers=H["reception"]); assert c.json()["status"] == "cancelled"
    assert client.post(f"/api/v1/appointments/{a['id']}/reschedule", json={"scheduled_at": slot(5000)}, headers=H["reception"]).status_code == 409
    assert client.get("/api/v1/appointments", headers=H["lab"]).status_code == 403

def test_appointment_check_in_creates_queue_ticket(client, H):
    p = mk_patient(client, H); when = datetime.now() + timedelta(minutes=8)
    if when.date() != datetime.now().date(): pytest.skip("too close to midnight")
    a = client.post("/api/v1/appointments", json={"patient_id": p["id"], "scheduled_at": when.strftime("%Y-%m-%dT%H:%M"), "department": "Cardiology"}, headers=H["reception"]).json()
    r = client.post(f"/api/v1/appointments/{a['id']}/check-in", headers=H["reception"]); assert r.status_code == 200 and r.json()["token"] >= 1
    assert client.post(f"/api/v1/appointments/{a['id']}/check-in", headers=H["reception"]).status_code == 409
    q = client.get("/api/v1/queue", headers=H["reception"]).json(); assert any(x["appointment_id"] == a["id"] for x in q)

# ---------------------------------------------------------------- bed transfer
def test_bed_transfer(client, H):
    p = mk_patient(client, H)
    adm = client.post("/api/v1/admissions", json={"patient_id": p["id"], "ward": "General Ward"}, headers=H["nurse"]).json()
    assert client.post("/api/v1/admissions", json={"patient_id": p["id"], "ward": "General Ward"}, headers=H["nurse"]).status_code == 409   # duplicate guard
    beds = client.get("/api/v1/beds", headers=H["nurse"]).json()
    gw = next(b for b in beds if b["ward"] == "General Ward" and b["status"] == "available")
    assert client.post(f"/api/v1/admissions/{adm['id']}/assign-bed", json={"bed_id": gw["id"]}, headers=H["nurse"]).status_code == 200
    icu = next(b for b in beds if b["ward"] == "ICU" and b["status"] == "available")
    assert client.post(f"/api/v1/admissions/{adm['id']}/transfer", json={"bed_id": icu["id"], "reason": "needs monitoring"}, headers=H["reception"]).status_code == 403
    r = client.post(f"/api/v1/admissions/{adm['id']}/transfer", json={"bed_id": icu["id"], "reason": "needs monitoring"}, headers=H["nurse"]); assert r.status_code == 200, r.text
    assert r.json()["to_ward"] == "ICU"
    now = {b["id"]: b for b in client.get("/api/v1/beds", headers=H["nurse"]).json()}
    assert now[gw["id"]]["status"] == "cleaning" and now[icu["id"]]["status"] == "occupied"
    assert client.post(f"/api/v1/admissions/{adm['id']}/transfer", json={"bed_id": icu["id"], "reason": "again"}, headers=H["nurse"]).status_code == 409
    other = next(b for b in beds if b["ward"] == "ICU" and b["status"] == "available" and b["id"] != icu["id"])
    taken = client.post(f"/api/v1/admissions/{adm['id']}/transfer", json={"bed_id": gw["id"], "reason": "back"}, headers=H["nurse"]); assert taken.status_code == 409   # cleaning bed unavailable
    hist = client.get(f"/api/v1/admissions/{adm['id']}/transfers", headers=H["nurse"]).json(); assert len(hist) == 1 and hist[0]["to_bed"] == icu["bed_number"]

# ---------------------------------------------------------------- inventory + lookup
def test_inventory_create_alerts_lookup(client, H):
    name = "Testmed" + uuid.uuid4().hex[:5]
    good = {"name": name, "strength": "10 mg", "batch_number": "B1", "quantity": 50, "reorder_level": 10, "expiry_date": (datetime.now() + timedelta(days=400)).strftime("%Y-%m-%d")}
    assert client.post("/api/v1/inventory", json=good, headers=H["pharmacy"]).status_code == 200
    assert client.post("/api/v1/inventory", json=good, headers=H["pharmacy"]).status_code == 409
    assert client.post("/api/v1/inventory", json={**good, "batch_number": "B2", "quantity": -1}, headers=H["pharmacy"]).status_code == 422
    assert client.post("/api/v1/inventory", json={**good, "batch_number": "B3", "expiry_date": "31/12/2030"}, headers=H["pharmacy"]).status_code == 400
    assert client.post("/api/v1/inventory", json={**good, "batch_number": "B4"}, headers=H["nurse"]).status_code == 403
    client.post("/api/v1/inventory", json={**good, "batch_number": "OLD", "quantity": 5, "expiry_date": "2020-01-31"}, headers=H["pharmacy"])
    client.post("/api/v1/inventory", json={**good, "batch_number": "SOON", "expiry_date": (datetime.now() + timedelta(days=20)).strftime("%Y-%m-%d")}, headers=H["pharmacy"])
    al = client.get("/api/v1/inventory/alerts", headers=H["pharmacy"]).json()
    assert any(i["name"] == name and i["batch_number"] == "OLD" for i in al["expired"]) and any(i["name"] == name and i["batch_number"] == "SOON" for i in al["expiring_soon"])
    lk = client.get("/api/v1/medications/lookup", params={"q": name[:9]}, headers=H["nurse"]).json()
    g = next(x for x in lk["results"] if x["name"] == name); assert g["total_quantity"] == 105 and g["dispensable_quantity"] == 100
    assert client.get("/api/v1/medications/lookup", params={"q": "a"}, headers=H["nurse"]).status_code == 400
    inv = client.get("/api/v1/inventory", headers=H["pharmacy"]).json(); assert {"low_stock", "expiry_status"} <= set(inv[0])

# ---------------------------------------------------------------- pharmacist flow
def test_prescription_verify_dispense_flow(client, H):
    name = "Amoxicillin"
    stock = client.post("/api/v1/inventory", json={"name": name + uuid.uuid4().hex[:3], "strength": "250 mg", "batch_number": "RXB", "quantity": 30, "reorder_level": 5, "expiry_date": "2031-01-01"}, headers=H["pharmacy"]).json()
    p = mk_patient(client, H, allergies=["Penicillin"])
    rx = client.post("/api/v1/prescriptions", json={"patient_id": p["id"], "medication": stock["name"], "strength": "250 mg", "dose": "1", "frequency": "tid", "quantity": 10}, headers=H["doctor"]).json()
    assert rx["allergy_warnings"] and "penicillin" in rx["allergy_warnings"][0].lower()
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/pharmacist-review", json={"decision": "verify"}, headers=H["pharmacy"]).status_code == 409   # prescriber first
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/review", json={}, headers=H["doctor"]).status_code == 200
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/review", json={}, headers=H["doctor"]).status_code == 409
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/pharmacist-review", json={"decision": "verify"}, headers=H["doctor"]).status_code == 403
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/dispense", json={}, headers=H["pharmacy"]).status_code == 409                               # not verified yet
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/pharmacist-review", json={"decision": "verify", "note": "ok"}, headers=H["pharmacy"]).json()["status"] == "pharmacist_verified"
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/dispense", json={}, headers=H["pharmacy"]).status_code == 409                               # allergy not acknowledged
    d = client.post(f"/api/v1/prescriptions/{rx['id']}/dispense", json={"acknowledge_allergy_warnings": True}, headers=H["pharmacy"]); assert d.status_code == 200, d.text
    assert d.json()["remaining_quantity"] == 20 and d.json()["status"] == "dispensed"
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/dispense", json={"acknowledge_allergy_warnings": True}, headers=H["pharmacy"]).status_code == 409
    q = client.post("/api/v1/prescriptions", json={"patient_id": p["id"], "medication": "  ", "quantity": 1}, headers=H["doctor"]); assert q.status_code == 400

def test_dispense_rejects_insufficient_stock(client, H):
    nm = "Scarce" + uuid.uuid4().hex[:4]
    client.post("/api/v1/inventory", json={"name": nm, "batch_number": "S", "quantity": 2, "expiry_date": "2031-01-01"}, headers=H["pharmacy"])
    p = mk_patient(client, H)
    rx = client.post("/api/v1/prescriptions", json={"patient_id": p["id"], "medication": nm, "quantity": 5}, headers=H["doctor"]).json()
    client.post(f"/api/v1/prescriptions/{rx['id']}/review", json={}, headers=H["doctor"]); client.post(f"/api/v1/prescriptions/{rx['id']}/pharmacist-review", json={"decision": "verify"}, headers=H["pharmacy"])
    assert client.post(f"/api/v1/prescriptions/{rx['id']}/dispense", json={}, headers=H["pharmacy"]).status_code == 409

# ---------------------------------------------------------------- triage decision support
def test_triage_suggestion_is_escalate_only(client, H):
    r = client.post("/api/v1/triage/suggest", json={"symptoms": ["chest tightness"], "vitals": {}}, headers=H["nurse"]).json()
    assert r["suggested_acuity"] == "emergency_escalation" and r["can_only_escalate"] and r["requires_human_decision"]
    r = client.post("/api/v1/triage/suggest", json={"symptoms": ["cough"], "vitals": {"spo2": 92}, "assigned_acuity": "routine"}, headers=H["nurse"]).json()
    assert r["suggested_acuity"] == "urgent" and r["would_raise_assigned_priority"]
    r = client.post("/api/v1/triage/suggest", json={"symptoms": ["cough"], "vitals": {"spo2": 92}, "assigned_acuity": "emergency"}, headers=H["nurse"]).json()
    assert not r["would_raise_assigned_priority"]
    r = client.post("/api/v1/triage/suggest", json={"symptoms": ["mild headache"], "vitals": {"spo2": 98}}, headers=H["nurse"]).json()
    assert r["suggested_acuity"] is None and r["signal_count"] == 0
    assert client.post("/api/v1/triage/suggest", json={"symptoms": []}, headers=H["pharmacy"]).status_code == 403

def test_triage_creation_catches_chest_tightness_and_nurse_can_register(client, H):
    r = client.post("/api/v1/patients", json={"first_name": "Nurse" + uuid.uuid4().hex[:4], "phone": "+9197" + str(uuid.uuid4().int)[:8]}, headers=H["nurse"]); assert r.status_code in (200, 201), r.text
    t = client.post("/api/v1/triage", json={"patient_id": r.json()["id"], "symptoms": ["chest tightness"], "acuity": "routine"}, headers=H["nurse"]).json()
    assert t["acuity"] == "emergency_escalation" and t["human_escalation_required"]
    a = client.post(f"/api/v1/triage/{t['id']}/acknowledge", json={"reviewer": "SOMEONE ELSE"}, headers=H["doctor"]).json()
    tri = client.get("/api/v1/triage", headers=H["doctor"]).json(); assert next(x for x in tri if x["id"] == t["id"])["assigned_to"] == "Dr. Demo"

# ---------------------------------------------------------------- documentation drafts
def test_soap_header_and_cue_splitting():
    from services.soap import structure
    s, how = structure("S: Cough for 3 days. O: BP 120/80, HR 88. A: Likely viral bronchitis. P: Rest and fluids; review in 1 week.")
    assert s["subjective"].startswith("Cough") and "BP 120/80" in s["objective"] and "viral" in s["assessment"] and "review in 1 week" in s["plan"] and how["plan"] == "header"
    s, how = structure("Patient reports headache since morning. On examination BP 150/95. Advise rest and follow-up in 2 days.")
    assert "headache" in s["subjective"] and "BP 150/95" in s["objective"] and s["plan"].startswith("Advise") and s["assessment"].startswith("Not provided")

def test_documentation_endpoint_and_llm_grounding(client, H, monkeypatch):
    txt = "Cough for 3 days. On examination chest clear, temp 37.2. Advise fluids."
    r = client.post("/api/v1/ai/documentation/draft", json={"text": txt}, headers=H["doctor"]).json()
    assert r["source"] == "rule-based" and "fluids" in r["draft"]["plan"] and r["requires_clinician_review"]
    import routers.ai_assist as ai
    async def good(*a, **k): return {"subjective": "Cough for 3 days.", "objective": "On examination chest clear, temp 37.2.", "assessment": "", "plan": "Advise fluids."}
    monkeypatch.setattr(ai, "llm_json", good)
    r = client.post("/api/v1/ai/documentation/draft", json={"text": txt}, headers=H["doctor"]).json(); assert r["source"].startswith("ollama") and r["grounding_check"] == "passed"
    async def bad(*a, **k): return {"subjective": "Cough for 3 days.", "objective": "temp 39.9", "assessment": "pneumonia with sepsis", "plan": "Start azithromycin 500 mg"}
    monkeypatch.setattr(ai, "llm_json", bad)
    r = client.post("/api/v1/ai/documentation/draft", json={"text": txt}, headers=H["doctor"]).json(); assert r["source"] == "rule-based" and "rejected" in r["grounding_check"] and "pneumonia" not in json.dumps(r["draft"])
    assert client.post("/api/v1/ai/documentation/draft", json={"text": txt}, headers=H["pharmacy"]).status_code == 403

def test_patient_summary_respects_role(client, H):
    p = mk_patient(client, H, allergies=["Latex"], chronic_conditions=["Asthma"])
    client.post("/api/v1/vitals", json={"patient_id": p["id"], "heart_rate": 80, "spo2": 97}, headers=H["nurse"])
    d = client.get(f"/api/v1/ai/patients/{p['id']}/summary", headers=H["doctor"]).json()
    assert "latest_vitals" in d["sections"] and "Latex" in d["summary_text"] and "Asthma" in d["summary_text"] and d["source"] == "compiled from stored records"
    ph = client.get(f"/api/v1/ai/patients/{p['id']}/summary", headers=H["pharmacy"]).json()
    assert "latest_vitals" not in ph["sections"] and "recent_labs" not in ph["sections"] and "recent_prescriptions" in ph["sections"]

def test_discharge_summary_draft_and_follow_up(client, H):
    p = mk_patient(client, H, diagnoses=["Community-acquired pneumonia"])
    adm = client.post("/api/v1/admissions", json={"patient_id": p["id"], "ward": "General Ward"}, headers=H["nurse"]).json()
    assert client.post(f"/api/v1/ai/admissions/{adm['id']}/discharge-summary-draft", headers=H["doctor"]).status_code == 409   # only requested
    bed = next(b for b in client.get("/api/v1/beds", headers=H["nurse"]).json() if b["ward"] == "General Ward" and b["status"] == "available")
    client.post(f"/api/v1/admissions/{adm['id']}/assign-bed", json={"bed_id": bed["id"]}, headers=H["nurse"])
    n = client.post("/api/v1/notes", json={"patient_id": p["id"], "author": "Dr. Demo", "assessment": "Improving on antibiotics", "plan": "Continue oral course"}, headers=H["doctor"]).json()
    client.post(f"/api/v1/notes/{n['id']}/sign", headers=H["doctor"]); assert client.post(f"/api/v1/notes/{n['id']}/sign", headers=H["doctor"]).status_code == 409
    client.post("/api/v1/vitals", json={"patient_id": p["id"], "heart_rate": 90, "spo2": 96}, headers=H["nurse"])
    d = client.post(f"/api/v1/ai/admissions/{adm['id']}/discharge-summary-draft", headers=H["doctor"]); assert d.status_code == 200, d.text
    d = d.json(); assert "Improving on antibiotics" in d["draft_text"] and "pneumonia" in d["draft_text"].lower() and "HR 90" in d["draft_text"] and d["requires_clinician_completion"]
    assert d["sections"]["to_be_completed_by_clinician"]["condition_at_discharge"].startswith("Not provided")
    f = client.post(f"/api/v1/ai/patients/{p['id']}/follow-up-draft", json={"plan_text": "Take the tablets after food and rest."}, headers=H["doctor"]).json()
    assert f["not_sent"] and f["requires_clinician_approval"] and "Take the tablets after food" in f["message"] and p["first_name"] in f["message"]

# ---------------------------------------------------------------- vitals: RR alert + live channel + spoofing
def test_vitals_rr_alert_live_push_and_source_spoofing(client, H):
    p = mk_patient(client, H)
    with client.websocket_connect("/ws/monitor?token=" + H["nurse"]["Authorization"].split()[1]) as ws:
        r = client.post("/api/v1/vitals", json={"patient_id": p["id"], "respiratory_rate": 34, "heart_rate": 80}, headers=H["nurse"]).json()
        assert r["alert_level"] == "critical" and "respiratory_rate_configured_alert" in r["alert_flags"]
        ev = ws.receive_json(); assert ev["event"] == "vitals_recorded" and ev["data"]["id"] == r["id"]
    assert client.post("/api/v1/vitals", json={"patient_id": p["id"], "heart_rate": 70, "source": "device:monitor-gw-01"}, headers=H["nurse"]).status_code == 400
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/monitor?token=" + H["pharmacy"]["Authorization"].split()[1]) as ws2: ws2.receive_json()

# ---------------------------------------------------------------- hardening
def test_partial_update_attachments_and_legacy_rbac(client, H):
    p = mk_patient(client, H, allergies=["Peanuts"])
    r = client.put(f"/api/v1/patients/{p['id']}", json={"first_name": "Renamed"}, headers=H["doctor"]); assert r.status_code == 200 and r.json()["allergies"] == ["Peanuts"]
    exe = client.post("/api/v1/attachments", params={"patient_id": p["id"]}, files={"file": ("x.pdf", b"MZ\x90\x00 fake exe", "application/pdf")}, headers=H["lab"]); assert exe.status_code == 415
    ok = client.post("/api/v1/attachments", params={"patient_id": p["id"]}, files={"file": ("x.pdf", b"%PDF-1.4 real-ish", "application/pdf")}, headers=H["lab"]); assert ok.status_code == 200, ok.text
    assert client.get(f"/api/v1/attachments/{ok.json()['id']}/download", headers=H["reception"]).status_code == 403
    assert client.get(f"/api/v1/attachments/{ok.json()['id']}/download", headers=H["doctor"]).status_code == 200
    for path in ("/records", "/notifications", "/recommendations", "/appointments"): assert client.get(path, headers=H["pharmacy"]).status_code == 403

def test_failed_logins_are_audited_and_throttle_is_per_account(client, H):
    for _ in range(9): client.post("/api/v1/auth/login", json={"email": "victim@mediflow.local", "password": "wrong"})
    assert client.post("/api/v1/auth/login", json={"email": "victim@mediflow.local", "password": "wrong"}).status_code == 429
    assert client.post("/api/v1/auth/login", json={"email": CREDS["admin"][0], "password": CREDS["admin"][1]}).status_code == 200
    assert any(e["action"] == "auth.login_failed" for e in client.get("/api/v1/audit", headers=H["admin"]).json())

# ---------------------------------------------------------------- migrations
def test_additive_column_sync_upgrades_an_old_database(tmp_path):
    from sqlalchemy import create_engine, inspect
    from db.store import Base
    import db.clinical as c
    eng = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with eng.begin() as conn:
        Base.metadata.create_all(conn)
        conn.exec_driver_sql("ALTER TABLE prescriptions DROP COLUMN allergy_warnings"); conn.exec_driver_sql("ALTER TABLE prescriptions DROP COLUMN dispensed_by")
        conn.exec_driver_sql("DROP TABLE bed_transfers")
        assert "dispensed_by" not in {x["name"] for x in inspect(conn).get_columns("prescriptions")}
        added = c.sync_missing_columns(conn); Base.metadata.create_all(conn)
        cols = {x["name"] for x in inspect(conn).get_columns("prescriptions")}
        assert {"allergy_warnings", "dispensed_by"} <= cols and inspect(conn).has_table("bed_transfers") and "prescriptions.allergy_warnings" in added
        assert c.sync_missing_columns(conn) == []   # idempotent
