param(
    [Parameter(Mandatory=$true)][string]$AppImage,
    [ValidateRange(9,10000)][int]$Pages=601,
    [string]$PgImage="pgvector/pgvector:1.0.0-pg16-trixie"
)
$ErrorActionPreference = 'Stop'
$id = [guid]::NewGuid().ToString('N')
$db = "book-pg-$id"
$app = "book-job-$id"
$source = Join-Path (Split-Path $PSScriptRoot) 'MuseumGuide_Docker_Bundle/backend/app'
$secret = [Guid]::NewGuid().ToString('N')
# A unique isolated network namespace, no host ports, no named or anonymous volumes.
docker run -d --rm --name $db --network none --cpus=0.2 --memory=200m --memory-swap=200m `
    --tmpfs /var/lib/postgresql/data:rw,size=128m -e POSTGRES_DB=scan_benchmark `
    -e "POSTGRES_PASSWORD=$secret" $PgImage -c shared_buffers=16MB -c max_connections=15
if ($LASTEXITCODE) { throw 'Could not start the isolated database' }
try {
    for ($i=0; $i -lt 45; $i++) {
        docker exec $db pg_isready -h 127.0.0.1 -U postgres -d scan_benchmark -q
        if (-not $LASTEXITCODE) { break }
        Start-Sleep -Seconds 1
    }
    if ($LASTEXITCODE) { throw 'Isolated database did not start' }
    docker run --rm --name $app --network "container:$db" --cpus=0.8 --memory=700m --memory-swap=700m `
        --tmpfs /scratch:rw,size=160m,mode=1777 -e TEST_BOOK_TMPFS=1 -e PYTHONPATH=/app `
        -e VECTOR_DB_NAME=scan_benchmark -e VECTOR_DB_USER=postgres -e VECTOR_DB_HOST=127.0.0.1 `
        -e "VECTOR_DB_PASSWORD=$secret" -e EMBEDDING_MODEL=synthetic-unit -e OPENBLAS_NUM_THREADS=1 `
        -v "$PSScriptRoot`:/tests:ro" -v "$source/knowledge:/app/backend/app/knowledge:ro" `
        -v "$source/store:/app/backend/app/store:ro" --entrypoint python $AppImage -B /tests/watch_book_benchmark.py $Pages
    if ($LASTEXITCODE) { throw 'Scan benchmark did not pass' }
} finally {
    docker stop $db | Out-Null
}
