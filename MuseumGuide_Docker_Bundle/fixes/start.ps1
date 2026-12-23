param([switch]$ValidateOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$runtimeEnv = Get-Content -LiteralPath '.env.docker' | Where-Object { $_ -notmatch '^VECTOR_DB_ADMIN_PASSWORD=' }
[System.IO.File]::WriteAllLines((Join-Path (Get-Location) '.env.docker.app'), [string[]]$runtimeEnv)
$options = @('compose', '--env-file', '.env.docker', '-p', 'museum_guide', '-f', 'compose.yaml')
# Keep the configured LAN binding across VS Code restarts. Never choose a
# different network automatically when the configured address disappears.
$settings = @{}
foreach ($line in Get-Content -LiteralPath '.env.docker') {
    if ($line -match '^\s*(HOST_PORT|PUBLIC_BASE_URL)\s*=\s*(.+?)\s*$') {
        $settings[$Matches[1]] = $Matches[2].Trim('"', "'")
    }
}
$port = if ($env:HOST_PORT) { $env:HOST_PORT } elseif ($settings.HOST_PORT) { $settings.HOST_PORT } else { '8000' }
$origin = if ($env:PUBLIC_BASE_URL) { $env:PUBLIC_BASE_URL } else { $settings.PUBLIC_BASE_URL }
$address = $env:MUSEUM_LAN_IP
if (-not $address -and $origin -match '^http://((?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)[0-9.]+):\d+/?$') {
    $address = $Matches[1]
}
if ($address -and $address -in [Net.Dns]::GetHostAddresses([Net.Dns]::GetHostName()).IPAddressToString) {
    $env:MUSEUM_LAN_IP = $address
    $env:PUBLIC_BASE_URL = "http://${address}:$port"
    $options += @('-f','compose.lan.yaml')
} elseif ($address) {
    $env:PUBLIC_BASE_URL = "http://127.0.0.1:$port"
    Write-Warning "Configured LAN address unavailable. Using local QR links on this computer."
}
$knowledgeRoot=if($env:KNOWLEDGE_DIR){$env:KNOWLEDGE_DIR}else{'./knowledge'}
if(!(Test-Path -LiteralPath $knowledgeRoot -PathType Container)){throw 'Knowledge folder missing. Restore the source folder before starting.'}
& ./scripts/scan_placeholders.ps1 -KnowledgeRoot $knowledgeRoot
if ($ValidateOnly) {
    $app = (docker @options config --format json | ConvertFrom-Json).services.app
    if ($LASTEXITCODE -ne 0) { throw 'Invalid Compose configuration' }
    $app.environment.PUBLIC_BASE_URL
    $app.ports | Select-Object host_ip,published
} else {
    docker @options pull postgres
    if($LASTEXITCODE){throw 'Could not download the local pgvector service image.'}
    docker image inspect ollama/ollama:0.40.22 *> $null
    if($LASTEXITCODE){
        docker pull ollama/ollama:0.40.22
        if($LASTEXITCODE){throw 'Could not download the Ollama runtime.'}
    }
    docker @options build ollama
    if($LASTEXITCODE){throw 'Could not build the Ollama service.'}
    docker @options up -d --no-deps ollama
    if($LASTEXITCODE){throw 'Could not start the Ollama service.'}
    docker @options exec -T ollama ollama show gemma4:e2b-it-q4_K_M *> $null
    if($LASTEXITCODE){
        docker @options exec -T ollama ollama pull gemma4:e2b-it-q4_K_M
        if($LASTEXITCODE){throw 'Could not download the local Gemma 4 E2B model.'}
    }
    node fixes/build-ui.cjs
    if($LASTEXITCODE){throw 'Dashboard build failed.'}
    docker @options build app
    if($LASTEXITCODE){throw 'Could not build the PostgreSQL-backed Museum Guide app.'}
    docker @options up -d --wait --no-build
    if($LASTEXITCODE){exit $LASTEXITCODE}
    docker @options exec -T app python -c "from backend.app.knowledge.engine import report; d=report(); print('Knowledge',d['status'],d['indexed'],'indexed',d['queued'],'queued',d['errors'],'errors')"
    exit $LASTEXITCODE
}
