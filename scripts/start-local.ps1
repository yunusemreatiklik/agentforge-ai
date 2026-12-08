param(
    [string]$Database,
    [switch]$DirectOnly,
    [switch]$EnableLLM,
    [switch]$ForceInstall,
    [switch]$WithTests,
    [switch]$NoBrowser,
    [switch]$SetupOnly,
    [ValidateRange(1,8)][int]$WorkerThreads = 2,
    [ValidateRange(1024,65535)][int]$Port = 8000,
    [ValidateRange(1024,65535)][int]$WorkerMetricsPort = 8001
)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if ($Port -eq $WorkerMetricsPort -and -not $DirectOnly) { throw 'API and worker metrics ports must differ' }
# Use a supported 64-bit Python already installed. No administrator access needed.
$check = 'import sys; sys.exit(0 if (3,11)<=sys.version_info[:2]<=(3,13) and sys.maxsize>2**32 else 1)'
if (-not (Test-Path .venv\Scripts\python.exe)) {
    $created = $false
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($version in @('-3.12','-3.13','-3.11')) {
            & py $version -c $check 2>$null
            if ($LASTEXITCODE -eq 0) {
                & py $version -m venv .venv
                if ($LASTEXITCODE -ne 0) { throw 'Unable to create virtual environment' }
                $created = $true; break
            }
        }
    }
    if (-not $created -and (Get-Command python -ErrorAction SilentlyContinue)) {
        & python -c $check
        if ($LASTEXITCODE -eq 0) {
            & python -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw 'Unable to create virtual environment' }
            $created = $true
        }
    }
    if (-not $created) { throw 'Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/ and run START_FAST.cmd again.' }
}
$python = (Resolve-Path .venv\Scripts\python.exe).Path
& $python -c $check
if ($LASTEXITCODE) { throw 'Existing .venv is not compatible. Rename .venv and restart.' }
$requirementFile = if ($WithTests) {'requirements-dev.txt'} else {'requirements.txt'}
$hashFiles = @('requirements.txt')
if ($WithTests) { $hashFiles += 'requirements-dev.txt' }
$hash = & $python -c 'import hashlib,pathlib,sys; h=hashlib.sha256(sys.version.encode()); [h.update(pathlib.Path(p).read_bytes()) for p in sys.argv[1:]]; print(h.hexdigest())' @hashFiles
if ($LASTEXITCODE) { throw 'Unable to fingerprint requirements' }
$stamp = ".venv\agentforge-$requirementFile.sha256"
$installed = (Test-Path $stamp) -and ((Get-Content $stamp -Raw).Trim() -eq $hash)
if ($installed -and -not $ForceInstall) {
    & $python -c 'import fastapi,uvicorn,pydantic,httpx,prometheus_client,opentelemetry.trace,dotenv'
    if ($LASTEXITCODE) { $installed = $false }
}
if ($ForceInstall -or -not $installed) {
    Write-Host 'Installing dependencies (first run or requirements changed)...'
    & $python -m pip install --disable-pip-version-check -r $requirementFile
    if ($LASTEXITCODE) { throw 'Dependency installation failed. Check internet access and try again.' }
    & $python -m pip check
    if ($LASTEXITCODE) { throw 'Dependency consistency check failed' }
    Set-Content -Path $stamp -Value $hash
} else { Write-Host 'Dependencies unchanged; skipping pip.' }
if ($WithTests) { & $python -m pytest -q; if ($LASTEXITCODE) { throw 'Tests failed' } }
if ($SetupOnly) { Write-Host "Setup complete."; exit 0 }
$launchArgs = @('scripts/launch_local.py','--worker-threads',"$WorkerThreads",'--port',"$Port",'--worker-port',"$WorkerMetricsPort")
if ($Database) { $launchArgs += @('--database',$Database) }
if ($DirectOnly) { $launchArgs += '--direct-only' }
if ($EnableLLM) { $launchArgs += '--enable-llm' }
if ($NoBrowser) { $launchArgs += '--no-browser' }
& $python @launchArgs
if ($LASTEXITCODE) { throw 'AgentForge startup or runtime failed. See the messages above.' }
