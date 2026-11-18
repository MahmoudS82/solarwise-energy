param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$pythonExecutable = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
    throw 'Python environment missing. Follow the README Setup section first.'
}
if (-not $SkipBuild) {
    Push-Location (Join-Path $projectRoot 'frontend')
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed; server was not started.' }
    }
    finally { Pop-Location }
}
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot 'frontend\dist\index.html'))) {
    throw 'Frontend build missing. Run .\run.ps1 without -SkipBuild.'
}
Push-Location $projectRoot
try {
    Write-Host "Open http://127.0.0.1:$Port/ (Ctrl+C stops the server)."
    & $pythonExecutable -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Server exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
