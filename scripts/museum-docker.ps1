# Called by the two root batch files. Compatible with Windows PowerShell 5.1.
param([Parameter(Mandatory)][ValidateSet('start','stop')][string]$Action, [switch]$Refresh)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Compose = @('compose', '--env-file', '.env', '-p', 'museum_guide', '-f', 'docker-compose.yml')
$ShowLogs = $false

function Get-MuseumAddress {
    $settings = @(Get-Content -LiteralPath '.env' -Encoding UTF8 |
        Where-Object { $_ -match '^\s*(?:export\s+)?MUSEUM_LAN_IP\s*=' })
    if ($settings.Count -ne 1 -or
        $settings[0] -cnotmatch '^\s*(?:export\s+)?MUSEUM_LAN_IP\s*=\s*(["'']?)([\d.]+)\1\s*(?:#.*)?$') {
        throw 'Set MUSEUM_LAN_IP once in the project .env file to this PC''s private IPv4 address.'
    }
    $address = $Matches[2]
    $parsed = $null
    if (-not [Net.IPAddress]::TryParse($address, [ref]$parsed) -or $parsed.ToString() -ne $address -or
        $address -notmatch '^(10\.|172\.(1[6-9]|2\d|3[01])\.|192\.168\.)') {
        throw 'MUSEUM_LAN_IP in .env must be a private IPv4 address.'
    }
    $local = @([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
        Where-Object { $_.OperationalStatus -eq 'Up' } |
        ForEach-Object { $_.GetIPProperties().UnicastAddresses } |
        Where-Object { $_.Address.AddressFamily -eq 'InterNetwork' -and
            $_.DuplicateAddressDetectionState -eq 'Preferred' -and -not [Net.IPAddress]::IsLoopback($_.Address) } |
        ForEach-Object { $_.Address.IPAddressToString })
    if ($address -notin $local) {
        throw "This PC does not have $address. Active IPv4 addresses are [$($local -join ', ')]. Reconnect to the museum network or update MUSEUM_LAN_IP in .env."
    }
    return $address
}

# Bound each diagnostic call, even if the Docker Desktop engine is not responding.
# All arguments are fixed flags/paths relative to the project directory.
function Invoke-MuseumProbe([string[]]$Arguments, [int]$Seconds = 15) {
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo.FileName = $Docker
    $process.StartInfo.WorkingDirectory = $Root
    $process.StartInfo.Arguments = $Arguments -join ' '
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.CreateNoWindow = $true
    $process.StartInfo.RedirectStandardOutput = $true
    $process.StartInfo.RedirectStandardError = $true
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(1000 * $Seconds)) {
            $process.Kill()  # Only the stalled CLI probe.
            throw "docker $($Arguments -join ' ') timed out after $Seconds seconds."
        }
        if (-not $stdout.Wait(2000) -or -not $stderr.Wait(2000)) {
            throw 'Docker CLI did not finish returning its output.'
        }
        if ($process.ExitCode -ne 0) {
            throw "docker $($Arguments -join ' ') failed (exit $($process.ExitCode)). $($stderr.Result.Trim())"
        }
        return $stdout.Result.Trim()
    } finally {
        $process.Dispose()
    }
}

function Wait-MuseumDocker {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $first = $true
    do {
        try {
            $os = Invoke-MuseumProbe @('info','--format','{{.OSType}}') 8
        } catch {
            $detail = $_.Exception.Message
            if ($Action -eq 'stop') {
                throw "Docker is unavailable. Check Docker Desktop before retrying the stop command. $detail"
            }
            if ($first) {
                if (-not (Get-Process -Name 'Docker Desktop' -ErrorAction SilentlyContinue)) {
                    if (-not $Desktop) { throw 'Docker Desktop.exe was not found. Open Docker Desktop manually and retry.' }
                    Write-Host 'Starting Docker Desktop...'
                    Start-Process -FilePath $Desktop -WindowStyle Hidden
                }
                $first = $false
            }
            Write-Host "Waiting for the Docker Desktop Linux engine ($([int]$timer.Elapsed.TotalSeconds)s)..."
            Start-Sleep -Seconds 5
            continue
        }
        if ($os -ne 'linux') { throw 'Switch Docker Desktop to Linux containers and try again.' }
        return
    } while ($timer.Elapsed.TotalMinutes -lt 10)
    throw "Docker Desktop did not become ready in 10 minutes. Check its dashboard and restart the Linux engine. $detail"
}

function Read-MuseumPage([string]$Url) {
    $request = [Net.HttpWebRequest]::Create($Url)
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 5000
    $request.ReadWriteTimeout = 5000
    $response = $request.GetResponse()
    try {
        if ([int]$response.StatusCode -ne 200) { throw "$Url returned HTTP $([int]$response.StatusCode)." }
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
    } finally {
        $response.Dispose()
    }
}

function Wait-MuseumServices([string]$Address, [string[]]$Services) {
    $url = "http://${Address}:8000"
    $visitor = "http://${Address}:8767"
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $last = ''
    $nextReport = 0
    do {
        $json = Invoke-MuseumProbe ($Compose + @('ps','--all','--format','json'))
        # Compose releases emit either JSON Lines or one array.
        $rows = @($json -split '\r?\n' | ConvertFrom-Json | ForEach-Object { $_ })
        $pending = foreach ($name in $Services) {
            $row = $rows | Where-Object { $_.Service -eq $name }
            if (-not $row) { "$name missing"; continue }
            if ($row.State -in 'dead','exited','removing') {
                throw "$name stopped unexpectedly (state $($row.State), exit code $($row.ExitCode))."
            }
            if ($row.State -ne 'running' -or $row.Health -ne 'healthy') {
                "$name $($row.State) $($row.Health)"
            }
        }
        $status = $pending -join ', '
        if (-not $status) {
            $app = $rows | Where-Object { $_.Service -eq 'app' }
            $binding = $app.Publishers | Where-Object {
                $_.PublishedPort -eq 8000 -and $_.TargetPort -eq 8000 -and $_.URL -in $Address,'0.0.0.0'
            }
            if (-not $binding) {
                throw "The app container does not publish $url. Check MUSEUM_LAN_IP and the Compose port mapping. A changed binding requires a separate container refresh."
            }
            try {
                $health = Read-MuseumPage "$url/api/health" | ConvertFrom-Json
                $waiting = @('database','mysql','models','indexes','ollama','knowledge' |
                    Where-Object { $health.readiness.$_ -ne 'ready' })
                if ($health.status -eq 'ok' -and $health.llm_state -eq 'warm' -and -not $waiting) {
                    if ((Read-MuseumPage "$url/") -notmatch '<html\b') { throw "$url did not return the museum page." }
                    $visitorHealth = Read-MuseumPage "$visitor/api/health" | ConvertFrom-Json
                    if ($visitorHealth.status -ne 'ready') { throw "$visitor is not ready." }
                    if ((Read-MuseumPage "$visitor/") -notmatch '<html\b') { throw "$visitor did not return the visitor page." }
                    return
                }
                $status = "API status $($health.status), language model $($health.llm_state), waiting for $($waiting -join ', ')"
            } catch {
                $status = "Cannot verify the guide and visitor sites. $($_.Exception.Message)"
            }
        }
        $seconds = [int]$timer.Elapsed.TotalSeconds
        if ($status -ne $last -or $seconds -ge $nextReport) {
            Write-Host "Waiting for Museum Guide ($($seconds)s) - $status"
            $nextReport = $seconds + 60
            $last = $status
        }
        Start-Sleep -Seconds 5
    } while ($timer.Elapsed.TotalMinutes -lt 20)
    throw "Museum Guide did not become ready in 20 minutes. Last check reported $last."
}

try {
    Set-Location -LiteralPath $Root
    foreach ($file in '.env','docker-compose.yml') {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing $Root\$file. Restore the project file and retry." }
    }
    # Target only this Windows PC and this Compose project.
    $env:DOCKER_CONTEXT = 'desktop-linux'
    $env:COMPOSE_REMOVE_ORPHANS = 'false'
    if ($Action -eq 'start') { $env:MUSEUM_LAN_IP = Get-MuseumAddress }
    $locations = @("$env:LOCALAPPDATA\Programs\DockerDesktop", "$env:ProgramFiles\Docker\Docker")
    $Desktop = $locations | ForEach-Object { "$_\Docker Desktop.exe" } |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    $Docker = (Get-Command docker.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $Docker) {
        $Docker = $locations | ForEach-Object { "$_\resources\bin\docker.exe" } |
            Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    }
    if (-not $Docker) { throw 'Docker CLI was not found. Install Docker Desktop with Compose and enable Linux containers.' }
    Wait-MuseumDocker
    $ShowLogs = $true
    if ($Action -eq 'stop') {
        Write-Host 'Stopping Museum Guide and keeping the containers and data...'
        & $Docker @Compose stop --timeout 60
        if ($LASTEXITCODE) { throw "Compose stop failed with exit code $LASTEXITCODE." }
        Write-Host 'Museum Guide stopped.'
    } else {
        $services = (Invoke-MuseumProbe ($Compose + @('config','--services'))) -split '\r?\n'
        if ('app' -notin $services) { throw 'Expected the Museum Guide app service in docker-compose.yml.' }
        Write-Host "Building and starting Museum Guide on http://${env:MUSEUM_LAN_IP}:8000 ..."
        $upArgs = @('up','-d','--build')
        if (-not $Refresh) { $upArgs += '--no-recreate' }
        & $Docker @Compose @upArgs
        if ($LASTEXITCODE) { throw "Compose startup failed with exit code $LASTEXITCODE. Review the build output and service logs." }
        Wait-MuseumServices $env:MUSEUM_LAN_IP $services
        $url = "http://${env:MUSEUM_LAN_IP}:8000/"
        Write-Host "Museum Guide is ready at $url"
        Write-Host "Visitor site is ready at http://${env:MUSEUM_LAN_IP}:8767/"
        if ($env:MUSEUM_NO_BROWSER -ne '1') { Start-Process -FilePath $url }
    }
    exit 0
} catch {
    Write-Host "ERROR - $($_.Exception.Message)" -ForegroundColor Red
    if ($ShowLogs) {
        try { Write-Host (Invoke-MuseumProbe ($Compose + @('ps','--all'))) }
        catch { Write-Host "Could not read service status. $($_.Exception.Message)" }
        Write-Host 'Recent Museum Guide service logs'
        try { Write-Host (Invoke-MuseumProbe ($Compose + @('logs','--no-color','--tail','40'))) }
        catch { Write-Host "Could not read service logs. $($_.Exception.Message)" }
    }
    exit 1
}
