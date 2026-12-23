param([Parameter(Mandatory)][string]$Share)
$ErrorActionPreference='Stop'
Set-Location $Share
$env:HOST_PORT=18080
$env:VISITOR_PORT=18767
$env:BRIDGE_PORT=18766
$env:COMPOSE_PROJECT_NAME='museum_packtest'
$log=Join-Path $PSScriptRoot restart.log
function Read-MuseumTestState {
  docker compose exec -T backend python -c 'import sqlite3; print(sqlite3.connect("file:/state/museum.db?mode=ro",uri=True).execute("select (select count(*) from folders),(select count(*) from documents)").fetchone())'
  docker compose exec -T postgres psql -U museum_owner museum_vectors -Atc 'select count(*) from folder_chunks'
  docker compose exec -T db sh -c 'MYSQL_PWD=$(cat /run/keys/MYSQL_PASSWORD) mysql -u museum_app -Ne "select count(*) from users; select count(*) from problem_reports" museum_logs'
  docker compose exec -T ollama sh -c 'stat -c %Y /models/blobs/sha256-6dd7ac24fe13a238898e16e253ebc7a72fa27fb83f2658c2f6c241df3af5937d'
  docker compose exec -T backend sh -c 'stat -c %Y /state/models/.ready-*'
}
$before=Read-MuseumTestState
if ($before.Count -ne 6) {throw 'Missing initial state'}
docker compose down *> $log
if($LASTEXITCODE){throw 'Stop failed'}
$timer=[Diagnostics.Stopwatch]::StartNew()
docker compose up -d --pull never --wait --wait-timeout 600 *>> $log
if($LASTEXITCODE){throw 'Restart failed'}
"Restart seconds $($timer.Elapsed.TotalSeconds)"|Add-Content $log
$after=Read-MuseumTestState
if(Compare-Object $before $after -SyncWindow 0) {throw 'State changed across restart'}
"Preserved SQLite rows, PG chunks, MySQL users/reports and model timestamps $after"|Add-Content $log
docker compose logs --no-color migrate gemma ml index *>> $log
docker compose ps -a --format '{{.Service}} {{.Status}}' *>> $log
Get-Content $log -Tail 24
