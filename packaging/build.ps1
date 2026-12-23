# Maintainer build on the source PC after snapshot.ps1 and export-assets.ps1.
param([switch]$Clean)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$options=@('--platform','linux/amd64','--load','--provenance=false')
if ($Clean) { $options+='--no-cache' }
foreach ($part in @('ollama','frontend','app')) {
  $file=if ($part -eq 'app') {'Dockerfile'} else {"Dockerfile.$part"}
  docker buildx build @options -f "context/$file" -t "museum-share-${part}:1" context
  if ($LASTEXITCODE) { throw "Could not build $part" }
}
