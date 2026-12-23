$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($PSVersionTable.PSVersion -lt [version]'7.4') {throw 'Use PowerShell 7.4+'}
# Refuse to combine incompatible or partially indexed snapshots with new code.
docker exec museum_guide-app-1 python -B -c 'from backend.app.knowledge import migration, naming'
if ($LASTEXITCODE) {throw 'Start the updated folder implementation before exporting'}
docker exec museum_guide-app-1 python -B -m backend.app.knowledge check
if ($LASTEXITCODE) {throw 'Migrate the source app and finish indexing before snapshotting'}
if (!(Test-Path -LiteralPath ../github-source/app/mobile/dist/index.html)) {throw 'Build the visitor web app first'}
# Never merge an old compiled frontend or legacy scripts into the next release.
$context=(Resolve-Path -LiteralPath ./context).ProviderPath
$stamp=[guid]::NewGuid().ToString('N')
foreach ($part in @('seed','live','visitor')) {
    $target=Join-Path $context $part
    if (Test-Path -LiteralPath $target) {
        $current=Get-Item -LiteralPath $target -Force
        if ($current.Parent.FullName -ne $context -or $current.LinkType) {throw "Unexpected source directory $part"}
        Rename-Item -LiteralPath $current.FullName -NewName "$part.previous-$stamp"
    }
    New-Item -ItemType Directory -Path $target | Out-Null
}
docker cp museum_guide-app-1:/app/. context/live
if ($LASTEXITCODE) {throw 'Live application missing'}
New-Item -ItemType Directory -Force context/visitor/integration,context/visitor/app/mobile/public/data | Out-Null
Copy-Item ../github-source/integration/bridge.py context/visitor/integration/ -Force
Copy-Item -Recurse -Force ../github-source/app/mobile/public/data/exhibits context/visitor/app/mobile/public/data/
Copy-Item -Recurse -Force ../github-source/app/mobile/dist context/visitor/app/mobile/
Get-Content -Raw snapshot.py | docker exec -i museum_guide-app-1 python - > context/seed/data.tar
if ($LASTEXITCODE) {throw 'Data export failed'}
docker exec museum_guide-postgres-1 pg_dump -Fc --no-owner --no-acl -U museum_owner -d museum_vectors -t public.folder_documents -t public.folder_chunks > context/seed/vector.dump
if ($LASTEXITCODE) {throw 'Vector export failed'}
Get-ChildItem context/seed | Format-Table Name,Length
