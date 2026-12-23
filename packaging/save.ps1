param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
Copy-Item docker-compose.yml,.env.example $Destination -Force
$tar=Join-Path $Destination museum-guide.tar
docker image save --platform linux/amd64 --output $tar museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1 mysql:8.4.7 pgvector/pgvector:1.0.0-pg16-trixie
if ($LASTEXITCODE) {throw 'Image export failed'}
Get-Item $tar | Format-List FullName,Length
