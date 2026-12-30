# MedTrust RAG — One-Click Windows Launcher
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "  MedTrust RAG — Hybrid Clinical System  " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# Start FastAPI Backend on 127.0.0.1:8000
Write-Host "[1/2] Starting FastAPI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
$BackendCmd = "cd '$Root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendCmd

# Start Next.js Frontend on 127.0.0.1:3000
Write-Host "[2/2] Starting Next.js Frontend on http://127.0.0.1:3000 ..." -ForegroundColor Green
$FrontendCmd = "cd '$Root\frontend'; npm run dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendCmd

# Poll backend health endpoint up to 20s before opening browser
$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
        if ($resp.status -eq "ok") { $ready = $true; break }
    } catch {
        Start-Sleep -Seconds 1
    }
}

Write-Host ""
if ($ready) {
    Write-Host "MedTrust RAG backend is healthy and ready!" -ForegroundColor Green
} else {
    Write-Host "Servers are still warming up — opening browser shortly..." -ForegroundColor Yellow
}
Write-Host "  Frontend UI : http://127.0.0.1:3000"
Write-Host "  API Key UI  : http://127.0.0.1:3000/settings"
Write-Host "  Backend API : http://127.0.0.1:8000/docs"
Write-Host "  Local Data  : $Root\data"
Write-Host ""
Start-Process "http://127.0.0.1:3000"
