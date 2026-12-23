param([switch]$WithBrave, [switch]$FixtureOnly, [switch]$Preview, [string]$Project)
$ErrorActionPreference = 'Stop'
if (-not $env:NODE_PATH) {
    $env:NODE_PATH = Join-Path (Split-Path (Split-Path (Get-Command node).Source)) 'node_modules'
}
$env:QR_TEST = Join-Path $env:TEMP 'museum-camera-proof'
[IO.Directory]::CreateDirectory($env:QR_TEST) | Out-Null
$env:QR_PREVIEW=if($Preview){'1'}else{'0'}
$service=if($Preview){'museum_guide_local-app-1'}else{'museum_guide-app-1'}
$port = if ($Preview) { 8001 } else { 8000 }
if ($Project) {
    if ($Project -notmatch '^museum_[a-z0-9_]*(?:test|fixture|proof)[a-z0-9_]*$') {throw 'Choose a disposable test project'}
    $service = "$Project-app-1"
    $endpoint = docker port $service 8000/tcp
    if ($endpoint -notmatch '^127\.0\.0\.1:(\d+)$') {throw 'Expected an isolated loopback listener'}
    $port = $Matches[1]
}
$env:MUSEUM_URL = "http://127.0.0.1:$port"
if (-not $env:MUSEUM_FOLDER_ID) {
    $env:MUSEUM_FOLDER_ID = (Invoke-RestMethod "$env:MUSEUM_URL/api/artifacts?limit=1").items[0].id
}
$encoded = @'
import base64, io, urllib.request, os
from PIL import Image
data = urllib.request.urlopen('http://127.0.0.1:8000/api/folders/'+os.environ['MUSEUM_FOLDER_ID']+'/qr', timeout=8).read()
qr = Image.open(io.BytesIO(data)).convert('L')
if qr.width > 440:
    qr.thumbnail((440,440))
im = Image.new('L',(640,480),255)
im.paste(qr,((640-qr.width)//2,(480-qr.height)//2))
print(base64.b64encode(im.tobytes()).decode())
'@ | docker exec -i -e MUSEUM_FOLDER_ID $service python -B -
if ($LASTEXITCODE) {throw 'QR fixture unavailable'}
$video = [IO.File]::Create((Join-Path $env:QR_TEST 'folder.y4m'))
try {
    $video.Write([Text.Encoding]::ASCII.GetBytes("YUV4MPEG2 W640 H480 F10:1 Ip A1:1 C420jpeg`n"))
    $lum = [Convert]::FromBase64String($encoded)
    $uv = [byte[]]::new(153600)
    [Array]::Fill[byte]($uv,128)
    foreach ($i in 1..5) {
        $video.Write([Text.Encoding]::ASCII.GetBytes("FRAME`n"))
        $video.Write($lum)
        $video.Write($uv)
    }
} finally { $video.Dispose() }
if ($FixtureOnly) { return }
node tests/served.cjs
if ($LASTEXITCODE) {throw 'Served browser checks failed'}
if ($WithBrave) {
    node tests/brave.cjs
    if ($LASTEXITCODE) {throw 'Brave browser checks failed'}
}
