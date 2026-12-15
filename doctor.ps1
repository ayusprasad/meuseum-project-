param([uri]$BaseUrl = 'http://127.0.0.1:8000')
$ErrorActionPreference = 'Stop'
$endpoint = [Uri]::new($BaseUrl,'/api/diagnostics')
$report = (Invoke-RestMethod -Uri $endpoint -TimeoutSec 15).scan_to_chat
foreach ($item in $report.stages.PSObject.Properties) {
    Write-Output ("{0,-12} {1,-5} {2} ms" -f $item.Name,$item.Value.status,$item.Value.ms)
}
if ($report.status -ne 'PASS') { throw 'Scan pipeline check failed' }
Write-Output 'Scan pipeline PASS'
$root=if($env:KNOWLEDGE_DIR){$env:KNOWLEDGE_DIR}else{'knowledge'}
if(![IO.Path]::IsPathRooted($root)){$root=Join-Path "$PSScriptRoot/MuseumGuide_Docker_Bundle" $root}
if(!(Test-Path -LiteralPath $root -PathType Container)){throw 'Missing knowledge folder'}
$service=if($BaseUrl.Port -eq 8001){'museum_guide_local-app-1'}else{'museum_guide-app-1'}
docker exec $service python -B -m backend.app.knowledge verify
if($LASTEXITCODE){throw 'Index verification failed'}
$k=docker exec $service python -B -m backend.app.knowledge status | ConvertFrom-Json
if($LASTEXITCODE){throw 'Knowledge unavailable'}
Write-Output "Knowledge $($k.status) · $($k.documents.Count) folders · $($k.errors) errors"
