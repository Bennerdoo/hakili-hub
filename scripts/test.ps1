$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = "$root\backend;$root"
Push-Location "$root\backend"
try {
    & .\.venv\Scripts\pytest.exe -v
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
