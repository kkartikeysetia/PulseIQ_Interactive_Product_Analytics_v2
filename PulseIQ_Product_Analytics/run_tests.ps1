$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "Project environment not found. Run .\run_local.ps1 once to create it and install dependencies." -ForegroundColor Yellow
    exit 1
}

Write-Host "Running automated tests..." -ForegroundColor Cyan
& $python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Checking Python syntax..." -ForegroundColor Cyan
& $python -m compileall -q .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "All project checks passed." -ForegroundColor Green
