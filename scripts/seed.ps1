$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$root\backend;$root"
Push-Location "$root\backend"
try {
    & .\.venv\Scripts\python.exe -m app.core.seed --reset
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
