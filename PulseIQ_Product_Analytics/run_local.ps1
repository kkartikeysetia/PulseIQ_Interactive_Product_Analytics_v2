$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creating project virtual environment..." -ForegroundColor Cyan
    py -3 -m venv .venv
}

$python = ".\.venv\Scripts\python.exe"
Write-Host "Installing project dependencies..." -ForegroundColor Cyan
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements.txt
Write-Host "Starting PulseIQ at http://localhost:8501 ..." -ForegroundColor Green
& $python -m streamlit run app.py
