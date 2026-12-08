# v0.3.0 validation scope

| Check | Result |
|---|---|
| Local pytest | 116 passed / 3 skipped |
| Coverage | 77% overall, 100% queue and runner modules |
| Synthetic regression | 64/64 |
| Separate A2A HTTP processes | Passed |
| OTLP export to local receiver | Passed |
| Durable local queue, 2 workers, API/worker restart | Passed; 24/24 batch jobs, 48 batch submissions |
| Live local HTTP benchmark | 200/200 successful requests, concurrency 8; see JSON |
| JS syntax | Passed (`node --check`) |
| Compose / RabbitMQ / PostgreSQL / pgvector / Redis | Not run: Docker missing |
| MCP / LangGraph | Three tests skipped: packages missing |
| Kubernetes / Helm / KEDA | Configuration only; CLIs unavailable |
| Prometheus server / Grafana / MLflow / Jaeger | Configured, not run; metric endpoint and OTLP export tested independently |
| Gemini function calling | Mocked contract tests only; no live key |
| Chromium browser | Not run successfully here; CI configured |
| Trivy / GitHub Actions | Configured, not executed |

Runtime Python: 3.13.5. Docker and CI target Python 3.12. Missing package installation could not resolve LangGraph in this environment. No claim of production readiness or real LLM accuracy. The v0.3 source has not been pushed to GitHub.
