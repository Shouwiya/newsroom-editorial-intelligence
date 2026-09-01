[CmdletBinding()]
param(
    [ValidateSet("Start", "Stop", "Check")]
    [string]$Action = "Start"
)

$ErrorActionPreference = "Stop"

$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ApiRoot = Join-Path $RepositoryRoot "apps\api"
$PythonPath = Join-Path $RepositoryRoot ".venv\Scripts\python.exe"
$EnvironmentPath = Join-Path $RepositoryRoot ".env"
$RuntimeRoot = Join-Path $RepositoryRoot "logs\local-launch"
$StatePath = Join-Path $RuntimeRoot "processes.json"
$DashboardUrl = "http://127.0.0.1:3000"
$ApiHealthUrl = "http://127.0.0.1:8000/api/health"
$LauncherMutex = $null

function Write-LauncherStatus {
    param([Parameter(Mandatory = $true)][string]$Message)

    Write-Host "[Newsroom] $Message"
}
function Get-DotEnvValue {
    param([Parameter(Mandatory = $true)][string]$Name)

    foreach ($Line in Get-Content -LiteralPath $EnvironmentPath) {
        if ($Line -notmatch '^\s*#' -and $Line -match '^\s*([^=]+?)\s*=\s*(.*)\s*$') {
            if ($matches[1].Trim() -ne $Name) {
                continue
            }
            $Value = $matches[2].Trim()
            if (
                $Value.Length -ge 2 -and
                (($Value.StartsWith('"') -and $Value.EndsWith('"')) -or
                 ($Value.StartsWith("'") -and $Value.EndsWith("'")))
            ) {
                return $Value.Substring(1, $Value.Length - 2)
            }
            return $Value
        }
    }
    return $null
}

function Test-HttpEndpoint {
    param([Parameter(Mandatory = $true)][string]$Url)

    try {
        $Response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
        return $Response.StatusCode -ge 200 -and $Response.StatusCode -lt 500
    } catch {
        return $false
    }
}

function Test-PortInUse {
    param([Parameter(Mandatory = $true)][int]$Port)

    return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
}

function Read-ProcessState {
    if (-not (Test-Path -LiteralPath $StatePath)) {
        return $null
    }
    try {
        return Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Test-TrackedProcess {
    param([Parameter(Mandatory = $true)]$Entry)

    try {
        $Process = Get-Process -Id ([int]$Entry.pid) -ErrorAction Stop
        $RecordedStart = [DateTimeOffset]::Parse([string]$Entry.started_at).LocalDateTime
        return [Math]::Abs(($Process.StartTime - $RecordedStart).TotalSeconds) -lt 5
    } catch {
        return $false
    }
}

function Stop-TrackedProcesses {
    param($State = (Read-ProcessState))

    if ($null -eq $State -or $null -eq $State.processes) {
        Write-LauncherStatus "No launcher-managed processes are recorded."
        return
    }

    foreach ($Entry in @($State.processes) | Sort-Object -Property name -Descending) {
        if (-not (Test-TrackedProcess -Entry $Entry)) {
            Write-LauncherStatus "Skipping stale $($Entry.name) process record."
            continue
        }

        Write-LauncherStatus "Stopping $($Entry.name)..."
        & taskkill.exe /PID ([string]$Entry.pid) /T /F *> $null
    }

    Write-LauncherStatus "Background processes stopped. Runtime logs were preserved."
}

function Assert-Prerequisites {
    if (-not (Test-Path -LiteralPath $EnvironmentPath)) {
        throw "Root .env file is missing: $EnvironmentPath"
    }
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        throw "Python environment is missing: $PythonPath"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $RepositoryRoot "node_modules"))) {
        throw "Node dependencies are missing. Run npm.cmd install once."
    }
    if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        throw "npm.cmd is unavailable. Install the supported Node.js version."
    }
}

function Start-BackgroundProcess {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$FilePath,
        [Parameter(Mandatory = $true)][string[]]$ArgumentList,
        [Parameter(Mandatory = $true)][string]$WorkingDirectory
    )

    $OutputPath = Join-Path $RuntimeRoot "$Name.out.log"
    $ErrorPath = Join-Path $RuntimeRoot "$Name.error.log"
    Write-LauncherStatus "Starting $Name in the background..."
    $Process = Start-Process `
        -FilePath $FilePath `
        -ArgumentList $ArgumentList `
        -WorkingDirectory $WorkingDirectory `
        -WindowStyle Hidden `
        -RedirectStandardOutput $OutputPath `
        -RedirectStandardError $ErrorPath `
        -PassThru

    return [pscustomobject]@{
        name = $Name
        pid = $Process.Id
        started_at = ([DateTimeOffset]$Process.StartTime).ToString("o")
    }
}

function Wait-ForApplication {
    param([int]$TimeoutSeconds = 120)

    $Deadline = [DateTimeOffset]::Now.AddSeconds($TimeoutSeconds)
    do {
        $ApiReady = Test-HttpEndpoint -Url $ApiHealthUrl
        $WebReady = Test-HttpEndpoint -Url $DashboardUrl
        if ($ApiReady -and $WebReady) {
            return $true
        }
        Start-Sleep -Milliseconds 750
    } while ([DateTimeOffset]::Now -lt $Deadline)

    return $false
}

try {
    Set-Location -LiteralPath $RepositoryRoot
    Assert-Prerequisites

    if ($Action -eq "Check") {
        Write-LauncherStatus "Prerequisites are ready. No processes were started."
        exit 0
    }

    if ($Action -eq "Stop") {
        Stop-TrackedProcesses
        exit 0
    }

    $LauncherMutex = [Threading.Mutex]::new($false, "Local\NewsroomEditorialIntelligenceLauncher")
    if (-not $LauncherMutex.WaitOne(0)) {
        Write-LauncherStatus "The application is already being launched."
        exit 0
    }

    if ((Test-HttpEndpoint -Url $ApiHealthUrl) -and (Test-HttpEndpoint -Url $DashboardUrl)) {
        Write-LauncherStatus "The application is already running. Opening the dashboard..."
        Start-Process $DashboardUrl
        exit 0
    }

    $ExistingState = Read-ProcessState
    $TrackedProcessesRunning = $null -ne $ExistingState -and @(
        $ExistingState.processes | Where-Object { Test-TrackedProcess -Entry $_ }
    ).Count -gt 0

    if ($TrackedProcessesRunning) {
        Write-LauncherStatus "A previous launch is still starting. Waiting for it..."
        if (Wait-ForApplication) {
            Start-Process $DashboardUrl
            exit 0
        }
        throw "The recorded processes did not become ready. Use 'Stop Newsroom.cmd', then try again."
    }

    if (Test-PortInUse -Port 8000) {
        throw "Port 8000 is already used by another process. Stop it before launching Newsroom."
    }
    if (Test-PortInUse -Port 3000) {
        throw "Port 3000 is already used by another process. Stop it before launching Newsroom."
    }

    New-Item -ItemType Directory -Path $RuntimeRoot -Force | Out-Null

    # Next.js receives only its public/local routing values. FastAPI and the
    # worker load the existing ignored root .env themselves from apps/api.
    $env:API_INTERNAL_URL = "http://127.0.0.1:8000/api"
    $env:NEXT_PUBLIC_API_BASE_URL = "/api"
    $ConfiguredDemoMode = Get-DotEnvValue -Name "NEXT_PUBLIC_DEMO_MODE"
    if ($null -ne $ConfiguredDemoMode -and $ConfiguredDemoMode -ne "") {
        $env:NEXT_PUBLIC_DEMO_MODE = $ConfiguredDemoMode
    }

    $Processes = @()
    $Processes += Start-BackgroundProcess `
        -Name "api" `
        -FilePath $PythonPath `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
        -WorkingDirectory $ApiRoot
    $Processes += Start-BackgroundProcess `
        -Name "worker" `
        -FilePath $PythonPath `
        -ArgumentList @("-m", "app.local_worker", "--with-scheduler") `
        -WorkingDirectory $ApiRoot
    $Processes += Start-BackgroundProcess `
        -Name "web" `
        -FilePath (Get-Command npm.cmd).Source `
        -ArgumentList @("run", "dev") `
        -WorkingDirectory $RepositoryRoot

    [pscustomobject]@{
        version = 1
        repository = $RepositoryRoot
        created_at = [DateTimeOffset]::Now.ToString("o")
        processes = $Processes
    } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StatePath -Encoding utf8

    Write-LauncherStatus "Waiting for the API and website..."
    if (-not (Wait-ForApplication)) {
        Stop-TrackedProcesses
        throw "Startup timed out. Review logs\local-launch\*.error.log for the cause."
    }

    Write-LauncherStatus "Ready. Opening $DashboardUrl"
    Start-Process $DashboardUrl
} catch {
    Write-Host ""
    Write-Host "[Newsroom] Launch failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "[Newsroom] No database migration or reset was performed."
    exit 1
} finally {
    if ($null -ne $LauncherMutex) {
        try {
            $LauncherMutex.ReleaseMutex()
        } catch {
            # The mutex was not acquired by this process.
        }
        $LauncherMutex.Dispose()
    }
}
