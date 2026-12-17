param([switch]$NoBrowser, [int]$Port = 4441)
$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location -LiteralPath $Repo
$Python = Join-Path $Repo 'venv/retrieval/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'The local classification Python environment is missing.' }
$env:PYTHONPATH = Join-Path $Repo 'apps/api'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$DemoRoot = Join-Path $Repo 'data/private-classifier-demo'
$Run = if (Test-Path -LiteralPath $DemoRoot) {
    Get-ChildItem -LiteralPath $DemoRoot -Directory |
        Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'PRIVATE_RESEARCH_ONLY') } |
        Sort-Object CreationTimeUtc -Descending | Select-Object -First 1
}
if (-not $Run) {
    $Intake = Get-ChildItem -LiteralPath (Join-Path $Repo 'data') -Directory -Filter 'real-report-intake-*' |
        Sort-Object Name -Descending | Select-Object -First 1
    if (-not $Intake) { throw 'No saved real metadata intake found. No synthetic fallback will be used.' }
    $Output = Join-Path $DemoRoot ('run-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffffffZ'))
    & $Python -m tools.private_classifier_demo build --intake $Intake.FullName --output $Output
    if ($LASTEXITCODE -ne 0) { throw 'Local classification failed. No production changes were made.' }
    $Run = Get-Item -LiteralPath $Output
}
$Report = Get-Content -Raw -LiteralPath (Join-Path $Run.FullName 'predictions.json') | ConvertFrom-Json
if ([DateTimeOffset]::Parse($Report.expires_at) -le [DateTimeOffset]::UtcNow) {
    throw 'Saved observations have expired. Obtain fresh metadata; do not change timestamps.'
}
$Url = "http://127.0.0.1:$Port/"
$Existing = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($Existing) {
    $Active = Invoke-RestMethod -Uri ($Url + 'predictions.json') -TimeoutSec 5
    if ($Active.format -ne 'private-classifier-research-v1') { throw 'Port is occupied by another application.' }
} else {
    $LogRoot = Join-Path $Repo 'logs'
    New-Item -ItemType Directory -Path $LogRoot -Force | Out-Null
    $Arguments = @('-m', 'tools.private_classifier_demo', 'serve', '--output', ('"' + $Run.FullName + '"'), '--port', $Port)
    $Server = Start-Process -FilePath $Python -ArgumentList $Arguments -WorkingDirectory $Repo -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $LogRoot 'private-classifier-demo.out.log') `
        -RedirectStandardError (Join-Path $LogRoot 'private-classifier-demo.err.log')
    $Ready = $false
    for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
        Start-Sleep -Milliseconds 500
        if ($Server.HasExited) { throw 'Research server stopped. Check logs/private-classifier-demo.err.log.' }
        try {
            $Active = Invoke-RestMethod -Uri ($Url + 'predictions.json') -TimeoutSec 2
            if ($Active.format -eq 'private-classifier-research-v1') { $Ready = $true; break }
        } catch { }
    }
    if (-not $Ready) { throw 'Research server did not become ready. Check local logs.' }
}
Write-Host "Private AI research demo: $Url"
Write-Host 'Real metadata, unverified predictions. Official site and databases unchanged.'
if (-not $NoBrowser) { Start-Process $Url }
