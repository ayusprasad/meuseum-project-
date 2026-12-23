param([string]$Destination)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$assets = Join-Path $Destination 'assets'
New-Item -ItemType Directory -Force $assets | Out-Null
# PowerShell 7.4+ preserves binary output from native commands.
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'Run author export with pwsh 7.4+' }
docker exec museum_guide-ollama-1 tar -C /models -cf - blobs manifests manifests-v2 metadata > "$assets/gemma4.tar"
if ($LASTEXITCODE) {throw 'Ollama export failed'}
Get-Content -Raw assets.py | docker exec -i museum_guide-app-1 python - > "$assets/ml.tar"
if ($LASTEXITCODE) {throw 'ML export failed'}
tar -xOf "$assets/ml.tar" manifest.json > context/glue/ml.json
if ($LASTEXITCODE) {throw 'ML manifest missing'}
Get-ChildItem $assets | Select-Object Name,Length
