# Start RadScribe locally at $0.00 cloud cost (In-Memory seeded orchestrator + Mock 2x2 PACS + Unified Next.js Web App)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"

Write-Host "1. Launching Cloud Orchestrator on http://localhost:8000 (AI_ENABLED=false)..." -ForegroundColor Cyan
$env:PYTHONPATH = "$Root\packages\event-schemas\python;$Root\apps\cloud-orchestrator\src"
Start-Process -NoNewWindow -FilePath $Py -ArgumentList "-m", "uvicorn", "radscribe_orchestrator.main:app", "--host", "127.0.0.1", "--port", "8000"

Write-Host "2. Launching Mock 2x2 PACS Simulator on http://localhost:3002..." -ForegroundColor Cyan
Start-Process -NoNewWindow -FilePath "node" -ArgumentList (Join-Path $Root "apps\mock-pacs\server.mjs")

Write-Host "3. Launching Unified Next.js Web App on http://localhost:3000..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "apps\web")
npm.cmd run dev
Pop-Location
