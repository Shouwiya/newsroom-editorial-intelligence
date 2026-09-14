[CmdletBinding()]
param([string]$Question)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $repo 'venv\retrieval\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Install the isolated retrieval environment first; see README: AI Beta demo.'
}
Push-Location $repo
try {
    $env:PYTHONPATH = Join-Path $repo 'apps\api'
    New-Item -ItemType Directory -Path (Join-Path $repo 'data') -Force | Out-Null
    $corpus = Join-Path $repo 'data\ai-beta-corpus'
    if (-not (Test-Path -LiteralPath $corpus)) {
        & $python -m app.synthetic_transcripts --output $corpus
        if ($LASTEXITCODE -ne 0) { throw 'Synthetic corpus creation failed; no existing files were replaced.' }
    }
    Write-Host 'AI Beta: synthetic local search, not an answer-generating chatbot. Close this window to stop.'
    if ($Question) { & $python -m app.ai_beta --question $Question }
    else { & $python -m app.ai_beta }
    if ($LASTEXITCODE -ne 0) { throw 'Demo failed. Existing corpus/cache retained for inspection.' }
} finally { Pop-Location }
