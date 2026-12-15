param([ValidateSet('migrate','ingest','watch','status','verify','rebuild')]$Action='status',[switch]$Copy)
if($Action -eq 'migrate'){
    if($Copy){node "$PSScriptRoot/migrate.cjs" --copy}else{node "$PSScriptRoot/migrate.cjs"}
    exit $LASTEXITCODE
}
function Get-KnowledgeStatus {
    $report=docker exec museum_guide-app-1 python -B -m backend.app.knowledge status | ConvertFrom-Json
    $report.documents | Select-Object folder,status,index_version,chunks,edges,unattributed,error
}
if($Action -eq 'watch'){while($true){Get-KnowledgeStatus;Start-Sleep -Seconds 3}}
elseif($Action -eq 'status'){Get-KnowledgeStatus}
else{docker exec museum_guide-app-1 python -B -m backend.app.knowledge $Action}
