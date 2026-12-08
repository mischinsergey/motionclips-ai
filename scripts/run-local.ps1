<#
.SYNOPSIS
    Starts the whole MotionClips AI stack locally: API, background worker and web UI.

.DESCRIPTION
    PIDs are stored in backend/var/run-local.json; logs go to backend/var/logs.
    Stop everything with: .\scripts\run-local.ps1 -Stop

.EXAMPLE
    .\scripts\run-local.ps1
    .\scripts\run-local.ps1 -BuildWeb
    .\scripts\run-local.ps1 -Stop
#>
param(
    [switch]$Stop,
    [int]$ApiPort = 8000,
    [int]$WebPort = 3000,
    [switch]$BuildWeb
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $repoRoot 'backend'
$frontend = Join-Path $repoRoot 'frontend'
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'
$logDir = Join-Path $backend 'var\logs'
$stateFile = Join-Path $backend 'var\run-local.json'

function Resolve-Node {
    $command = Get-Command node -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidate = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
    if (Test-Path $candidate) { return $candidate }
    throw 'Node.js is not installed. Install Node 20+ or set NODE_EXE.'
}

function Get-Pnpm {
    $command = Get-Command pnpm -ErrorAction SilentlyContinue
    if ($command) { return @{ Node = (Resolve-Node); Script = $command.Source } }
    $bundled = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\pnpm\bin\pnpm.mjs'
    if (Test-Path $bundled) { return @{ Node = (Resolve-Node); Script = $bundled } }
    throw 'pnpm is not found.'
}

if ($Stop) {
    if (-not (Test-Path $stateFile)) { Write-Host 'Nothing to stop.'; exit 0 }
    $state = Get-Content -Raw $stateFile | ConvertFrom-Json
    foreach ($entry in $state.processes) {
        try {
            Stop-Process -Id $entry.pid -Force -ErrorAction Stop
            Write-Host "stopped $($entry.name) (pid $($entry.pid))"
        }
        catch { Write-Host "$($entry.name) is not running anymore" }
    }
    Remove-Item $stateFile -Force -ErrorAction SilentlyContinue
    exit 0
}

if (-not (Test-Path $python)) {
    throw "Python environment not found: $python. Create it with: python -m venv --system-site-packages .venv"
}
if (Test-Path $stateFile) {
    Write-Host 'The stack looks already running. Stop it: .\scripts\run-local.ps1 -Stop'
    exit 1
}

New-Item -ItemType Directory -Force -Path $logDir | Out-Null
if (-not (Test-Path (Join-Path $backend '.env'))) {
    Copy-Item (Join-Path $backend '.env.example') (Join-Path $backend '.env')
    Write-Host 'Created backend\.env from the example.'
}

$env:PYTHONPATH = $backend
$env:NEXT_TELEMETRY_DISABLED = '1'

Write-Host 'Applying database migrations...'
Push-Location $backend
try {
    # alembic пишет INFO в stderr; при ErrorActionPreference=Stop это считается ошибкой.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'SilentlyContinue'
    & $python -m alembic upgrade head *> (Join-Path $logDir 'migrate.log')
    $migrateExit = $LASTEXITCODE
    $ErrorActionPreference = $previous
    if ($migrateExit -ne 0) { throw "Database migration failed, see $logDir\migrate.log" }
}
finally { Pop-Location }

$pnpm = Get-Pnpm
$env:PATH = "$(Split-Path -Parent $pnpm.Node);$env:PATH"
$started = @()

Write-Host 'Starting API...'
$apiCommand = "`"$python`" -m uvicorn app.main:app --host 127.0.0.1 --port $ApiPort > `"$logDir\api.out.log`" 2>&1"
$api = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $apiCommand -WorkingDirectory $backend -WindowStyle Hidden -PassThru
$started += @{ name = 'api'; pid = $api.Id }

Write-Host 'Starting worker...'
$workerCommand = "`"$python`" -m app.worker > `"$logDir\worker.out.log`" 2>&1"
$worker = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $workerCommand -WorkingDirectory $backend -WindowStyle Hidden -PassThru
$started += @{ name = 'worker'; pid = $worker.Id }

if ($BuildWeb) {
    Write-Host 'Building the web UI...'
    Push-Location $frontend
    try {
        $buildCommand = "`"$($pnpm.Node)`" `"$($pnpm.Script)`" build > `"$logDir\web.build.log`" 2>&1"
        $build = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $buildCommand -WorkingDirectory $frontend -WindowStyle Hidden -Wait -PassThru
        if ($build.ExitCode -ne 0) { throw "Web build failed, see $logDir\web.build.log" }
    }
    finally { Pop-Location }
}

Write-Host 'Starting the web UI...'
$webScript = if ($BuildWeb) { 'start' } else { 'dev' }
$webCommand = "`"$($pnpm.Node)`" `"$($pnpm.Script)`" $webScript > `"$logDir\web.out.log`" 2>&1"
$web = Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', $webCommand -WorkingDirectory $frontend -WindowStyle Hidden -PassThru
$started += @{ name = 'web'; pid = $web.Id }
@{ processes = $started; startedAt = (Get-Date).ToString('o') } |
    ConvertTo-Json -Depth 4 | Set-Content -Path $stateFile -Encoding UTF8

$apiOk = $false
$webOk = $false
for ($attempt = 0; $attempt -lt 45; $attempt++) {
    Start-Sleep -Seconds 2
    if (-not $apiOk) {
        try { $apiOk = (Invoke-WebRequest "http://127.0.0.1:$ApiPort/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { }
    }
    if (-not $webOk) {
        try { $webOk = (Invoke-WebRequest "http://127.0.0.1:$WebPort/login" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { }
    }
    if ($apiOk -and $webOk) { break }
}

Write-Host ''
Write-Host "API:        http://127.0.0.1:$ApiPort/docs  (health: $apiOk)"
Write-Host "Web UI:     http://127.0.0.1:$WebPort       (login: $webOk)"
Write-Host "Logs:       $logDir"
Write-Host 'Stop:       .\scripts\run-local.ps1 -Stop'
if (-not $webOk -and (Test-Path (Join-Path $logDir 'web.err.log'))) {
    Write-Host 'Web UI failed to start, last lines:'
    Get-Content (Join-Path $logDir 'web.err.log') -Tail 10
}

exit 0
