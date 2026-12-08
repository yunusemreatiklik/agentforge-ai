$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
function Check { if ($LASTEXITCODE -ne 0) { throw 'Previous command failed' } }
docker build -t agentforge:local .; Check
kind create cluster --name agentforge; Check
kind load docker-image agentforge:local --name agentforge; Check
kubectl apply -f infra/k8s/namespace.yaml; Check
kubectl apply -f infra/k8s/demo-stack.yaml; Check
kubectl -n agentforge rollout status deployment/api --timeout=600s; Check
kubectl -n agentforge rollout status deployment/worker --timeout=600s; Check
kubectl -n agentforge port-forward svc/api 8000:8000
