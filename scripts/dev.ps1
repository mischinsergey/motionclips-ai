<#
.SYNOPSIS
    Единая точка входа для разработки MotionClips AI на Windows.

.DESCRIPTION
    Действия: setup, migrate, run, test, lint, smoke, revision.
    Использует виртуальное окружение репозитория (.venv) и backend/.env.

.EXAMPLE
    .\scripts\dev.ps1 test
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'migrate', 'revision', 'run', 'test', 'lint', 'smoke')]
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
    throw "Не найдено виртуальное окружение: $python. Создайте его: python -m venv --system-site-packages .venv"
}

$env:PYTHONPATH = $backend

function Invoke-Alembic {
    Push-Location $backend
    try {
        & $python -m alembic @args
    }
    finally {
        Pop-Location
    }
}

switch ($Action) {
    'setup' {
        if (-not (Test-Path (Join-Path $backend '.env'))) {
            Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
            Write-Host 'Создан backend\.env из .env.example'
        }
        & $python -m pip install -r (Join-Path $backend 'requirements-dev.txt')
        New-Item -ItemType Directory -Force -Path (Join-Path $backend 'var') | Out-Null
        Write-Host 'Готово. Далее: .\scripts\dev.ps1 migrate'
    }
    'migrate' {
        Invoke-Alembic upgrade head
    }
    'revision' {
        Invoke-Alembic revision --autogenerate -m $Message
    }
    'run' {
        Write-Host "API: http://127.0.0.1:$Port  (Swagger: http://127.0.0.1:$Port/docs)"
        Push-Location $backend
        try {
            & $python -m uvicorn app.main:app --reload --host 127.0.0.1 --port $Port
        }
        finally {
            Pop-Location
        }
    }
    'test' {
        Push-Location $backend
        try {
            & $python -m pytest -q
        }
        finally {
            Pop-Location
        }
    }
    'lint' {
        Push-Location $backend
        try {
            & $python -m ruff check .
            & $python -m ruff format --check .
        }
        finally {
            Pop-Location
        }
    }
    'smoke' {
        & $python (Join-Path $backend 'scripts\smoke_http.py') --base-url $BaseUrl
    }
}
