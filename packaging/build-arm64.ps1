# Run from the author workspace. The target machine just needs Docker.
param([Parameter(Mandatory)][string]$Destination,[string]$Python='python')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
& $Python fetch-arm.py
if ($LASTEXITCODE) {throw 'Missing native dependencies'}
New-Item -ItemType Directory -Force spacymeta |Out-Null
docker cp museum_guide-app-1:/usr/local/lib/python3.12/site-packages/en_core_web_sm-3.8.0.dist-info/. spacymeta
if ($LASTEXITCODE) {throw 'Missing English package metadata'}
foreach ($image in @('mysql:8.4.7','pgvector/pgvector:1.0.0-pg16-trixie')) {
  $repo=$image.Split(':')[0]
  $tag=if ($repo -eq 'mysql') {'museum-share-mysql:arm64'} else {'museum-share-pgvector:arm64'}
  $digest=((docker buildx imagetools inspect --raw $image | ConvertFrom-Json).manifests | Where-Object {$_.platform.architecture -eq 'arm64'}).digest
  if (!$digest) {throw "No ARM64 manifest for $image"}
  docker pull --platform linux/arm64 "$repo@$digest"
  if ($LASTEXITCODE) {throw "Could not download $repo"}
  docker tag "$repo@$digest" $tag
  if ($LASTEXITCODE) {throw "Could not tag $repo"}
}
foreach ($part in @('frontend','ollama','app')) {
  $extra=@()
  $file="context/Dockerfile.$part"
  if ($part -eq 'app') {
    $file='context/Dockerfile.arm64'
    $extra=@('--build-context','spacymeta=./spacymeta','--build-context','wheels=./context/wheels')
  }
  docker buildx build --load --platform linux/arm64 --provenance=false @extra -t "museum-share-${part}:arm64" -f $file context
  if ($LASTEXITCODE) {throw "Native build failed for $part"}
}
./save-arm64.ps1 -Destination $Destination -Python $Python
