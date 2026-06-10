$ErrorActionPreference = "Stop"

$env:CLOUD_IIIF_SOURCE = "E:\China_Culture_DB\01_Patterns\Cloud"
$env:CLOUD_IIIF_HOST = "127.0.0.1"
$env:CLOUD_IIIF_PORT = "8182"

python "$PSScriptRoot\server.py"
