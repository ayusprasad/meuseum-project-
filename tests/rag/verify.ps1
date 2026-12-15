$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '../..')
try {
$measure=Join-Path ([IO.Path]::GetTempPath()) ('museum-rag-verify-'+[guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $measure | Out-Null
Copy-Item docs/rag/cal.jsonl,docs/rag/attribution.json -Destination $measure
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network none --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$measure,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1  --entrypoint sh museum-guide-rag-v2:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/check.py"
if($LASTEXITCODE){throw 'Upgrade tests failed'}
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network none --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$measure,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1 -e KNOWLEDGE_DIR=/tmp/v2-fixture -e UPLOAD_ENABLED=false --entrypoint sh museum-guide-rag-v2:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/drop.py"
if($LASTEXITCODE){throw 'Drop test failed'}
Get-Content tests/knowledge-integrity.py -Raw|docker run --rm -i --network none -e MYSQL_ENABLED=false -e AUTH_ENABLED=false --entrypoint python museum-guide-rag-v2:local -B -
if($LASTEXITCODE){throw 'Integrity tests failed'}
Write-Output "Fresh measurements saved in $measure"
} finally {
    Pop-Location
}
