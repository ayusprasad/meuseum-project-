param([switch]$ValidateOnly)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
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
    docker @options up -d --wait --no-build --pull never
    if($LASTEXITCODE){exit $LASTEXITCODE}
    docker @options exec -T app python -c "import json,pathlib; f=pathlib.Path('/state/logs/knowledge.json'); d=json.loads(f.read_text()) if f.exists() else {}; print('Knowledge',d.get('status','warming'),len(d.get('documents',[])),'folders',d.get('errors',0),'errors')"
    exit $LASTEXITCODE
}
