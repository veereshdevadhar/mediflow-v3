"""Structure clinician-written text into SOAP sections. Only the clinician's own words are moved around."""
import re

HEAD = re.compile(r"(?im)(?:^|(?<=[\.\n;]))\s*(subjective|objective|assessment|impression|plan|s|o|a|p)\s*[:\-–]\s*")
MAP = {"s": "subjective", "subjective": "subjective", "o": "objective", "objective": "objective", "a": "assessment", "assessment": "assessment",
       "impression": "assessment", "p": "plan", "plan": "plan"}
OBJ = re.compile(r"(?i)\b(bp|blood pressure|hr|heart rate|pulse|spo2|sp02|saturation|temp(erature)?|rr|resp(iratory)? rate|o/e|on examination|exam(ination)?|auscultation|"
                 r"abdomen is|chest is|lungs|crepitations|tender(ness)?|lab(s)?|hb|wbc|x-?ray|ecg|ct|mri|\d+\s?/\s?\d+\s?mm ?hg|\d+\s?(bpm|%|mg/dl|g/dl|°c))\b")
PLAN = re.compile(r"(?i)^\s*(advis(e|ed)|start(ed)?|continue|stop|prescrib(e|ed)|refer(red)?|follow[- ]?up|review (in|after|on)|recheck|repeat|admit(ted)?|discharge|"
                  r"order(ed)?|plan|counsel(l?ed)?|monitor|schedule|arrange|send|give|given|will)\b")
ASSESS = re.compile(r"(?i)\b(impression|diagnosis|dx|assessment|likely|probable|probably|suspect(ed)?|consistent with|suggestive of|differential|query|\?)\b")

def _sentences(text):
    parts = re.split(r"(?<=[\.\?\!])\s+|\n+", text.strip())
    return [p.strip() for p in parts if p and p.strip()]

def structure(text: str):
    text = (text or "").strip(); sec = {k: [] for k in ("subjective", "objective", "assessment", "plan")}; how = {}
    marks = list(HEAD.finditer(text))
    if marks:
        pre = text[:marks[0].start()].strip()
        if pre: sec["subjective"].append(pre); how["subjective"] = "default"
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            body = text[m.end():end].strip().rstrip(";")
            k = MAP[m.group(1).lower()]
            if body: sec[k].append(body); how[k] = "header"
    else:
        for s in _sentences(text):
            if PLAN.search(s): k = "plan"
            elif OBJ.search(s): k = "objective"
            elif ASSESS.search(s): k = "assessment"
            else: k = "subjective"
            sec[k].append(s); how.setdefault(k, "cue" if k != "subjective" else "default")
    missing = "Not provided — clinician review required"
    out = {k: (" ".join(v) if v else missing) for k, v in sec.items()}
    return out, how
