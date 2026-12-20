# SMART LAWYER – المحامي الذكي (Local Windows Launcher)
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$ExePath = Join-Path $RootDir "backend\SmartLawyerBackend.exe"

if (Test-Path $ExePath) {
    Write-Host "Starting SMART LAWYER v1.0.0 (Local-First)..." -ForegroundColor Cyan
    Start-Process -FilePath $ExePath -WorkingDirectory (Split-Path -Parent $ExePath)
} else {
    Write-Host "Running SMART LAWYER from source (development mode)..." -ForegroundColor Yellow
    Set-Location $RootDir
    python -m backend.desktop_launcher
}
