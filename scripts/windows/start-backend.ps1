# Starts the API on http://localhost:8000 (creates/upgrades the SQLite database automatically).
$ErrorActionPreference = "Stop"
& .\.venv\Scripts\python.exe -m alembic upgrade head
& .\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
