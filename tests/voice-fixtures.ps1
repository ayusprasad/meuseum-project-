# Synthetic speech only. No device capture or personal recordings.
$ErrorActionPreference='Stop'
$folder=Join-Path $env:TEMP 'museum-voice-proof'
New-Item -ItemType Directory -Path $folder -Force|Out-Null
$questions=@('Who owned it last?','What is the date?','Who made this sculpture?','What is the material?', 'What is the accession number?', 'How tall is it?', 'Where was it made?', 'What is the title?', 'What is the object type?', 'Tell me about this work.')
$voice=New-Object -ComObject SAPI.SpVoice
$voice.Rate=-2
for($i=0;$i -lt $questions.Count;$i++){
  $file=Join-Path $folder "$i.wav"
  $audio=New-Object -ComObject SAPI.SpFileStream
  $audio.Format.Type=18 # 16 kHz, mono PCM
  $audio.Open($file,3,$false)
  try {
    $voice.AudioOutputStream=$audio
    [void]$voice.Speak(('<silence msec="400"/>'+$questions[$i]+'<silence msec="700"/>'),8)
  } finally {$audio.Close()}
}
$questions|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $folder 'questions.json') -Encoding utf8NoBOM
Write-Output "Created $($questions.Count) local SAPI fixtures"
