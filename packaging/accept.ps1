param([Parameter(Mandatory)][string]$Share)
$ErrorActionPreference='Stop'
Set-Location $Share
$env:HOST_PORT=18080
$env:VISITOR_PORT=18767
$env:BRIDGE_PORT=18766
$env:COMPOSE_PROJECT_NAME='museum_packtest'
$log=Join-Path $PSScriptRoot 'accept.log'
if (docker volume ls -q --filter "label=com.docker.compose.project=museum_packtest") {throw 'Fresh packaging test volumes required'}
if (!(Test-Path museum-guide.tar)) {throw 'No export'}
$before=docker image inspect --format '{{.Id}}' museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1
if ($LASTEXITCODE) {throw 'Build the images first'}
docker image rm museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1 *> $log
if ($LASTEXITCODE) {throw 'Could not remove the packaging tags'}
docker image load --input museum-guide.tar *>> $log
if ($LASTEXITCODE) {throw 'Load failed'}
$after=docker image inspect --format '{{.Id}}' museum-share-app:1 museum-share-frontend:1 museum-share-ollama:1
if (Compare-Object $before $after) {throw 'Unexpected image ID after loading the archive'}
$timer=[Diagnostics.Stopwatch]::StartNew()
docker compose up -d --pull never --wait --wait-timeout 900 *>> $log
if ($LASTEXITCODE) {throw 'Compose failed'}
"Cold start seconds $($timer.Elapsed.TotalSeconds)" | Add-Content $log
docker compose ps -a --format '{{.Service}} {{.Status}}' *>> $log
docker compose logs --no-color credentials migrate gemma ml index *>> $log
Get-Content -Raw "$PSScriptRoot/verify-collection.py" | docker compose exec -T backend python -B - *>> $log
if ($LASTEXITCODE) {throw 'Folder collection verification failed'}
docker cp "$env:TEMP/museum-voice-proof/2.wav" museum_packtest-backend-1:/tmp/speech.wav
docker cp "$PSScriptRoot/verify.py" museum_packtest-backend-1:/tmp/verify.py
docker compose exec -T -u 0 backend python /tmp/verify.py guest staff rag visitor *>> $log
if ($LASTEXITCODE) {throw 'API acceptance failed'}
Get-Content $log -Tail 6
