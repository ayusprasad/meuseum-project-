param([string]$Tools="$env:TEMP\museum-apk", [switch]$DebugApk)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
function Run-Tool($program) {
    & $program @args
    if($LASTEXITCODE){ throw "$program failed" }
}
$bt="$Tools\android-15"
$platform="$Tools\android-35\android.jar"
$work=Join-Path $Tools ([guid]::NewGuid().ToString())
$private=Join-Path $env:LOCALAPPDATA 'MuseumLens'
$apk='MuseumLens.apk'
$flags=@()
if($DebugApk){
    $flags=@('--debug-mode', '--rename-manifest-package', 'org.museum.lens.debug')
    $private=Join-Path $private 'debug'
    $apk='MuseumLens-debug.apk'
}
New-Item -Type Directory "$work\classes" -Force | Out-Null
Run-Tool "$bt\aapt2.exe" compile --dir res -o "$work\resources.zip"
Run-Tool "$bt\aapt2.exe" link @flags -I $platform --manifest AndroidManifest.xml -o "$work\base.apk" "$work\resources.zip"
Run-Tool javac -encoding UTF-8 --release 8 -cp "$platform;core-3.5.3.jar" -d "$work\classes" Lens.java Guide.java
Run-Tool jar cf "$work\app.jar" -C "$work\classes" .
Run-Tool java -cp "$bt\lib\d8.jar" com.android.tools.r8.D8 --min-api 26 --lib $platform --output $work "$work\app.jar" core-3.5.3.jar
Run-Tool jar uf "$work\base.apk" -C $work classes.dex
Run-Tool "$bt\zipalign.exe" -f 4 "$work\base.apk" "$work\aligned.apk"
New-Item -Type Directory $private -Force | Out-Null
$key="$private\signing.p12"
$pass="$private\password.txt"
if(!(Test-Path $key)){
    if(Test-Path $pass){ throw 'Recover the missing signing key or use a different signing directory.' }
    [guid]::NewGuid().ToString('N') | Set-Content $pass -Encoding ascii
    Run-Tool keytool -genkeypair -keystore $key '-storepass:file' $pass -keyalg RSA -keysize 3072 -alias lens -validity 10000 -dname 'CN=Museum Lens'
}
Run-Tool java -jar "$bt\lib\apksigner.jar" sign --ks $key --ks-pass "file:$pass" --out $apk "$work\aligned.apk"
Run-Tool java -jar "$bt\lib\apksigner.jar" verify --verbose $apk
Write-Output "Verified $apk"
