# Runs the automated backend tests, then type-checks and builds the frontend.
$ErrorActionPreference = "Stop"
& .\.venv\Scripts\python.exe -m pytest -q tests
Push-Location frontend; npx tsc --noEmit; npm run build; Pop-Location
Write-Host "All checks passed."
