# Exercise all ARM64 services on an amd64 engine without overwriting its native image tags.
param([Parameter(Mandatory)][string]$Share,[string]$Python='python')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
& $Python validate-images.py $Share arm64
if ($LASTEXITCODE) {throw 'Archive does not match ARM release'}
& $Python arm-export.py (Join-Path $Share 'museum-guide-arm64.tar') arm-load-test.tar test-tags
if ($LASTEXITCODE) {throw 'Test tag setup failed'}
$tags=@('museum-share-frontend:arm64','museum-share-ollama:arm64','museum-share-app:arm64','museum-share-mysql:arm64','museum-share-pgvector:arm64')
$source=docker image inspect --format '{{.Id}}' @tags
if ($LASTEXITCODE) {throw 'Build ARM64 images first'}
if (docker volume ls -q --filter label=com.docker.compose.project=museum_packtest_arm) { throw 'Use a clean test project' }
docker image rm @tags
if ($LASTEXITCODE){throw 'ARM64 test tags in use'}
docker image load --input arm-load-test.tar
if ($LASTEXITCODE) {throw 'Load failed'}
$target=docker image inspect --format '{{.Id}}' @tags
if ($LASTEXITCODE -or (Compare-Object $source $target -SyncWindow 0)) {throw 'ARM64 manifest mismatch'}
$env:HOST_PORT=18081
$env:VISITOR_PORT=18769
$env:BRIDGE_PORT=18768
$argsList=@('compose','--project-directory',$Share,'-f',(Join-Path $Share 'docker-compose.yml'),'-f',"$PSScriptRoot/test-arm.yml",'-p','museum_packtest_arm')
$timer=[Diagnostics.Stopwatch]::StartNew()
docker @argsList up -d --pull never --wait --wait-timeout 1500
if($LASTEXITCODE){throw 'ARM64 startup failed'}
"Startup took $($timer.Elapsed.TotalSeconds) seconds"
docker @argsList ps -a --format '{{.Service}} {{.Status}}'
docker @argsList logs --no-color migrate gemma ml index
Get-Content -Raw ./verify-collection.py | docker @argsList exec -T backend python -
if($LASTEXITCODE){throw 'ARM64 verification failed'}
Invoke-RestMethod http://localhost:18081/api/health | Select-Object status,artifacts,llm_state,readiness
