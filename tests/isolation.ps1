param([ValidateSet('negative','coverage','matrix','cross','held')][string]$Test='negative',
      [string]$Image='museum-guide-knowledge:local',[string]$Output)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
if(!$Output){$Output=Join-Path $env:TEMP 'museum-isolation-work'}
[void][IO.Directory]::CreateDirectory($Output)
$Output=(Resolve-Path -LiteralPath $Output).Path
$network=@('--network','none')
if($Test -in @('cross','held')){
  # Only the private local Compose network. The Ollama client requires a nonempty dummy value.
  $network=@('--network','museum_guide_local_private','-e','LLM_BASE_URL=http://ollama:11434/v1','-e','LLM_MODEL=museum-guide:1.5b','-e','LLM_API_KEY=ollama')
}
$extra=@()
$command=switch($Test){
  'negative' {$extra=@('-e','KNOWLEDGE_DIR=/tmp/test-collection');'/tests/isolation_negative.py'}
  'coverage' {'/scripts/index_coverage.py after --rebuild'}
  'matrix' {'/tests/isolation_matrix.py after matrix'}
  'cross' {'/tests/isolation_matrix.py after cross'}
  'held' {
     Copy-Item -LiteralPath "$root/docs/rag/test.jsonl" -Destination $Output
     '/tests/rag/e2e.py isolation test'
  }
}
if($Test -in @('matrix','cross')){Copy-Item -LiteralPath "$root/docs/isolation/probes.jsonl" -Destination $Output}
$mounts=@()
foreach($pair in @('tests,tests','scripts,scripts','docs/rag,gold','MuseumGuide_Docker_Bundle/knowledge,knowledge')){
    $local,$target=$pair.Split(',')
    $mounts+=@('--mount',"type=bind,src=$root/$local,dst=/$target,readonly")
}
docker run --rm --name museum-isolation-lab @network @mounts --mount "type=bind,src=$Output,dst=/out" `
  -e PYTHONPATH=/app:/tests/rag:/scripts -e HF_HOME=/state/models -e ENABLE_LOCAL_MODELS=true `
  -e MYSQL_ENABLED=false -e AUTH_ENABLED=false -e BACKGROUND_MODEL_STARTUP=false -e UPLOAD_ENABLED=false `
  -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1 -e KNOWLEDGE_POLL=1 @extra `
  --entrypoint sh $Image -c "cp -a /opt/museum/content/. /state/ && python -B $command"
if($LASTEXITCODE){throw "Failed $Test"}
Write-Output "Results in $Output. Reuse for checkpoint resume only. Pick a fresh -Output after code changes."
