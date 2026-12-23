param([int]$HostPort = 8000, [string]$ProjectName = 'museum_guide')
$ErrorActionPreference = 'Stop'
$bundle = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $bundle
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) { $candidate = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'; if (Test-Path $candidate) { $docker = Get-Item $candidate } }
if (-not $docker) { throw 'Install Docker Desktop: winget install -e --id Docker.DockerDesktop; restart Windows and open Docker Desktop.' }
$dockerExe = $docker.Source
if (-not $dockerExe) { $dockerExe = $docker.FullName }
$info = & $dockerExe info --format '{{.OSType}} {{.Architecture}} {{.MemTotal}}' 2>$null
if ($LASTEXITCODE -ne 0 -or -not $info) { throw 'Open Docker Desktop and wait for Linux containers to start.' }
$parts = $info -split ' '
if ($parts[0] -ne 'linux' -or $parts[1] -notin @('x86_64','amd64')) { throw 'This bundle requires a Linux/amd64 Docker engine.' }
if ([int64]$parts[2] -lt 6GB) { throw 'Give Docker at least 6 GB: put [wsl2] then memory=8GB and swap=4GB in %USERPROFILE%\.wslconfig, run wsl --shutdown, and restart Docker Desktop.' }
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
function New-HexSecret { $bytes = New-Object byte[] 32; $rng.GetBytes($bytes); return [BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant() }
foreach ($line in Get-Content SHA256SUMS.txt) {
  if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid checksum list.' }
  $path = Join-Path $bundle ($Matches[2].Replace('/','\'))
  if (-not (Test-Path -LiteralPath $path)) { throw "Bundle file missing: $($Matches[2])" }
  if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Matches[1]) { throw "Checksum failed: $($Matches[2])" }
}
if (-not (Test-Path .env.docker)) {
  $lines = Get-Content .env.docker.example | Where-Object { $_ -notmatch '^\s*#' }
  $lines = $lines | ForEach-Object { if ($_ -match '^HOST_PORT=') { "HOST_PORT=$HostPort" } elseif ($_ -match '^(MYSQL_ROOT_PASSWORD|MYSQL_PASSWORD|MYSQL_READONLY_PASSWORD|MYSQL_SESSION_SALT|VECTOR_DB_PASSWORD|VECTOR_DB_ADMIN_PASSWORD)=') { ($_.Split('=')[0] + '=' + (New-HexSecret)) } else { $_ } }
  [System.IO.File]::WriteAllLines((Join-Path $bundle '.env.docker'), [string[]]$lines)
}
if (-not (Get-Content .env.docker | Where-Object { $_ -match '^VECTOR_DB_PASSWORD=' })) {
  Add-Content -LiteralPath .env.docker -Value ('VECTOR_DB_PASSWORD=' + (New-HexSecret))
}
if (-not (Get-Content .env.docker | Where-Object { $_ -match '^VECTOR_DB_ADMIN_PASSWORD=' })) {
  Add-Content -LiteralPath .env.docker -Value ('VECTOR_DB_ADMIN_PASSWORD=' + (New-HexSecret))
}
$runtimeEnv = Get-Content .env.docker | Where-Object { $_ -notmatch '^VECTOR_DB_ADMIN_PASSWORD=' }
[System.IO.File]::WriteAllLines((Join-Path $bundle '.env.docker.app'), [string[]]$runtimeEnv)
$expected=(Get-Content -LiteralPath docker/isolation-image.txt -Raw).Trim()
$present=& $dockerExe image ls --no-trunc --format '{{.ID}}' museum-guide-knowledge:local
$installed=@(& $dockerExe image ls --format '{{.Repository}}:{{.Tag}}')
$missing=@('museum-guide-app:local','museum-guide-ollama:local','mysql:8.4.7','caddy:2.10.2','alpine:3.22') | Where-Object {$_ -notin $installed}
if ($present -ne $expected -or $missing) {
  & $dockerExe load --input images.tar | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Docker image load failed.' }
}
if (-not $env:KNOWLEDGE_DIR) { $env:KNOWLEDGE_DIR='./knowledge' }
if (-not (Test-Path -LiteralPath $env:KNOWLEDGE_DIR -PathType Container)) {
    New-Item -ItemType Directory -Path $env:KNOWLEDGE_DIR | Out-Null
    throw 'Knowledge folder created. Restore your sources before starting.'
}
& ./scripts/scan_placeholders.ps1 -KnowledgeRoot $env:KNOWLEDGE_DIR
if ((& $dockerExe image inspect --format '{{.Id}}' museum-guide-knowledge:local) -ne $expected) {throw 'Wrong Museum image in archive.'}
& $dockerExe compose --env-file .env.docker -p $ProjectName pull postgres
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL/pgvector image download failed.' }
& $dockerExe image inspect ollama/ollama:0.40.22 *> $null
if ($LASTEXITCODE -ne 0) {
  & $dockerExe pull ollama/ollama:0.40.22
  if ($LASTEXITCODE -ne 0) { throw 'Ollama runtime download failed.' }
}
& $dockerExe compose --env-file .env.docker -p $ProjectName build ollama
if ($LASTEXITCODE -ne 0) { throw 'Ollama image build failed.' }
& $dockerExe compose --env-file .env.docker -p $ProjectName up -d --no-deps ollama
if ($LASTEXITCODE -ne 0) { throw 'Ollama did not start.' }
& $dockerExe compose --env-file .env.docker -p $ProjectName exec -T ollama ollama show gemma4:e2b-it-q4_K_M *> $null
if ($LASTEXITCODE -ne 0) {
  & $dockerExe compose --env-file .env.docker -p $ProjectName exec -T ollama ollama pull gemma4:e2b-it-q4_K_M
  if ($LASTEXITCODE -ne 0) { throw 'Gemma 4 E2B model download failed.' }
}
& $dockerExe compose --env-file .env.docker -p $ProjectName build app
if ($LASTEXITCODE -ne 0) { throw 'Museum Guide image build failed.' }
& $dockerExe compose --env-file .env.docker -p $ProjectName up -d --no-build
if ($LASTEXITCODE -ne 0) { throw 'The stack did not start. Check docker compose logs.' }
$ready = $false
for ($i=0; $i -lt 120; $i++) {
  Start-Sleep -Seconds 5
  $appId = & $dockerExe compose --env-file .env.docker -p $ProjectName ps -q app
  if ($appId) { $health = & $dockerExe inspect --format '{{.State.Health.Status}}' $appId; if ($health -eq 'healthy') { $ready = $true; break } }
}
if (-not $ready) { throw 'App did not become healthy within 10 minutes. Check docker compose logs app.' }
& $dockerExe compose --env-file .env.docker -p $ProjectName --profile init run --rm readonly_init | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Dashboard read-only account setup failed.' }
$setup = '{"username":"manager","password":"' + (New-HexSecret) + '"}'
$bootstrapCommand = "import sys,json,httpx; r=httpx.post('http://127.0.0.1:8000/api/auth/bootstrap',json=json.load(sys.stdin),timeout=15); sys.exit(0 if r.status_code==200 else 1)"
$setup | & $dockerExe compose --env-file .env.docker -p $ProjectName exec -T app python -c $bootstrapCommand 2>$null
if ($LASTEXITCODE -eq 0) {
  $password = ($setup | ConvertFrom-Json).password
  $password | & $dockerExe compose --env-file .env.docker -p $ProjectName exec -T app sh -c 'umask 077; cat > /state/manager-password.txt'
  Write-Host 'Manager credentials saved privately in /state/manager-password.txt'
}
$portLine = Get-Content .env.docker | Where-Object { $_ -match '^HOST_PORT=' } | Select-Object -First 1
$url = 'http://localhost:' + ($portLine -split '=')[1] + '/'
& $dockerExe compose --env-file .env.docker -p $ProjectName exec -T app python -c "from backend.app.knowledge.engine import report; d=report(); print('Knowledge',d['status'],d['indexed'],'indexed',d['queued'],'queued',d['errors'],'errors')"
Start-Process $url
Write-Host "Museum Guide: $url"
