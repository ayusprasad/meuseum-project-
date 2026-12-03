$ErrorActionPreference = 'Stop'

$ProjectRoot = $PSScriptRoot
$PythonPath = Join-Path $ProjectRoot 'app\.venv\Scripts\python.exe'
$PsqlPath = Join-Path $env:ProgramFiles 'PostgreSQL\18\bin\psql.exe'
$Model = 'qwen3.5:2b'
$OllamaHost = '127.0.0.1:11435'
$OllamaApiUrl = 'http://' + $OllamaHost
$ModelDirectory = Join-Path $ProjectRoot 'local_llm\models'
New-Item -ItemType Directory -Path $ModelDirectory -Force | Out-Null
$env:OLLAMA_MODELS = $ModelDirectory
$env:OLLAMA_HOST = $OllamaHost
$env:OLLAMA_NO_CLOUD = '1'

if (-not (Test-Path -LiteralPath $PythonPath)) {
    throw "Project Python environment was not found: $PythonPath"
}
if (-not (Test-Path -LiteralPath $PsqlPath)) {
    throw "PostgreSQL psql was not found: $PsqlPath"
}

$OllamaCommand = Get-Command ollama -ErrorAction SilentlyContinue
$OllamaPath = if ($OllamaCommand) { $OllamaCommand.Source } else { $null }
if (-not $OllamaPath) {
    $Candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'),
        (Join-Path $env:ProgramFiles 'Ollama\ollama.exe'),
        (Join-Path $env:LOCALAPPDATA 'Ollama\ollama.exe')
    )
    $OllamaPath = $Candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $OllamaPath) {
    throw 'Ollama is not installed. Install Ollama, open a new PowerShell window, and run this script again.'
}

$SecurePassword = Read-Host 'PostgreSQL postgres password (used for this run only; not saved)' -AsSecureString
$PasswordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePassword)
try {
    $DatabasePassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($PasswordPointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($PasswordPointer)
}
if ([string]::IsNullOrWhiteSpace($DatabasePassword)) {
    throw 'The PostgreSQL password cannot be empty.'
}

try {
    $env:PGPASSWORD = $DatabasePassword
    $Counts = & $PsqlPath -X -h 127.0.0.1 -p 5432 -U postgres -d museum_guide -At -F ',' -c "SELECT (SELECT count(*) FROM public.museum_exhibits), (SELECT count(*) FROM public.museum_passages), (SELECT extversion FROM pg_extension WHERE extname='vector'), (SELECT vector_dims(embedding) FROM public.museum_passages LIMIT 1);"
    if ($LASTEXITCODE -ne 0 -or $Counts -notmatch '^200,2370,0\.8\.7,384$') {
        throw "The museum pgvector database did not pass its data check. psql returned: $Counts"
    }
    Write-Host "Connected to museum_guide: 200 exhibits, 2,370 passages, pgvector 0.8.7, 384D vectors."

    $OllamaReady = $false
    try {
        $null = Invoke-RestMethod -Uri "$OllamaApiUrl/api/tags" -TimeoutSec 3
        $OllamaReady = $true
    } catch {
        Start-Process -FilePath $OllamaPath -ArgumentList 'serve' -WindowStyle Hidden
    }
    for ($Attempt = 0; $Attempt -lt 30 -and -not $OllamaReady; $Attempt++) {
        Start-Sleep -Seconds 1
        try {
            $null = Invoke-RestMethod -Uri "$OllamaApiUrl/api/tags" -TimeoutSec 2
            $OllamaReady = $true
        } catch {}
    }
    if (-not $OllamaReady) {
        throw 'Local Ollama did not start on 127.0.0.1:11434.'
    }

    $Tags = Invoke-RestMethod -Uri "$OllamaApiUrl/api/tags" -TimeoutSec 5
    if (-not ($Tags.models | Where-Object { $_.name -eq $Model -or $_.model -eq $Model })) {
        Write-Host "Downloading local model $Model ..."
        & $OllamaPath pull $Model
        if ($LASTEXITCODE -ne 0) {
            throw "Ollama could not download $Model."
        }
    }

    $EncodedPassword = [Uri]::EscapeDataString($DatabasePassword)
    $env:MUSEUM_DATABASE_URL = "postgresql://postgres:$EncodedPassword@127.0.0.1:5432/museum_guide"
    $env:LLM_PROVIDER = 'ollama'
    $env:MUSEUM_RAG_MODE = 'local'
    $env:LLM_BASE_URL = $OllamaApiUrl
    $env:LLM_MODEL = $Model
    $IpConfig = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } | Select-Object -First 1
    $LanAddress = $IpConfig.IPv4Address.IPAddress | Select-Object -First 1
    if ($LanAddress) {
        $env:APP_PUBLIC_URL = 'http://' + $LanAddress + ':8501'
        Write-Host ('On a phone on the same Wi-Fi open ' + $env:APP_PUBLIC_URL + '.')
        Write-Host 'The QR code section will use this local address automatically.'
    }
    Write-Host 'Starting the museum guide. On this PC open http://localhost:8501.'
    & $PythonPath -m streamlit run (Join-Path $ProjectRoot 'streamlit_app.py') --server.address 0.0.0.0
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:MUSEUM_DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:LLM_PROVIDER -ErrorAction SilentlyContinue
    Remove-Item Env:MUSEUM_RAG_MODE -ErrorAction SilentlyContinue
    Remove-Item Env:LLM_BASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:LLM_MODEL -ErrorAction SilentlyContinue
    Remove-Item Env:APP_PUBLIC_URL -ErrorAction SilentlyContinue
    Remove-Item Env:OLLAMA_MODELS -ErrorAction SilentlyContinue
    Remove-Item Env:OLLAMA_HOST -ErrorAction SilentlyContinue
    Remove-Item Env:OLLAMA_NO_CLOUD -ErrorAction SilentlyContinue
    $DatabasePassword = $null
}
