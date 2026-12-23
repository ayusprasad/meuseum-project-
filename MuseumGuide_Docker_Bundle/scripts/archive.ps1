param([ValidateSet('Backup','Restore')]$Action='Backup', [string]$KnowledgeRoot=$env:KNOWLEDGE_DIR)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$source=if($KnowledgeRoot){$KnowledgeRoot}else{'./knowledge'}
# Stop every writer before the snapshot. SQLite, PDFs and labels share app_state.
$runtime='museum-guide-folders:local'
docker image inspect $runtime *> $null
if($LASTEXITCODE){$runtime='museum-guide-knowledge:local'}
$volumes=@('museum_guide_app_state','museum_guide_mysql_state','museum_guide_pgvector_state')
foreach($v in $volumes) {
    $running=docker ps -q --filter "volume=$v"
    if($LASTEXITCODE -or $running){throw 'Stop the Museum stack before backup or restore.'}
}
$base=Join-Path (Get-Location) 'backups'
if($Action -eq 'Backup'){
    $archive=Join-Path $base (Get-Date -Format 'yyyyMMdd-HHmmss')
    New-Item -ItemType Directory -Path $archive | Out-Null
    $source=(Resolve-Path -LiteralPath $source).Path
    foreach($v in $volumes){
        docker volume inspect $v --format '{{.Name}}' | Out-Null
        if($LASTEXITCODE){throw 'Missing source volume'}
        docker run --rm --network none --user 0 --entrypoint tar -v "${v}:/snapshot:ro" -v "${archive}:/out" $runtime -C /snapshot -czf "/out/$v.tgz" .
        if($LASTEXITCODE){throw 'Database backup failed'}
    }
    tar -C $source -czf "$archive/knowledge.tgz" .
    if($LASTEXITCODE){throw 'Knowledge backup failed'}
    Get-ChildItem -LiteralPath $archive -File | ForEach-Object {
        [pscustomobject]@{File=$_.Name;Hash=(Get-FileHash -LiteralPath $_.FullName).Hash}
    } | ConvertTo-Json | Set-Content -LiteralPath "$archive/manifest.json"
    Write-Output "Saved the collection and all three volumes in $archive. Keep this private."
    return
}
$choice=Read-Host 'Enter a backup timestamp (yyyyMMdd-HHmmss)'
if($choice -notmatch '^\d{8}-\d{6}$'){throw 'Invalid timestamp'}
$archive=Join-Path $base $choice
$manifest=Get-Content -Raw -LiteralPath "$archive/manifest.json" | ConvertFrom-Json
if('museum_guide_pgvector_state.tgz' -notin $manifest.File){
    # Older snapshots contain two volumes. Rebuild PostgreSQL after restore.
    $volumes=$volumes | Where-Object { $_ -ne 'museum_guide_pgvector_state' }
}
foreach($n in @('knowledge.tgz')+@($volumes | ForEach-Object { "$_.tgz" })){
    if((Get-FileHash -LiteralPath "$archive/$n").Hash -ne ($manifest | Where-Object File -eq $n).Hash){throw "Archive verification failed for $n"}
}
if(Test-Path -LiteralPath $source){throw 'Restore needs an unused knowledge path. Preserve the existing folder under another name first.'}
foreach($v in $volumes){
    docker volume inspect $v --format '{{.Name}}' 2>$null | Out-Null
    if(!$LASTEXITCODE){throw 'Restore requires unused volume names. Existing data has been left intact.'}
}
New-Item -ItemType Directory -Path $source | Out-Null
tar -C $source -xzf "$archive/knowledge.tgz"
if($LASTEXITCODE){throw 'Knowledge restore failed'}
foreach($v in $volumes){
    docker run --rm --network none --user 0 --entrypoint tar -v "${v}:/snapshot" -v "${archive}:/in:ro" $runtime -C /snapshot -xzf "/in/$v.tgz"
    if($LASTEXITCODE){throw 'Volume restore failed'}
}
& ./scripts/scan_placeholders.ps1 -KnowledgeRoot $source
Write-Output 'Restored the collection and archived volumes. Check the index after startup.'

