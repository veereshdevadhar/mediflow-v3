# One-time setup. Run from the project root:  powershell -ExecutionPolicy Bypass -File scripts\windows\setup.ps1
$ErrorActionPreference = "Stop"
if (-not (Test-Path .venv)) { py -3.11 -m venv .venv 2>$null; if (-not (Test-Path .venv)) { python -m venv .venv } }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item windows-dev.env.example .env; Write-Host "Created .env for local development" }
Push-Location frontend; npm install; Pop-Location
Write-Host "Setup finished. Next: scripts\windows\start-backend.ps1 and scripts\windows\start-frontend.ps1 in two terminals."
