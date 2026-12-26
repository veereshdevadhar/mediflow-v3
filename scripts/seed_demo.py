#!/usr/bin/env python3
"""Fill a development MediFlow instance with clearly fictional demo data through the public API.

Usage:  python scripts/seed_demo.py [--base http://localhost:8000] [--force]
Needs the demo accounts (MEDIFLOW_SEED_DEMO_USERS=true). Never run against a real deployment.
"""
import argparse, sys, httpx

ap = argparse.ArgumentParser(); ap.add_argument("--base", default="http://localhost:8000"); ap.add_argument("--force", action="store_true"); a = ap.parse_args()
c = httpx.Client(base_url=a.base + "/api/v1", timeout=30)
ACCTS = {"admin": ("admin@mediflow.local", "Admin@123"), "doctor": ("doctor@mediflow.local", "Doctor@123"), "nurse": ("nurse@mediflow.local", "Nurse@123"),
         "reception": ("reception@mediflow.local", "Reception@123"), "lab": ("lab@mediflow.local", "Lab@123"), "pharmacy": ("pharmacy@mediflow.local", "Pharmacy@123")}
H = {}
for k, (e, p) in ACCTS.items():
    r = c.post("/auth/login", json={"email": e, "password": p})
    if r.status_code != 200: sys.exit(f"Cannot sign in as {k}: {r.text}")
    H[k] = {"Authorization": "Bearer " + r.json()["access_token"]}
def P(role, path, body=None, ok=(200,)):
    r = c.post(path, headers=H[role], json=body if body is not None else {})
    if r.status_code not in ok: print("  !", path, r.status_code, r.text[:120])
    return r.json() if r.content else {}
if c.get("/patients", headers=H["admin"]).json() and not a.force: sys.exit("Patients already exist. Use --force to add demo data anyway.")

people = [
 ("Asha", "Rao", "1979-04-12", "Female", "O+", ["Penicillin"], ["Hypertension"], True),
 ("Imran", "Sheikh", "1968-09-30", "Male", "B+", [], ["Type 2 diabetes"], True),
 ("Meera", "Nair", "1992-01-18", "Female", "A+", ["Latex"], [], False),
 ("Karthik", "Gowda", "1955-06-02", "Male", "AB-", [], ["COPD"], True),
 ("Priya", "Desai", "2001-11-23", "Female", "O-", [], [], False),
 ("Rohan", "Patil", "1985-03-09", "Male", "A-", ["Sulfa drugs"], [], False),
 ("Fatima", "Khan", "1974-12-05", "Female", "B-", [], ["Asthma"], True),
 ("Vikram", "Joshi", "1990-07-14", "Male", "O+", [], [], False),
]
pts = []
for i, (f, l, dob, sex, bg, al, ch, sms) in enumerate(people):
    d = P("reception", "/patients", {"first_name": f, "last_name": l, "dob": dob, "sex": sex, "blood_group": bg, "phone": f"+9198000010{i:02d}", "allergies": al, "chronic_conditions": ch,
          "emergency_contact": {"name": "Family member", "relationship": "Relative", "phone": f"+9198000020{i:02d}"}, "demographics": {"city": "Davanagere", "state": "Karnataka", "nationality": "Indian"},
          "consents": {"treatment": True, "data_processing": True, "sms_notifications": sms}})
    pts.append(d)
ids = [p["id"] for p in pts]
# queue
for pid, dept, pri in [(ids[0], "Cardiology", "routine"), (ids[1], "General Medicine", "routine"), (ids[2], "General Medicine", "routine"), (ids[3], "Pulmonology", "urgent_clinician_assessed"),
                       (ids[4], "Orthopedics", "routine"), (ids[5], "Cardiology", "authorized_priority"), (ids[6], "Pulmonology", "routine"), (ids[7], "General Medicine", "routine")]:
    t = P("reception", "/queue", {"patient_id": pid, "patient_name": "x", "department": dept, "priority": pri})
    if pid == ids[0]: c.patch(f"/queue/{t['id']}", headers=H["reception"], json={"status": "called"})
    if pid == ids[1]: c.patch(f"/queue/{t['id']}", headers=H["reception"], json={"status": "in_consultation"})
# triage
tr = P("nurse", "/triage", {"patient_id": ids[3], "symptoms": ["chest pain", "shortness of breath"], "vitals": {"spo2": 88, "systolic_bp": 150, "heart_rate": 112}, "nurse_assessment": "Pale, anxious."})
P("nurse", "/triage", {"patient_id": ids[6], "symptoms": ["wheeze", "cough"], "vitals": {"spo2": 93, "heart_rate": 104}, "nurse_assessment": "Mild distress.", "acuity": "urgent"})
a1 = P("nurse", "/triage", {"patient_id": ids[1], "symptoms": ["dizziness"], "vitals": {"spo2": 82}, "nurse_assessment": "Low reading, recheck."}); P("nurse", f"/triage/{a1['id']}/acknowledge", {})
# labs
P("admin", "/integrations/lab-reference-ranges", {"analyte": "Hemoglobin", "unit": "g/dL", "sex": "female", "age_min_years": 18, "age_max_years": 65, "lower_bound": 12.0, "upper_bound": 15.5, "source": "Demo lab SOP 12 (fictional)"})
rg = c.get("/integrations/lab-reference-ranges/pending", headers=H["doctor"]).json()
for r in rg: P("doctor", f"/integrations/lab-reference-ranges/{r['id']}/approve")
o1 = P("doctor", "/labs/orders", {"patient_id": ids[0], "test_name": "Hemoglobin"}); c.patch(f"/labs/orders/{o1['id']}/collect", headers=H["lab"], json={}); P("lab", "/labs/results", {"order_id": o1["id"], "patient_id": ids[0], "result_value": "10.9", "unit": "g/dL"})
o2 = P("doctor", "/labs/orders", {"patient_id": ids[1], "test_name": "Potassium", "priority": "stat"}); c.patch(f"/labs/orders/{o2['id']}/collect", headers=H["lab"], json={}); P("lab", "/labs/results", {"order_id": o2["id"], "patient_id": ids[1], "result_value": "6.9", "unit": "mmol/L", "critical": True})
o3 = P("doctor", "/labs/orders", {"patient_id": ids[2], "test_name": "Lipid profile"}); c.patch(f"/labs/orders/{o3['id']}/collect", headers=H["lab"], json={})
P("doctor", "/labs/orders", {"patient_id": ids[3], "test_name": "CBC", "priority": "urgent"}); P("doctor", "/labs/orders", {"patient_id": ids[5], "test_name": "Kidney function test"})
# pharmacy + notes
P("doctor", "/prescriptions", {"patient_id": ids[0], "medication": "Amlodipine", "strength": "5 mg", "dose": "1 tablet", "frequency": "Once daily", "duration": "30 days", "quantity": 30})
P("doctor", "/prescriptions", {"patient_id": ids[2], "medication": "Latex gloves", "dose": "n/a"})
n = P("nurse", "/notes", {"patient_id": ids[0], "author": "x", "note_type": "progress", "subjective": "Reports mild headache for two days.", "objective": "BP 148/92 on arrival.", "assessment": "", "plan": "Review in OPD."}); P("doctor", f"/notes/{n['id']}/sign")
P("nurse", "/notes", {"patient_id": ids[1], "author": "x", "note_type": "consultation", "subjective": "Follow-up for diabetes."})
# beds
beds = c.get("/beds", headers=H["nurse"]).json()
for pid, ward in [(ids[3], "ICU"), (ids[6], "General Ward"), (ids[7], "General Ward")]:
    ad = P("reception", "/admissions", {"patient_id": pid, "ward": ward}); b = next(x for x in beds if x["ward"] == ward and x["status"] == "available"); b["status"] = "taken"
    P("nurse", f"/admissions/{ad['id']}/assign-bed", {"bed_id": b["id"]})
ad = P("reception", "/admissions", {"patient_id": ids[4], "ward": "Maternity"})
dd = P("reception", "/admissions", {"patient_id": ids[5], "ward": "General Ward"}); b = next(x for x in beds if x["ward"] == "General Ward" and x["status"] == "available"); P("nurse", f"/admissions/{dd['id']}/assign-bed", {"bed_id": b["id"]}); P("doctor", f"/admissions/{dd['id']}/discharge", {"discharge_summary": "Recovered well. Follow-up in 2 weeks."})
# vitals trend for the ICU patient
for hr, sp, sy, di, tp, rr in [(96, 95, 132, 84, 37.2, 18), (101, 94, 138, 88, 37.4, 19), (108, 92, 144, 90, 37.6, 21), (112, 90, 150, 92, 37.8, 22), (118, 91, 148, 90, 38.0, 22), (110, 93, 142, 88, 37.8, 20)]:
    P("nurse", "/vitals", {"patient_id": ids[3], "heart_rate": hr, "spo2": sp, "systolic_bp": sy, "diastolic_bp": di, "temperature": tp, "respiratory_rate": rr})
P("nurse", "/vitals", {"patient_id": ids[3], "heart_rate": 136, "spo2": 89, "systolic_bp": 152, "diastolic_bp": 94, "temperature": 38.2, "respiratory_rate": 24})
# appointments (today + coming days), pharmacy flow, stock alerts
from datetime import datetime, timedelta
doc = c.get("/appointments/doctors", headers=H["reception"]).json()[0]
def at(days, hh, mm=0): d = (datetime.now() + timedelta(days=days)).replace(hour=hh, minute=mm, second=0, microsecond=0); return d.strftime("%Y-%m-%dT%H:%M")
slots = [(0, 16, 0, 0, "Blood pressure review", "Cardiology"), (0, 16, 30, 1, "Diabetes follow-up", "General Medicine"), (1, 9, 30, 2, "Chest check", "General Medicine"), (1, 11, 0, 5, "Post-discharge review", "General Medicine"), (2, 10, 15, 6, "Skin rash", "Dermatology"), (3, 14, 0, 7, "Annual check-up", "General Medicine")]
for d, hh, mm, i, why, dept in slots:
    if datetime.fromisoformat(at(d, hh, mm)) > datetime.now(): P("reception", "/appointments", {"patient_id": ids[i], "doctor_id": doc["id"], "scheduled_at": at(d, hh, mm), "reason": why, "department": dept})
rxs = c.get("/prescriptions", headers=H["doctor"]).json()
amlo = next(x for x in rxs if x["medication"] == "Amlodipine"); P("doctor", f"/prescriptions/{amlo['id']}/review")
P("pharmacy", "/inventory", {"name": "Amlodipine", "strength": "5 mg", "batch_number": "AML-24A", "quantity": 120, "reorder_level": 30, "expiry_date": at(400, 0)[:10]})
P("pharmacy", "/inventory", {"name": "Metformin", "strength": "500 mg", "batch_number": "MET-22C", "quantity": 12, "reorder_level": 40, "expiry_date": at(45, 0)[:10]})
P("pharmacy", "/inventory", {"name": "Ceftriaxone", "strength": "1 g", "batch_number": "CEF-21X", "quantity": 9, "reorder_level": 5, "expiry_date": "2026-03-31"})
print(f"Seeded {len(ids)} fictional patients and linked records.")
