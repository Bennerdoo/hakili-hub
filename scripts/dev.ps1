$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$root\backend;$root"

Write-Output "Ensuring database migrations and seed data are up to date..."
& "$PSScriptRoot\seed.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Output "Starting FastAPI backend on http://localhost:8000 and Vite frontend on http://localhost:5173..."
$backendJob = Start-Process -FilePath "$root\backend\.venv\Scripts\uvicorn.exe" `
    -ArgumentList "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload" `
    -WorkingDirectory "$root\backend" -PassThru

Push-Location "$root\frontend"
try {
    npm run dev
} finally {
    Pop-Location
    if ($backendJob -and -not $backendJob.HasExited) {
        Stop-Process -Id $backendJob.Id -Force
    }
}
