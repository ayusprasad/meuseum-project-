# Run once after restoring the supplied app base and the main data volume.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'tmp\multilingual-reranker-1427fd652930e4ba29e8149678df786c240d8825'
$manifest = Join-Path $root 'packaging\context\glue\ml.json'
docker volume inspect museum_guide_app_state --format '{{.Name}}' | Out-Null
if ($LASTEXITCODE) { throw 'Restore the existing museum_guide_app_state volume first.' }
docker run --rm --read-only --network none --entrypoint python `
    --mount type=volume,src=museum_guide_app_state,dst=/state `
    --mount "type=bind,src=$source,dst=/import/files,readonly" `
    --mount "type=bind,src=$manifest,dst=/import/ml.json,readonly" `
    --mount "type=bind,src=$PSScriptRoot\seed-reranker.py,dst=/import/seed.py,readonly" `
    museum-guide-app:local -B /import/seed.py
if ($LASTEXITCODE) { throw 'Failed to install the verified multilingual reranker.' }
