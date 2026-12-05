param(
    [switch]$AllPortals
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$root\backend;$root"

Write-Output "Ensuring database migrations and seed data are up to date..."
& "$PSScriptRoot\seed.ps1"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Output "Starting FastAPI backend on http://localhost:8000..."
$jobs = @()
$jobs += Start-Process -FilePath "$root\backend\.venv\Scripts\uvicorn.exe" `
    -ArgumentList "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload" `
    -WorkingDirectory "$root\backend" -PassThru

if ($AllPortals) {
    foreach ($portal in @("mwananchi", "oversight", "advocate")) {
        Write-Output "Starting $portal frontend..."
        $jobs += Start-Process -FilePath "npm.cmd" `
            -ArgumentList "run", "dev:$portal" `
            -WorkingDirectory "$root\frontends" -PassThru
    }
}

Write-Output "Starting Officer Workbench on http://localhost:5173..."
Push-Location "$root\frontends"
try {
    npm run dev:workbench
} finally {
    Pop-Location
    foreach ($p in $jobs) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
