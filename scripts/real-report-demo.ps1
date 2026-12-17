[CmdletBinding()]
param([ValidateSet('Start','Stop')][string]$Action = 'Start', [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$root = Join-Path $repo 'data\real-report-demo'
$statePath = Join-Path $repo 'logs\real-report-demo-processes.json'
$url = 'http://127.0.0.4:4431/reports'
if (Test-Path -LiteralPath $statePath) {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    $alive = @($state.processes | Where-Object {
        $process = Get-Process -Id $_.pid -ErrorAction SilentlyContinue
        $process -and $process.StartTime.ToString('o') -eq $_.started
    })
    if ($Action -eq 'Stop') {
        foreach ($item in $alive) { taskkill.exe /PID $item.pid /T /F | Out-Null }
        Write-Host 'Real metadata demo stopped. All data retained.'
        exit 0
    }
    if ($alive.Count -eq 2) {
        Write-Host "Already running: $url"
        if (-not $NoBrowser) { Start-Process $url }
        exit 0
    }
    if ($alive.Count) { throw 'Partially running demo. Run this script with -Action Stop first.' }
}
if ($Action -eq 'Stop') { Write-Host 'No tracked real demo processes.'; exit 0 }
if (-not (Test-Path -LiteralPath (Join-Path $root 'REAL_METADATA_ONLY'))) {
    throw 'Prepare the isolated real metadata database first. See docs/real-report-demo.md.'
}
foreach ($port in @(4430,4431)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
        throw "Port $port occupied; no process was stopped."
    }
}
$python = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'The API Python environment is missing.' }
New-Item -ItemType Directory -Path (Join-Path $repo 'logs') -Force | Out-Null
$env:PYTHONPATH = Join-Path $repo 'apps\api'
$env:NEI_REAL_METADATA_ROOT = $root
$env:NEI_METADATA_DEMO_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:NEI_METADATA_DEMO = 'true'
$env:NEXT_PUBLIC_METADATA_DEMO = 'true'
$env:NEI_AI_BETA = 'false'
$env:NEXT_PUBLIC_AI_BETA = 'false'
$env:NEXT_PUBLIC_DEMO_MODE = 'false'
$env:NEI_STRESS_TEST = 'false'
$env:E2E_NEXT_DEV = 'false'
$env:E2E_USE_NEXT_START = 'false'
$env:APP_ENV = 'test'
$env:API_INTERNAL_URL = 'http://127.0.0.1:4430/api'
$env:NEXT_PUBLIC_API_BASE_URL = '/api'
$env:PUBLIC_APP_URL = 'http://127.0.0.4:4431'
$env:ENFORCE_HTTPS_CSP = 'false'
$processes = @()
try {
    foreach ($spec in @(
        @{name='api'; file=$python; args=@('-m','uvicorn','app.real_metadata_demo:create_real_app','--factory','--host','127.0.0.1','--port','4430'); cwd=$repo},
        @{name='web'; file=(Get-Command npm.cmd).Source; args=@('run','dev','--','--hostname','127.0.0.4','--port','4431'); cwd=(Join-Path $repo 'apps\web')}
    )) {
        $process = Start-Process -FilePath $spec.file -ArgumentList $spec.args -WorkingDirectory $spec.cwd -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root ($spec.name + '.out.log')) -RedirectStandardError (Join-Path $root ($spec.name + '.error.log')) -PassThru
        $processes += @{pid=$process.Id; started=$process.StartTime.ToString('o'); name=$spec.name}
    }
    @{processes=$processes} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath
    $deadline = (Get-Date).AddSeconds(90)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        try {
            $health = Invoke-WebRequest 'http://127.0.0.1:4430/api/health' -UseBasicParsing -TimeoutSec 3
            if ($health.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw "API did not become ready. Inspect logs in $root" }
    Write-Host "Ready: $url"
    Write-Host 'Local account: admin@demo.gnn.local / DemoPassword!123'
    Write-Host 'Real stored API metadata only. No synthetic seed, classifier or running collector.'
    if (-not $NoBrowser) { Start-Process $url }
} catch {
    foreach ($item in $processes) {
        $process = Get-Process -Id $item.pid -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToString('o') -eq $item.started) {
            taskkill.exe /PID $item.pid /T /F | Out-Null
        }
    }
    throw
}
