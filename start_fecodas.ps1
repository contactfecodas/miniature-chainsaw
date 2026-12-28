# Lance le serveur FECODAS en local
$ErrorActionPreference = "Stop"
Write-Host "===============================================" -ForegroundColor Cyan
Write-Host "  FECODAS - Portail Federal & WDSF (PWA)" -ForegroundColor Yellow
Write-Host "  URL : http://127.0.0.1:8000" -ForegroundColor Green
Write-Host "===============================================" -ForegroundColor Cyan
& ".\.venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
