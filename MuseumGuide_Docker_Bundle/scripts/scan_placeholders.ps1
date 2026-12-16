param([Parameter(Mandatory=$true)][string]$KnowledgeRoot)
$ErrorActionPreference='Stop'
$dir=Join-Path (Split-Path -Parent $PSScriptRoot) 'scan-status'
[void][IO.Directory]::CreateDirectory($dir)
$blocked=@(
  foreach($folder in Get-ChildItem -LiteralPath $KnowledgeRoot -Directory) {
    if($folder.LinkType){continue}
    foreach($file in Get-ChildItem -LiteralPath $folder.FullName -File) {
      if(([int]$file.Attributes -band 0x441000) -ne 0) { $folder.Name+'/'+$file.Name }
    }
  }
)
$temp=Join-Path $dir ([Guid]::NewGuid().ToString()+'.tmp')
$target=Join-Path $dir 'placeholders.json'
[IO.File]::WriteAllText($temp,(ConvertTo-Json -InputObject $blocked -Compress),[Text.UTF8Encoding]::new($false))
if([IO.File]::Exists($target)){[IO.File]::Replace($temp,$target,(Join-Path $dir 'previous.json'))}
else{[IO.File]::Move($temp,$target)}
if($blocked.Count){Write-Warning "$($blocked.Count) OneDrive files unavailable. Select Always keep on this device and refresh this scan."}
