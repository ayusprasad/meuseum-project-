$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Get-Content -Raw ../tests/qr_live.py | docker exec -i -e PYTHONPATH=/app museum_packtest-backend-1 python -B -
if ($LASTEXITCODE) {throw 'Read-only folder QR checks failed'}
