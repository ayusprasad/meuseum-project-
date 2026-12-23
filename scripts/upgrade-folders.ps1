# Existing primary installations only. All writes begin after validation.
[CmdletBinding()]
param([switch]$ValidateOnly, [switch]$Lan)
$previousLan = $env:MUSEUM_LAN_IP
$ErrorActionPreference = 'Stop'
$compose = @('compose','--env-file','.env.docker','-p','museum_guide','-f','compose.yaml')

function Invoke-MuseumCompose {
    & docker @compose @args
    if ($LASTEXITCODE) { throw "Compose failed at $($args[0]). Check the service logs before retrying." }
}

Push-Location -LiteralPath (Join-Path $PSScriptRoot '..\MuseumGuide_Docker_Bundle')
try {
    $settings = Invoke-MuseumCompose config --format json | ConvertFrom-Json
    if ($Lan) {
        $origin = [uri]$settings.services.app.environment.PUBLIC_BASE_URL
        if ($origin.Scheme -ne 'http' -or
            $origin.Host -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)' -or
            $origin.Host -notin [Net.Dns]::GetHostAddresses([Net.Dns]::GetHostName()).IPAddressToString -or
            $origin.Port -ne $settings.services.app.ports[0].published) {
            throw 'For -Lan, set PUBLIC_BASE_URL to this PC''s private HTTP address and host port first.'
        }
        $env:MUSEUM_LAN_IP = $origin.Host
        $compose += @('-f','compose.lan.yaml')
        $settings = Invoke-MuseumCompose config --format json | ConvertFrom-Json
    }
    $source = ($settings.services.app.volumes | Where-Object target -eq '/knowledge').source
    if (-not $source -or -not (Test-Path -LiteralPath $source -PathType Container)) {
        throw 'Restore the configured knowledge source before upgrading.'
    }
    foreach ($volume in 'museum_guide_app_state','museum_guide_mysql_state','museum_guide_pgvector_state') {
        docker volume inspect $volume --format '{{.Name}}' | Out-Null
        if ($LASTEXITCODE) { throw "Missing existing volume $volume. Use INSTALL_AND_RUN for a new installation." }
    }
    Write-Host "Source folder $source"
    Write-Host "Printed link origin $($settings.services.app.environment.PUBLIC_BASE_URL)"
    foreach ($listener in $settings.services.app.ports) {
        Write-Host "Listener $($listener.host_ip) on port $($listener.published)"
    }
    & ./scripts/scan_placeholders.ps1 -KnowledgeRoot $source
    if ((Get-Content -Raw -LiteralPath ./scan-status/placeholders.json | ConvertFrom-Json)) {
        throw 'Make the original files available on this device before upgrading.'
    }
    if ($ValidateOnly) { return }

    node fixes/build-ui.cjs
    if ($LASTEXITCODE) { throw 'Dashboard build failed.' }
    Invoke-MuseumCompose build app
    Invoke-MuseumCompose stop
    & ./scripts/archive.ps1 -Action Backup -KnowledgeRoot $source
    if ($LASTEXITCODE) { throw 'Backup failed. The stack remains stopped.' }

    # Startup migrates the catalogue and starts the indexing worker.
    Invoke-MuseumCompose up -d --wait --no-build
    do {
        $report = Invoke-MuseumCompose exec -T app python -B -m backend.app.knowledge status | ConvertFrom-Json
        Write-Host "$($report.indexed) indexed, $($report.queued) queued or processing, $($report.errors) failed"
        if ($report.queued) { Start-Sleep -Seconds 10 }
    } while ($report.queued)
    Invoke-MuseumCompose exec -T app python -B -m backend.app.knowledge check
} finally {
    $env:MUSEUM_LAN_IP = $previousLan
    Pop-Location
}
