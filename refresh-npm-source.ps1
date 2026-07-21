$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

& $python (Join-Path $PSScriptRoot "scripts\refresh_npm_source.py") --root (Join-Path $PSScriptRoot "data\sources\npm") --catalog (Join-Path $PSScriptRoot "data\sources\npm\catalog.json")
exit $LASTEXITCODE
