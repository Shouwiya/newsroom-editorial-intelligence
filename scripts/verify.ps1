param(
    [switch]$SkipE2E,
    [switch]$SkipComposeValidation,
    [string]$ApiPython = ""
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $RepositoryRoot

function Invoke-Checked {
    param([Parameter(Mandatory = $true)][scriptblock]$Command)

    & $Command
    $CommandExitCode = $LASTEXITCODE
    if ($CommandExitCode -ne 0) {
        throw "Native command failed with exit code $CommandExitCode."
    }
}

if ([string]::IsNullOrWhiteSpace($ApiPython)) {
    $ApiPython = if (Test-Path ".venv\Scripts\python.exe") {
        (Resolve-Path ".venv\Scripts\python.exe").Path
    } else {
        "python"
    }
}

Write-Host "Dependencies: npm audit (including development tooling)"
Invoke-Checked { npm.cmd audit --package-lock-only --audit-level=high }
Write-Host "Dependencies: standalone Docker web lockfile audit"
Invoke-Checked { npm.cmd --prefix apps/web audit --package-lock-only --workspaces=false --audit-level=high }
Write-Host "Dependencies: Python environment consistency"
Invoke-Checked { & $ApiPython -m pip check }
Write-Host "Dependencies: Python vulnerability audit (install apps/api[security])"
Invoke-Checked { & $ApiPython -m pip_audit --progress-spinner off }

Write-Host "Web: lint"
Invoke-Checked { npm.cmd run lint }
Write-Host "Web: typecheck"
Invoke-Checked { npm.cmd run typecheck }
Write-Host "Web: unit tests"
Invoke-Checked { npm.cmd run test --workspace @gnn/web -- --maxWorkers=2 }
Write-Host "Web: production build"
Invoke-Checked { npm.cmd run build }

Write-Host "API: format check"
Invoke-Checked { & $ApiPython -m ruff format --check apps/api }
Write-Host "API: lint"
Invoke-Checked { & $ApiPython -m ruff check apps/api }
Write-Host "API: typecheck"
Invoke-Checked { & $ApiPython -m mypy --config-file apps/api/pyproject.toml apps/api/app }
Write-Host "API: tests"
Invoke-Checked { & $ApiPython -m pytest apps/api/tests }

$PreviousDatabaseUrl = $env:DATABASE_URL
$MigrationDatabase = Join-Path $env:TEMP ("gnn-migration-check-" + [guid]::NewGuid().ToString("N") + ".db")
$MigrationDatabaseUrl = "sqlite:///" + $MigrationDatabase.Replace("\", "/")
try {
    Write-Host "Database: clean migration and drift check"
    $env:DATABASE_URL = $MigrationDatabaseUrl
    Push-Location "apps/api"
    try {
        Invoke-Checked { & $ApiPython -m alembic upgrade head }
        Invoke-Checked { & $ApiPython -m alembic check }
    } finally {
        Pop-Location
    }
} finally {
    if ($null -eq $PreviousDatabaseUrl) {
        Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    } else {
        $env:DATABASE_URL = $PreviousDatabaseUrl
    }
    if (Test-Path -LiteralPath $MigrationDatabase -PathType Leaf) {
        Remove-Item -LiteralPath $MigrationDatabase -Force
    }
}

if (-not $SkipComposeValidation) {
    Write-Host "Compose: render and validate configuration"
    $PreviousPostgresPassword = $env:POSTGRES_PASSWORD
    $PreviousEncodedPostgresPassword = $env:POSTGRES_PASSWORD_URLENCODED
    try {
        if ([string]::IsNullOrWhiteSpace($env:POSTGRES_PASSWORD)) {
            $env:POSTGRES_PASSWORD = "verification-only-not-for-runtime"
        }
        if ([string]::IsNullOrWhiteSpace($env:POSTGRES_PASSWORD_URLENCODED)) {
            $env:POSTGRES_PASSWORD_URLENCODED = "verification-only-not-for-runtime"
        }
        Invoke-Checked { docker compose config --quiet }
    } finally {
        if ($null -eq $PreviousPostgresPassword) {
            Remove-Item Env:POSTGRES_PASSWORD -ErrorAction SilentlyContinue
        } else {
            $env:POSTGRES_PASSWORD = $PreviousPostgresPassword
        }
        if ($null -eq $PreviousEncodedPostgresPassword) {
            Remove-Item Env:POSTGRES_PASSWORD_URLENCODED -ErrorAction SilentlyContinue
        } else {
            $env:POSTGRES_PASSWORD_URLENCODED = $PreviousEncodedPostgresPassword
        }
    }
}

if (-not $SkipE2E) {
    Write-Host "Web: browser smoke tests"
    Invoke-Checked { npm.cmd run test:e2e }
}

Write-Host "Verification complete."
