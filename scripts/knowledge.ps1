param(
    [ValidateSet('migrate','ingest','watch','status','verify','check','rebuild','reindex')]
    [string]$Action='status',
    [string]$FolderId,
    [string]$Project='museum_guide'
)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..\MuseumGuide_Docker_Bundle')
try {
    $options=@('compose','--env-file','.env.docker','-p',$Project,'-f','compose.yaml','exec','-T','app','python','-B','-m','backend.app.knowledge')
    if ($Action -in 'watch','status') {
        do {
            $report = docker @options status | ConvertFrom-Json
            if ($LASTEXITCODE) {throw 'Could not read folder status.'}
            $report.documents | Select-Object folder,status,chunks,error
            Write-Output "$($report.indexed) indexed, $($report.queued) queued or processing, $($report.errors) errors"
            if ($Action -eq 'watch') { Start-Sleep -Seconds 3 }
        } while ($Action -eq 'watch')
    } else {
        $options += $Action
        if ($FolderId) {
            if ($Action -notin 'reindex','ingest','rebuild') {throw 'Use -FolderId with reindex.'}
            $options += @('--folder-id',$FolderId)
        }
        docker @options
        if ($LASTEXITCODE) {throw "Folder command $Action failed."}
    }
} finally {
    Pop-Location
}
