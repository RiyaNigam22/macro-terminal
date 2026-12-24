$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "Virtual environment Python not found: $python" }
Push-Location $root
try { & $python -m monitoring.worker; exit $LASTEXITCODE }
finally { Pop-Location }
