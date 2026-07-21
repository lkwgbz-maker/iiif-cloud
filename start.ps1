$ErrorActionPreference = "Stop"

$env:CLOUD_IIIF_SOURCE = "E:\China_Culture_DB\01_Patterns\Cloud"
$env:CLOUD_IIIF_HOST = "127.0.0.1"
$env:CLOUD_IIIF_PORT = "8182"

if (-not $env:DCRIIS_REVIEW_TOKEN) {
    Write-Warning "DCRIIS_REVIEW_TOKEN is not set; review POST requests will remain disabled."
}

$projectPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$python = if (Test-Path $projectPython) { $projectPython } else { "python" }

& $python "$PSScriptRoot\server.py"
