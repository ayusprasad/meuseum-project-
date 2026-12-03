$ErrorActionPreference = 'Stop'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this script from an elevated PowerShell window.'
}

$serviceName = 'postgresql-x64-18'
$configPath = 'C:\Program Files\PostgreSQL\18\data\postgresql.conf'
if (-not (Test-Path -LiteralPath $configPath)) { throw 'PostgreSQL 18 configuration file was not found.' }
$service = Get-Service -Name $serviceName -ErrorAction Stop
$original = [System.IO.File]::ReadAllText($configPath)
$activeLines = [regex]::Matches($original, '(?m)^\s*listen_addresses\s*=.*$')
if ($activeLines.Count -ne 1) { throw 'Expected exactly one active listen_addresses setting; no files were changed.' }

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupPath = "$configPath.before-loopback-$stamp.bak"
Copy-Item -LiteralPath $configPath -Destination $backupPath -ErrorAction Stop
$sourceHash = (Get-FileHash -LiteralPath $configPath -Algorithm SHA256).Hash
$backupHash = (Get-FileHash -LiteralPath $backupPath -Algorithm SHA256).Hash
if ($sourceHash -ne $backupHash) { throw 'Configuration backup verification failed; no settings were changed.' }

$updated = [regex]::Replace($original, '(?m)^\s*listen_addresses\s*=.*$', "listen_addresses = '127.0.0.1,::1'", 1)
[System.IO.File]::WriteAllText($configPath, $updated, [System.Text.UTF8Encoding]::new($false))
try {
    Restart-Service -Name $serviceName -Force
    $serviceReady = $false
    for ($attempt = 0; $attempt -lt 30 -and -not $serviceReady; $attempt++) {
        Start-Sleep -Seconds 1
        $serviceReady = (Get-Service -Name $serviceName).Status -eq 'Running'
    }
    if (-not $serviceReady) { throw 'PostgreSQL did not return to Running state.' }

    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort 5432 -ErrorAction Stop)
    $unexpected = @($listeners | Where-Object { $_.LocalAddress -notin @('127.0.0.1', '::1') })
    if ($listeners.Count -lt 1 -or $unexpected.Count -gt 0) { throw 'PostgreSQL is still listening beyond loopback.' }

    Write-Host 'PostgreSQL 18 now listens only on 127.0.0.1 and/or ::1 at port 5432.'
    Write-Host "Verified configuration backup: $backupPath"
} catch {
    Copy-Item -LiteralPath $backupPath -Destination $configPath -Force
    Restart-Service -Name $serviceName -Force
    throw
}
