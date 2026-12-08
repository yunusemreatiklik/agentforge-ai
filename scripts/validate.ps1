$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not (Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements-dev.txt -r requirements-full.txt
if ($LASTEXITCODE) { throw 'Dependencies failed' }
& $python -m pytest -q --cov=agentforge
if ($LASTEXITCODE) { throw 'Tests failed' }
& $python scripts/evaluate.py
if ($LASTEXITCODE) { throw 'Regression failed' }
& $python scripts/queue_smoke.py
if ($LASTEXITCODE) { throw 'Durable queue smoke failed' }
& $python scripts/smoke.py
if ($LASTEXITCODE) { throw 'Stack smoke failed' }
