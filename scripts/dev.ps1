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
    [ValidateSet(
        'setup', 'migrate', 'revision', 'run', 'worker', 'test', 'lint', 'smoke', 'smoke-media',
        'smoke-worker', 'smoke-stt', 'smoke-clips', 'fixtures', 'web-install', 'web-build', 'web',
        'web-start'
    )]
    [string]$Action = 'run',

    [string]$Message = 'change',
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $repoRoot 'backend'
$frontend = Join-Path $repoRoot 'frontend'
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'

function Resolve-Node {
    $command = Get-Command node -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    if ($env:NODE_EXE -and (Test-Path $env:NODE_EXE)) { return $env:NODE_EXE }
    $candidates = @(
        (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    throw 'Node.js not found. Install Node 20+ or set NODE_EXE.'
}

function Resolve-Pnpm {
    $command = Get-Command pnpm -ErrorAction SilentlyContinue
    if ($command) { return @{ Node = (Resolve-Node); Args = @($command.Source) } }
    $bundled = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'
    if (Test-Path $bundled) { return @{ Node = (Resolve-Node); Args = @($bundled) } }
    throw 'pnpm not found. Install pnpm or use the bundled runtime.'
}

function Invoke-Frontend {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$FrontendArgs)
    $node = Resolve-Node
    $env:PATH = "$(Split-Path -Parent $node);$env:PATH"
    $pnpm = Resolve-Pnpm
    Push-Location $frontend
    try {
        & $pnpm.Node @($pnpm.Args + $FrontendArgs)
        exit $LASTEXITCODE
    }
    finally { Pop-Location }
}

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
        exit $LASTEXITCODE
    }
    'lint' {
        Push-Location $backend
        try {
            & $python -m ruff check .
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & $python -m ruff format --check .
            exit $LASTEXITCODE
        }
        finally { Pop-Location }
    }
    'smoke' {
        & $python (Join-Path $backend 'scripts\smoke_http.py') --base-url $BaseUrl
        exit $LASTEXITCODE
    }
    'smoke-media' {
        & $python (Join-Path $backend 'scripts\smoke_media.py') --base-url $BaseUrl
        exit $LASTEXITCODE
    }
    'worker' {
        Write-Host 'Worker: background jobs (Ctrl+C to stop)'
        Push-Location $backend
        try { & $python -m app.worker } finally { Pop-Location }
    }
    'smoke-worker' {
        & $python (Join-Path $backend 'scripts\smoke_worker.py') --base-url $BaseUrl
        exit $LASTEXITCODE
    }
    'smoke-stt' {
        & $python (Join-Path $backend 'scripts\smoke_stt.py') --base-url $BaseUrl
        exit $LASTEXITCODE
    }
    'smoke-clips' {
        & $python (Join-Path $backend 'scripts\smoke_clips.py') --base-url $BaseUrl
        exit $LASTEXITCODE
    }
    'fixtures' {
        & $python (Join-Path $backend 'scripts\make_speech_fixtures.py')
        exit $LASTEXITCODE
    }
    'web-install' {
        Invoke-Frontend install
    }
    'web-build' {
        $env:NEXT_TELEMETRY_DISABLED = '1'
        Invoke-Frontend build
    }
    'web' {
        $env:NEXT_TELEMETRY_DISABLED = '1'
        Invoke-Frontend dev
    }
    'web-start' {
        $env:NEXT_TELEMETRY_DISABLED = '1'
        Invoke-Frontend start
    }
}
