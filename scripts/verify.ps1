param(
    [switch]$SkipE2E,
    [switch]$SkipComposeValidation
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location -LiteralPath $RepositoryRoot

$ApiPython = if (Test-Path ".venv\Scripts\python.exe") {
    (Resolve-Path ".venv\Scripts\python.exe").Path
} else {
    "python"
}

Write-Host "Dependencies: npm production audit"
npm.cmd audit --package-lock-only --omit=dev --audit-level=high
Write-Host "Dependencies: Python environment consistency"
& $ApiPython -m pip check

Write-Host "Web: lint"
npm.cmd run lint
Write-Host "Web: typecheck"
npm.cmd run typecheck
Write-Host "Web: unit tests"
npm.cmd run test
Write-Host "Web: production build"
npm.cmd run build

Write-Host "API: format check"
& $ApiPython -m ruff format --check apps/api
Write-Host "API: lint"
& $ApiPython -m ruff check apps/api
Write-Host "API: typecheck"
& $ApiPython -m mypy --config-file apps/api/pyproject.toml apps/api/app
Write-Host "API: tests"
& $ApiPython -m pytest apps/api/tests

$PreviousDatabaseUrl = $env:DATABASE_URL
$MigrationDatabase = Join-Path $env:TEMP ("gnn-migration-check-" + [guid]::NewGuid().ToString("N") + ".db")
$MigrationDatabaseUrl = "sqlite:///" + $MigrationDatabase.Replace("\", "/")
try {
    Write-Host "Database: clean migration and drift check"
    $env:DATABASE_URL = $MigrationDatabaseUrl
    Push-Location "apps/api"
    try {
        & $ApiPython -m alembic upgrade head
        & $ApiPython -m alembic check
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
        docker compose config --quiet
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
    npm.cmd run test:e2e
}

Write-Host "Verification complete."
