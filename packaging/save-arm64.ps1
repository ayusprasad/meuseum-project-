param([Parameter(Mandatory)][string]$Destination,[string]$Python='python')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
docker image save --platform linux/arm64 -o arm-staging.tar museum-share-app:arm64 museum-share-frontend:arm64 museum-share-ollama:arm64 museum-share-mysql:arm64 museum-share-pgvector:arm64
if ($LASTEXITCODE) {throw 'Could not export ARM64 tags'}
& $Python arm-export.py arm-staging.tar (Join-Path $Destination 'museum-guide-arm64.tar')
if ($LASTEXITCODE) {throw 'ARM64 archive check failed'}
