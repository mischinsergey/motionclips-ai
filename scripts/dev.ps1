<#
.SYNOPSIS
    Single entry point for MotionClips AI development on Windows.

.DESCRIPTION
    Actions: setup, migrate, revision, run, test, lint, smoke.
    Uses the repository virtual environment (.venv) and backend/.env.

.EXAMPLE
    .\scripts\dev.ps1 test
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'migrate', 'revision', 'run', 'test', 'lint', 'smoke', 'smoke-media')]
    [string]$Action = 'run',

    [string]$Message = 'change',
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $repoRoot 'backend'
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "Virtual environment not found: $python. Create it with: python -m venv --system-site-packages .venv"
}

$env:PYTHONPATH = $backend

switch ($Action) {
    'setup' {
        if (-not (Test-Path (Join-Path $backend '.env'))) {
            Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
            Write-Host 'Created backend\.env from .env.example'
        }
        & $python -m pip install -r (Join-Path $backend 'requirements-dev.txt')
        New-Item -ItemType Directory -Force -Path (Join-Path $backend 'var') | Out-Null
        Write-Host 'Done. Next: .\scripts\dev.ps1 migrate'
    }
    'migrate' {
        Push-Location $backend
        try { & $python -m alembic upgrade head } finally { Pop-Location }
    }
    'revision' {
        Push-Location $backend
        try { & $python -m alembic revision --autogenerate -m $Message } finally { Pop-Location }
    }
    'run' {
        Write-Host "API: http://127.0.0.1:$Port  (Swagger: http://127.0.0.1:$Port/docs)"
        Push-Location $backend
        try {
            & $python -m uvicorn app.main:app --reload --host 127.0.0.1 --port $Port
        }
        finally { Pop-Location }
    }
    'test' {
        Push-Location $backend
        try { & $python -m pytest -q } finally { Pop-Location }
    }
    'lint' {
        Push-Location $backend
        try {
            & $python -m ruff check .
            & $python -m ruff format --check .
        }
        finally { Pop-Location }
    }
    'smoke' {
        & $python (Join-Path $backend 'scripts\smoke_http.py') --base-url $BaseUrl
    }
    'smoke-media' {
        & $python (Join-Path $backend 'scripts\smoke_media.py') --base-url $BaseUrl
    }
}
