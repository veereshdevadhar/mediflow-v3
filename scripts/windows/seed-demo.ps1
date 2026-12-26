# Loads 8 fictional patients plus appointments, queue, triage, labs, pharmacy, beds and vitals.
# The backend must be running. Use -Force to add the data again.
param([switch]$Force)
if ($Force) { & .\.venv\Scripts\python.exe scripts\seed_demo.py --base http://localhost:8000 --force }
else { & .\.venv\Scripts\python.exe scripts\seed_demo.py --base http://localhost:8000 }
