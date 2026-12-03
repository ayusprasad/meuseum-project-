param(
    [switch]$RestartApi,
    [switch]$QuickTunnel,
    [switch]$SshTunnel,
    [string]$NamedTunnelTokenFile = ''
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$PythonPath = Join-Path $Root 'app\.venv\Scripts\python.exe'
$OllamaPath = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
$CloudflaredPath = Join-Path $Root 'dependencies\cloudflared\cloudflared.exe'
$PrivateDir = Join-Path $Root 'local_llm\private'
$TokenPath = Join-Path $PrivateDir 'rag-token.dpapi'
New-Item -ItemType Directory -Path $PrivateDir -Force | Out-Null
if (-not (Test-Path $PythonPath) -or -not (Test-Path $OllamaPath) -or -not (Test-Path $CloudflaredPath)) {
    throw 'Python, Ollama or cloudflared is missing. See CLOUD_CONNECTION.md.'
}
if (-not (Test-Path $TokenPath)) {
    $Bytes = New-Object byte[] 48
    $Random = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $Random.GetBytes($Bytes) } finally { $Random.Dispose() }
    $NewToken = [Convert]::ToBase64String($Bytes)
    ConvertTo-SecureString $NewToken -AsPlainText -Force | ConvertFrom-SecureString | Set-Content -LiteralPath $TokenPath -Encoding ASCII
    $NewToken = $null
}
$SecureToken = (Get-Content -LiteralPath $TokenPath -Raw).Trim() | ConvertTo-SecureString
$TokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureToken)
try { $env:MUSEUM_RAG_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($TokenPointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($TokenPointer) }
$SecurePassword = Read-Host 'PostgreSQL postgres password (used for this run only)' -AsSecureString
$PasswordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePassword)
try { $DbPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($PasswordPointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($PasswordPointer) }
if ([string]::IsNullOrWhiteSpace($DbPassword)) { throw 'Database password is required.' }

$env:MUSEUM_DATABASE_URL = 'postgresql://postgres:' + [Uri]::EscapeDataString($DbPassword) + '@127.0.0.1:5432/museum_guide'
$env:LLM_PROVIDER = 'ollama'
$env:LLM_MODEL = 'qwen3.5:2b'
$env:LLM_BASE_URL = 'http://127.0.0.1:11435'
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_MODELS = Join-Path $Root 'local_llm\models'
$env:OLLAMA_NO_CLOUD = '1'
try {
    try { $null = Invoke-RestMethod 'http://127.0.0.1:11435/api/tags' -TimeoutSec 3 }
    catch {
        $null = Start-Process -FilePath $OllamaPath -ArgumentList 'serve' -WindowStyle Hidden -PassThru
    }
    $ready = $false
    for ($i=0; $i -lt 30 -and -not $ready; $i++) {
        Start-Sleep -Seconds 1
        try { $null = Invoke-RestMethod 'http://127.0.0.1:11435/api/tags' -TimeoutSec 2; $ready = $true } catch {}
    }
    if (-not $ready) { throw 'Local Ollama did not start.' }
    $ExistingListener = Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction SilentlyContinue | Select-Object -First 1
    $OwnsBackend = -not $ExistingListener
    if ($ExistingListener) {
        $ExistingProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($ExistingListener.OwningProcess)"
        if ($ExistingListener.LocalAddress -ne '127.0.0.1' -or $ExistingProcess.Name -ne 'python.exe' -or $ExistingProcess.CommandLine -notmatch 'rag_api:app') {
            throw 'Port 8766 is already used by another service.'
        }
        if ($RestartApi) {
            Write-Host 'Restarting the verified loopback RAG API to load the current project code.'
            Stop-Process -Id $ExistingProcess.ProcessId -ErrorAction Stop
            $Stopped = $false
            for ($i=0; $i -lt 15 -and -not $Stopped; $i++) {
                Start-Sleep -Seconds 1
                $Stopped = -not (Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction SilentlyContinue)
            }
            if (-not $Stopped) { throw 'The existing local RAG API did not stop.' }
            $ExistingListener = $null
            $OwnsBackend = $true
            Push-Location $Root
            try {
                $Api = Start-Process -FilePath $PythonPath -ArgumentList '-m','uvicorn','rag_api:app','--host','127.0.0.1','--port','8766','--no-access-log' -WindowStyle Hidden -PassThru
            } finally { Pop-Location }
        } else {
            Write-Host 'Checking the already running local RAG backend.'
        }
    } else {
        Push-Location $Root
        try {
            $Api = Start-Process -FilePath $PythonPath -ArgumentList '-m','uvicorn','rag_api:app','--host','127.0.0.1','--port','8766','--no-access-log' -WindowStyle Hidden -PassThru
        } finally { Pop-Location }
    }
    $ready = $false
    for ($i=0; $i -lt 30 -and -not $ready; $i++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8766/health' -Headers @{Authorization = 'Bearer ' + $env:MUSEUM_RAG_TOKEN} -TimeoutSec 5
            $ready = $health.status -eq 'ready'
        } catch {}
        if ($Api -and $Api.HasExited) { break }
    }
    if (-not $ready) { throw 'Local RAG health check failed. Check PostgreSQL, the BGE index and Ollama.' }
    $Listener = Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction Stop | Select-Object -First 1
    if ($OwnsBackend) {
        Set-Content -LiteralPath (Join-Path $PrivateDir 'rag-api.pid') -Value $Listener.OwningProcess -Encoding ASCII
    }
    Write-Host 'Local BGE, PostgreSQL and Ollama checks passed.'
    if ($SshTunnel) {
        Write-Host 'Starting a temporary localhost.run HTTPS tunnel. Its address can rotate.'
        Write-Host 'Keep this window open. Configure the current address in Streamlit secrets.'
        $KnownHosts = (Join-Path $env:TEMP 'museum-localhost-run-known-hosts').Replace('\','/')
        Copy-Item -LiteralPath (Join-Path $Root 'localhost-run-known-hosts') -Destination $KnownHosts -Force
        & ssh -o StrictHostKeyChecking=yes "-oUserKnownHostsFile=$KnownHosts" -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -R 80:127.0.0.1:8766 nokey@localhost.run -- --output json | ForEach-Object {
            try {
                $event = $_ | ConvertFrom-Json
                if ($event.type -eq 'run.localhost.tunnel.registered' -and $event.data.address -match '^[A-Za-z0-9.-]+$') {
                    $TunnelUrl = 'https://' + $event.data.address
                    Set-Content -LiteralPath (Join-Path $PrivateDir 'tunnel-url.txt') -Value $TunnelUrl -Encoding ASCII
                    Write-Host ('Current tunnel: ' + $TunnelUrl)
                    Write-Host 'Run show_cloud_secrets.ps1 to display your Streamlit secrets.'
                }
            } catch {}
        }
    } elseif ($QuickTunnel) {
        Write-Host 'Starting a temporary Cloudflare Quick Tunnel. Save its HTTPS address as the Worker MUSEUM_RAG_URL secret.'
        Write-Host 'Keep this window open. Restarting changes the address; the public QR URL stays the same.'
        $TunnelUrlFile = Join-Path $PrivateDir 'tunnel-url.txt'
        $TunnelUrlCopied = $false
        $TunnelReady = $false
        $PreviousTunnelErrorActionPreference = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
        & $CloudflaredPath tunnel --no-autoupdate --url http://127.0.0.1:8766 2>&1 | ForEach-Object {
            $TunnelLine = [string]$_
            if ($TunnelLine -match '(?i)(https://[a-z0-9-]+\.trycloudflare\.com)') {
                $TunnelUrl = $Matches[1]
                Set-Content -LiteralPath $TunnelUrlFile -Value $TunnelUrl -Encoding ASCII
                try { Set-Clipboard -Value $TunnelUrl } catch {}
                if (-not $TunnelUrlCopied) {
                    Write-Host 'Quick Tunnel address copied privately; checking authenticated backend health.'
                    $TunnelUrlCopied = $true
                    for ($attempt = 0; $attempt -lt 8 -and -not $TunnelReady; $attempt++) {
                        try {
                            $RemoteHealth = Invoke-RestMethod ($TunnelUrl + '/health') -Headers @{ Authorization = 'Bearer ' + $env:MUSEUM_RAG_TOKEN } -TimeoutSec 5
                            $TunnelReady = $RemoteHealth.status -eq 'ready'
                        } catch {}
                        if (-not $TunnelReady -and $attempt -lt 7) { Start-Sleep -Seconds 3 }
                    }
                    if (-not $TunnelReady) { throw 'Quick Tunnel did not pass authenticated health checks. Check outbound port 7844 and keep this output for diagnostics.' }
                    Write-Host 'Authenticated Quick Tunnel health check passed.'
                }
            }
            $SafeTunnelLine = $TunnelLine -replace '(?i)https://[a-z0-9-]+\.trycloudflare\.com', '<Quick Tunnel URL>'
            if ($SafeTunnelLine -notmatch '<Quick Tunnel URL>') { Write-Host $SafeTunnelLine }
        }
        if ($LASTEXITCODE -ne 0) { throw "cloudflared exited with code $LASTEXITCODE." }
        } finally {
            $ErrorActionPreference = $PreviousTunnelErrorActionPreference
        }
    } elseif ($NamedTunnelTokenFile) {
        $env:TUNNEL_TOKEN = (Get-Content -LiteralPath $NamedTunnelTokenFile -Raw).Trim()
        if (-not $env:TUNNEL_TOKEN) { throw 'Tunnel token file is empty.' }
        & $CloudflaredPath tunnel --no-autoupdate run
    } else {
        Write-Host 'Backend ready at 127.0.0.1:8766. Use -QuickTunnel for a temporary demo, or -NamedTunnelTokenFile for a stable tunnel.'
        Write-Host 'Press Enter to stop.'
        $null = Read-Host
    }
} finally {
    $PidFile = Join-Path $PrivateDir 'rag-api.pid'
    if ($OwnsBackend -and (Test-Path -LiteralPath $PidFile)) {
        $ApiId = 0
        if ([int]::TryParse((Get-Content -LiteralPath $PidFile -Raw).Trim(), [ref]$ApiId)) {
            $Owned = Get-CimInstance Win32_Process -Filter "ProcessId=$ApiId" -ErrorAction SilentlyContinue
            if ($Owned -and $Owned.Name -eq 'python.exe' -and $Owned.CommandLine -match 'rag_api:app' -and $Owned.CommandLine -match '8766') {
                Stop-Process -Id $ApiId -ErrorAction SilentlyContinue
            }
        }
        Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
    }
    Remove-Item Env:MUSEUM_DATABASE_URL,Env:MUSEUM_RAG_TOKEN,Env:LLM_PROVIDER,Env:LLM_MODEL,Env:LLM_BASE_URL,Env:OLLAMA_HOST,Env:OLLAMA_MODELS,Env:OLLAMA_NO_CLOUD,Env:TUNNEL_TOKEN -ErrorAction SilentlyContinue
    $DbPassword = $null
}
