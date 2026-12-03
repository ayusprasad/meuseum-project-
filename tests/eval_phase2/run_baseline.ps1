param([switch]$Resume)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Python = Join-Path $Root 'app\.venv\Scripts\python.exe'
$TokenFile = Join-Path $Root 'local_llm\private\rag-token.dpapi'
$Secure = (Get-Content -LiteralPath $TokenFile -Raw).Trim() | ConvertTo-SecureString
$Pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
try {
    $env:MUSEUM_EVAL_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Pointer)
    if ($Resume) { & $Python (Join-Path $PSScriptRoot 'run_baseline.py') --resume }
    else { & $Python (Join-Path $PSScriptRoot 'run_baseline.py') }
    if ($LASTEXITCODE -ne 0) { throw "Evaluation exited with code $LASTEXITCODE" }
} finally {
    Remove-Item Env:MUSEUM_EVAL_TOKEN -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Pointer)
}
