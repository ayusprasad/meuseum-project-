param([uri]$BaseUrl = 'http://127.0.0.1:8000')
$ErrorActionPreference = 'Stop'
$endpoint = [Uri]::new($BaseUrl,'/api/diagnostics')
$report = (Invoke-RestMethod -Uri $endpoint -TimeoutSec 15).scan_to_chat
foreach ($item in $report.stages.PSObject.Properties) {
    Write-Output ("{0,-12} {1,-5} {2} ms" -f $item.Name,$item.Value.status,$item.Value.ms)
}
if ($report.status -ne 'PASS') { throw 'Scan pipeline check failed' }
Write-Output 'Scan pipeline PASS'
