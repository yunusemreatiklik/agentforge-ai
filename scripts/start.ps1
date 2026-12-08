$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
if ($LASTEXITCODE) { throw 'Invalid Compose configuration' }
docker compose up -d --build --wait --wait-timeout 300
if ($LASTEXITCODE) { throw 'Compose startup failed; run docker compose logs' }
Write-Host 'AgentForge: http://localhost:8000 | Grafana: http://localhost:3000 | Jaeger: http://localhost:16686 | MLflow: http://localhost:5000'
