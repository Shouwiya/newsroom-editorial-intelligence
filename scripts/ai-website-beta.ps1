[CmdletBinding()]
param([ValidateSet('Start','Stop')][string]$Action = 'Start', [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repo 'venv\retrieval\Scripts\python.exe'
$root = Join-Path $repo 'data\ai-website-beta'
$statePath = Join-Path $repo 'logs\ai-website-beta-processes.json'
$url = 'http://127.0.0.3:4421/reports'
if (Test-Path -LiteralPath $statePath) {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    $alive = @($state.processes | Where-Object {
        $process = Get-Process -Id $_.pid -ErrorAction SilentlyContinue
        $process -and $process.StartTime.ToString('o') -eq $_.started
    })
    if ($Action -eq 'Stop') {
        foreach ($item in $alive) { taskkill.exe /PID $item.pid /T /F | Out-Null }
        Write-Host 'Beta processes stopped. Data retained; live app untouched.'
        exit 0
    }
    if ($alive.Count -eq 2) {
        Write-Host "Beta already running: $url"
        if (-not $NoBrowser) { Start-Process $url }
        exit 0
    }
    if ($alive.Count) { throw 'Partially running beta. Use Stop AI Website Beta.cmd first.' }
}
if ($Action -eq 'Stop') { Write-Host 'No tracked beta processes.'; exit 0 }
if (-not (Test-Path -LiteralPath $python)) { throw 'Install the retrieval environment using README instructions first.' }
foreach ($port in @(4420,4421)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Port $port occupied; no processes stopped." }
}
Push-Location $repo
try {
    $env:PYTHONPATH = Join-Path $repo 'apps\api'
    New-Item -ItemType Directory -Path (Join-Path $repo 'data') -Force | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $repo 'logs') -Force | Out-Null
    if (-not (Test-Path -LiteralPath $root)) {
        & $python -m app.ai_beta_web --prepare $root
        if ($LASTEXITCODE -ne 0) { throw 'Beta preparation failed. Existing data retained.' }
    }
    $env:NEI_AI_BETA_ROOT = $root
    $env:NEI_AI_BETA_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    $env:NEI_AI_BETA = 'true'
    $env:NEI_PROGRAMME_PLAYLIST_REFRESH = 'true'
    $env:NEXT_PUBLIC_AI_BETA = 'true'
    $env:NEI_METADATA_DEMO = 'false'
    $env:NEXT_PUBLIC_METADATA_DEMO = 'false'
    $env:NEXT_PUBLIC_DEMO_MODE = 'true'
    $env:NEI_STRESS_TEST = 'false'
    $env:E2E_NEXT_DEV = 'false'
    $env:E2E_USE_NEXT_START = 'false'
    $env:APP_ENV = 'test'
    $env:API_INTERNAL_URL = 'http://127.0.0.1:4420/api'
    $env:NEXT_PUBLIC_API_BASE_URL = '/api'
    $env:PUBLIC_APP_URL = 'http://127.0.0.3:4421'
    $env:ENFORCE_HTTPS_CSP = 'false'
    $processes = @()
    try {
        foreach ($spec in @(
            @{name='api'; file=$python; args=@('-m','uvicorn','app.ai_beta_web:create_beta_app','--factory','--host','127.0.0.1','--port','4420'); cwd=$repo},
            @{name='web'; file=(Get-Command npm.cmd).Source; args=@('run','dev','--','--hostname','127.0.0.3','--port','4421'); cwd=(Join-Path $repo 'apps\web')}
        )) {
            $process = Start-Process -FilePath $spec.file -ArgumentList $spec.args -WorkingDirectory $spec.cwd -WindowStyle Hidden -RedirectStandardOutput (Join-Path $root ($spec.name + '.out.log')) -RedirectStandardError (Join-Path $root ($spec.name + '.error.log')) -PassThru
            $processes += @{pid=$process.Id; started=$process.StartTime.ToString('o'); name=$spec.name}
        }
        @{processes=$processes} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath
        Write-Host 'Beta starting. First launch builds embeddings and downloads model weights if needed.'
        $deadline = (Get-Date).AddMinutes(10)
        $ready = $false
        $lastUpdate = Get-Date
        while ((Get-Date) -lt $deadline) {
            try {
                $api = Invoke-WebRequest 'http://127.0.0.1:4420/api/health' -UseBasicParsing -TimeoutSec 3
                if ($api.StatusCode -eq 200) { $ready = $true; break }
            } catch { Start-Sleep -Seconds 2 }
            if (((Get-Date) - $lastUpdate).TotalSeconds -gt 30) {
                Write-Host "Still starting; model/build logs: $root"
                $lastUpdate = Get-Date
            }
        }
        if (-not $ready) { throw "Beta API did not become ready. Inspect $root" }
        Write-Host "Ready: $url - admin@demo.gnn.local / DemoPassword!123"
        Write-Host 'Excel demo is synthetic; real-data classifier review is separate under Reports. No collector. Stop with Stop AI Website Beta.cmd.'
        if (-not $NoBrowser) { Start-Process $url }
    } catch {
        foreach ($item in $processes) {
            $process = Get-Process -Id $item.pid -ErrorAction SilentlyContinue
            if ($process -and $process.StartTime.ToString('o') -eq $item.started) { taskkill.exe /PID $item.pid /T /F | Out-Null }
        }
        throw
    }
} finally { Pop-Location }
