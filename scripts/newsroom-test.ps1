[CmdletBinding()]
param([ValidateSet('Start','Stop')][string]$Action = 'Start', [ValidateRange(100,100000)][int]$Videos = 20000)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repo '.venv\Scripts\python.exe'
$statePath = Join-Path $repo 'logs\stress-test-processes.json'
if (Test-Path -LiteralPath $statePath) {
    $oldState = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    $alive = @($oldState.processes | Where-Object {
        $process = Get-Process -Id $_.pid -ErrorAction SilentlyContinue
        $process -and $process.StartTime.ToString('o') -eq $_.started
    })
    if ($Action -eq 'Stop') {
        foreach ($item in $alive) { taskkill.exe /PID $item.pid /T /F | Out-Null }
        Write-Host 'Test processes stopped. The live application and all databases were left intact.'
        exit 0
    }
    if ($alive.Count -eq 3) {
        Write-Host 'Test instance is already running: http://127.0.0.2:4411'
        Start-Process 'http://127.0.0.2:4411'
        exit 0
    }
    if ($alive.Count) { throw 'Only part of the test instance is running. Use Stop Test Newsroom.cmd, then Start again. No live processes were stopped.' }
}
if ($Action -eq 'Stop') { Write-Host 'No tracked test instance.'; exit 0 }
foreach ($port in @(4410,4411)) {
    if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Port $port is occupied; no existing process was stopped." }
}
$runtime = Join-Path ([System.IO.Path]::GetTempPath()) ('nei-stress-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runtime | Out-Null
$database = Join-Path $runtime 'synthetic.sqlite3'
Push-Location (Join-Path $repo 'apps\api')
try {
    & $python -m app.stress_demo --database $database --videos $Videos
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic dataset creation failed.' }
} finally { Pop-Location }
# Separate database, host/cookies, ports, cache and credentials. Never alter .env.
$env:APP_ENV = 'test'
$env:DATABASE_URL = 'sqlite:///' + $database.Replace('\','/')
$env:DEMO_MODE = 'true'
$env:AUTO_CREATE_SCHEMA = 'false'
$env:REDIS_URL = ''
$env:JWT_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:YOUTUBE_API_KEY = ''
$env:YOUTUBE_OAUTH_CLIENT_ID = ''
$env:YOUTUBE_OAUTH_CLIENT_SECRET = ''
$env:TOKEN_ENCRYPTION_KEY = ''
$env:SMTP_HOST = ''
$env:REPORT_STORAGE_PATH = ''
$env:BOOTSTRAP_ADMIN_EMAIL = 'admin@demo.gnn.local'
$env:BOOTSTRAP_ADMIN_PASSWORD = 'DemoPassword!123'
$env:SESSION_COOKIE_SECURE = 'false'
$env:CORS_ORIGINS = '["http://127.0.0.2:4411"]'
$env:PUBLIC_APP_URL = 'http://127.0.0.2:4411'
$env:TRUSTED_HOSTS = '["127.0.0.1","127.0.0.2","localhost"]'
$env:ADVANCED_DERIVED_METRICS_ENABLED = 'false'
$env:API_INTERNAL_URL = 'http://127.0.0.1:4410/api'
$env:NEXT_PUBLIC_API_BASE_URL = '/api'
$env:NEXT_PUBLIC_DEMO_MODE = 'true'
$env:NEI_STRESS_TEST = 'true'
$env:E2E_NEXT_DEV = 'false'
$env:ENFORCE_HTTPS_CSP = 'false'
$processes = @()
try {
    foreach ($spec in @(
        @{name='api'; file=$python; args=@('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','4410'); cwd=(Join-Path $repo 'apps\api')},
        @{name='worker'; file=$python; args=@('-m','app.local_worker'); cwd=(Join-Path $repo 'apps\api')},
        @{name='web'; file=(Get-Command npm.cmd).Source; args=@('run','dev','--','--hostname','127.0.0.2','--port','4411'); cwd=(Join-Path $repo 'apps\web')}
    )) {
        $process = Start-Process -FilePath $spec.file -ArgumentList $spec.args -WorkingDirectory $spec.cwd -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime ($spec.name + '.out.log')) -RedirectStandardError (Join-Path $runtime ($spec.name + '.error.log')) -PassThru
        $processes += @{pid=$process.Id; started=$process.StartTime.ToString('o'); name=$spec.name}
    }
    New-Item -ItemType Directory -Path (Join-Path $repo 'logs') -Force | Out-Null
    @{runtime=$runtime; processes=$processes} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $statePath
    Write-Host "Synthetic test mode: $Videos videos. Logs/data: $runtime"
    Write-Host 'Waiting for the test API and first web compilation...'
    $ready = $false
    $deadline = (Get-Date).AddSeconds(120)
    while ((Get-Date) -lt $deadline) {
        try {
            $apiCheck = Invoke-WebRequest -Uri 'http://127.0.0.1:4410/api/health' -UseBasicParsing -TimeoutSec 3
            $webCheck = Invoke-WebRequest -Uri 'http://127.0.0.2:4411/login' -UseBasicParsing -TimeoutSec 10
            if ($apiCheck.StatusCode -eq 200 -and $webCheck.StatusCode -eq 200) { $ready = $true; break }
        } catch { Start-Sleep -Seconds 1 }
    }
    if (-not $ready) { throw "Test services did not become ready. Inspect logs in $runtime" }
    Write-Host 'Ready: http://127.0.0.2:4411. Sign in: admin@demo.gnn.local / DemoPassword!123'
    Write-Host 'Use Stop Test Newsroom.cmd when finished. No live settings were changed.'
    Start-Process 'http://127.0.0.2:4411'
} catch {
    foreach ($item in $processes) { taskkill.exe /PID $item.pid /T /F | Out-Null }
    throw
}
