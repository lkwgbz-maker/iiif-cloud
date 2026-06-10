$ErrorActionPreference = "Stop"

$target = Join-Path $PSScriptRoot "tiny-iiif"
if (Test-Path -LiteralPath $target) {
  Write-Host "tiny.iiif already exists at $target"
  exit 0
}

git clone https://github.com/rsimon/tiny-iiif.git $target
Write-Host "Cloned tiny.iiif to $target"
