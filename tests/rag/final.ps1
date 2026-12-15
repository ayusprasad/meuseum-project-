# Resume the paired evaluation from completed JSONL rows. Use the frozen local images only.
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '../..')
try {
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network none --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1  --entrypoint sh museum-guide-rag-baseline:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/offline.py base test confirm"
if($LASTEXITCODE){exit 1}
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network museum_guide_local_private -e LLM_BASE_URL=http://ollama:11434/v1 -e LLM_MODEL=museum-guide:1.5b -e LLM_API_KEY=ollama --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1 -e UPLOAD_ENABLED=false --entrypoint sh museum-guide-rag-baseline:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/e2e.py base test confirm"
if($LASTEXITCODE){exit 1}
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network none --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1  --entrypoint sh museum-guide-rag-v2:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/offline.py v2 test confirm"
if($LASTEXITCODE){exit 1}
$root=(Get-Location).Path
docker run --rm --name museum-rag-measure --network museum_guide_local_private -e LLM_BASE_URL=http://ollama:11434/v1 -e LLM_MODEL=museum-guide:1.5b -e LLM_API_KEY=ollama --mount "type=bind,src=$root/tests,dst=/tests,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" --mount "type=bind,src=$root/MuseumGuide_Docker_Bundle/knowledge,dst=/knowledge,readonly" --mount "type=bind,src=$root/github-source/tests/eval_phase2/cases.jsonl,dst=/legacy.jsonl,readonly" -e PYTHONPATH=/app:/tests/rag -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1 -e UPLOAD_ENABLED=false --entrypoint sh museum-guide-rag-v2:local -c "cp -a /opt/museum/content/. /state/ && python -B /tests/rag/e2e.py v2 test confirm"
if($LASTEXITCODE){exit 1}
$root=(Get-Location).Path
docker run --rm --network none --mount "type=bind,src=$root/tests/rag,dst=/tests/rag,readonly" --mount "type=bind,src=$root/docs/rag,dst=/out" -e PYTHONPATH=/app:/tests/rag -e OPENBLAS_NUM_THREADS=1 --entrypoint python museum-guide-rag-baseline:local -B /tests/rag/analysis.py test confirm
if($LASTEXITCODE){throw 'Analysis failed'}
} finally {
    Pop-Location
}
