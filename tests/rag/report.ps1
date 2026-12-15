# Summarize existing checkpoints offline. No inference or new requests.
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '../..')
try {
$root=(Get-Location).Path
docker run --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --rm --network none --mount "type=bind,src=$root/tests/rag,dst=/tests/rag,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" -e PYTHONPATH=/app:/tests/rag -e OPENBLAS_NUM_THREADS=1 --entrypoint python museum-guide-rag-baseline:local -B /tests/rag/flags.py
if($LASTEXITCODE){throw 'Source verification failed'}
$root=(Get-Location).Path
docker run --rm --network none --mount "type=bind,src=$root/tests/rag,dst=/tests/rag,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" -e PYTHONPATH=/app:/tests/rag -e OPENBLAS_NUM_THREADS=1 --entrypoint python museum-guide-rag-baseline:local -B /tests/rag/analysis.py cal test confirm
if($LASTEXITCODE){throw 'Incomplete or invalid measurements'}
$root=(Get-Location).Path
docker run --rm --network none --mount "type=bind,src=$root/tests/rag,dst=/tests/rag,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" -e PYTHONPATH=/app:/tests/rag -e OPENBLAS_NUM_THREADS=1 --entrypoint python museum-guide-rag-baseline:local -B /tests/rag/confidence.py
if($LASTEXITCODE){throw 'Resampling failed'}
$root=(Get-Location).Path
docker run --mount "type=bind,src=$root/docs,dst=/docs" --rm --network none --mount "type=bind,src=$root/tests/rag,dst=/tests/rag,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" -e PYTHONPATH=/app:/tests/rag -e OPENBLAS_NUM_THREADS=1 --entrypoint python museum-guide-rag-baseline:local -B /tests/rag/report.py
if($LASTEXITCODE){throw 'Report generation failed'}
} finally {
    Pop-Location
}
