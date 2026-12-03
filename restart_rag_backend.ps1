# Replace the local API without restarting the SSH tunnel.
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root 'app\.venv\Scripts\python.exe'
$TokenFile = Join-Path $Root 'local_llm\private\rag-token.dpapi'
$Secure = (Get-Content -LiteralPath $TokenFile -Raw).Trim() | ConvertTo-SecureString
$Pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
try { $env:MUSEUM_RAG_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Pointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Pointer) }
$Password = Read-Host 'PostgreSQL postgres password (used for this run only)' -AsSecureString
$Pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Password)
try { $DbPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Pointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Pointer) }
$env:MUSEUM_DATABASE_URL = 'postgresql://postgres:' + [Uri]::EscapeDataString($DbPassword) + '@127.0.0.1:5432/museum_guide'
$env:LLM_PROVIDER = 'ollama'
$env:LLM_MODEL = 'qwen3.5:2b'
$env:LLM_BASE_URL = 'http://127.0.0.1:11435'
$Headers = @{Authorization = 'Bearer ' + $env:MUSEUM_RAG_TOKEN}
try {
    if (Get-NetTCPConnection -State Listen -LocalPort 8767 -ErrorAction SilentlyContinue) { throw 'Port 8767 is already in use.' }
    $Preview = Start-Process -FilePath $Python -ArgumentList '-m','uvicorn','rag_api:app','--host','127.0.0.1','--port','8767','--no-access-log' -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $Ready = $false
    for ($i=0; $i -lt 20 -and -not $Ready; $i++) {
        Start-Sleep -Seconds 1
        try { $Ready = (Invoke-RestMethod 'http://127.0.0.1:8767/health' -Headers $Headers -TimeoutSec 4).status -eq 'ready' } catch {}
    }
    if (-not $Ready) { throw 'Replacement backend failed its health check; existing backend was not stopped.' }
    Stop-Process -Id $Preview.Id
    $Listener = Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction Stop | Select-Object -First 1
    $Existing = Get-CimInstance Win32_Process -Filter "ProcessId=$($Listener.OwningProcess)"
    if ($Existing.Name -ne 'python.exe' -or $Existing.CommandLine -notmatch 'rag_api:app') { throw 'Port 8766 is not owned by the expected backend.' }
    Stop-Process -Id $Existing.ProcessId
    $Replacement = Start-Process -FilePath $Python -ArgumentList '-m','uvicorn','rag_api:app','--host','127.0.0.1','--port','8766','--no-access-log' -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $Ready = $false
    for ($i=0; $i -lt 25 -and -not $Ready; $i++) {
        Start-Sleep -Seconds 1
        try { $Ready = (Invoke-RestMethod 'http://127.0.0.1:8766/health' -Headers $Headers -TimeoutSec 4).status -eq 'ready' } catch {}
    }
    if (-not $Ready) { throw 'Replacement backend did not become ready.' }
    $Listener = Get-NetTCPConnection -State Listen -LocalPort 8766 -ErrorAction Stop | Select-Object -First 1
    Set-Content -LiteralPath (Join-Path $Root 'local_llm\private\rag-api.pid') -Value $Listener.OwningProcess -Encoding ASCII
    Write-Host 'The updated RAG backend is ready. The existing tunnel address is unchanged.'
} finally {
    if ($Preview -and -not $Preview.HasExited) { Stop-Process -Id $Preview.Id -ErrorAction SilentlyContinue }
    Remove-Item Env:MUSEUM_RAG_TOKEN,Env:MUSEUM_DATABASE_URL,Env:LLM_PROVIDER,Env:LLM_MODEL,Env:LLM_BASE_URL -ErrorAction SilentlyContinue
    $DbPassword = $null
}
