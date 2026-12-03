param([string]$TunnelUrl = '')
$ErrorActionPreference = 'Stop'
if (-not $TunnelUrl) {
    $SavedUrl = Join-Path $PSScriptRoot 'local_llm\private\tunnel-url.txt'
    if (Test-Path -LiteralPath $SavedUrl) { $TunnelUrl = (Get-Content -LiteralPath $SavedUrl -Raw).Trim() }
}
if (-not $TunnelUrl) { throw 'Provide -TunnelUrl with the current HTTPS tunnel address.' }
$Uri = [Uri]$TunnelUrl
if ($Uri.Scheme -ne 'https' -or $Uri.AbsolutePath -ne '/' -or $Uri.Query -or $Uri.Fragment) {
    throw 'Provide the HTTPS tunnel origin, without a path.'
}
$TokenPath = Join-Path $PSScriptRoot 'local_llm\private\rag-token.dpapi'
if (-not (Test-Path -LiteralPath $TokenPath)) { throw 'Start the local backend first.' }
$Secure = (Get-Content -LiteralPath $TokenPath -Raw).Trim() | ConvertTo-SecureString
$Pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
try {
    $Token = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($Pointer)
    Write-Host ''
    Write-Host 'Paste the following into Streamlit Cloud App settings > Secrets; do not post it publicly.'
    Write-Host ('MUSEUM_RAG_URL = "' + $Uri.GetLeftPart([UriPartial]::Authority) + '"')
    Write-Host ('MUSEUM_RAG_TOKEN = "' + $Token + '"')
    Write-Host 'MUSEUM_RAG_MODE = "remote"'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Pointer)
    $Token = $null
}
