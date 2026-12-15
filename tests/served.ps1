param([switch]$WithBrave, [switch]$FixtureOnly, [switch]$Preview)
$ErrorActionPreference = 'Stop'
if (-not $env:NODE_PATH) {
    $env:NODE_PATH = Join-Path (Split-Path (Split-Path (Get-Command node).Source)) 'node_modules'
}
$env:QR_TEST = Join-Path $env:TEMP 'museum-camera-proof'
[IO.Directory]::CreateDirectory($env:QR_TEST) | Out-Null
$env:QR_PREVIEW=if($Preview){'1'}else{'0'}
$service=if($Preview){'museum_guide_local-app-1'}else{'museum_guide-app-1'}
$encoded = @'
import base64, io, urllib.request
from PIL import Image
data = urllib.request.urlopen('http://127.0.0.1:8000/media/qrs/CMA-94979.png', timeout=8).read()
qr = Image.open(io.BytesIO(data)).convert('L')
if qr.width > 440:
    qr.thumbnail((440,440))
im = Image.new('L',(640,480),255)
im.paste(qr,((640-qr.width)//2,(480-qr.height)//2))
print(base64.b64encode(im.tobytes()).decode())
'@ | docker exec -i $service python -B -
if ($LASTEXITCODE) {throw 'QR fixture unavailable'}
$video = [IO.File]::Create((Join-Path $env:QR_TEST 'hurd.y4m'))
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
