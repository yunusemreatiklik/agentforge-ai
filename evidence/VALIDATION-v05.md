# v0.5 validation record

## Executed on the local Linux test host (Python 3.13.5)

- 204 passed, 3 skipped, 79% package statement coverage (`local-validation-v05.txt`). Baseline v0.4 rerun: 143 passed, 3 skipped. Added 61 regression/unit cases.
- 64/64 deterministic workflow scenarios (`regression-v05.json`); not model accuracy.
- Real independent-process HTTP and A2A integration (`local-http-smoke-v05.json`), real OTLP HTTP protobuf transfer (`local-otlp-smoke-v05.json`), and two-worker restart smoke (`local-queue-smoke-v05.json`).
- Real stress (`stress-v05.json`): 500 malformed and 100 schema-invalid HTTP requests rejected; 512 submissions, 256 unique jobs, 257 completed including crash recovery. Two worker processes with two threads each. API restart, forcibly killed lease owner with a test-only two-second lease, and 32 conflicting review decisions (one commit, 31 conflicts). SQLite integrity_check: ok, 257 job rows, 129 approval rows.
- Single 200-request benchmark: 516.83 req/s, p95 33.944 ms, zero failures (`local-benchmark-v05.json`). Three-run alternating v0.4/v0.5 comparison: median throughput 546.33 → 502.18 req/s; median p95 40.788 → 43.248 ms (`performance-comparison-v05.json`). This is synthetic loopback traffic, not a production or physical Windows benchmark.
- Python supervisor: 323.8 MiB summed RSS for fast mode, 212.0 MiB for direct mode, child-failure cleanup verified (`local-launcher-v05.json`). RSS includes shared pages; not unique RAM or total Windows consumption.
- JavaScript syntax checked with Node. Chromium browser E2E attempted with installed Chromium, blocked by administrator network policy (`browser-v05.txt`). No browser pass claimed.

## Remaining limits

Three optional tests skipped (MCP/LangGraph). Docker, Kubernetes, Helm, KEDA, RabbitMQ, PostgreSQL/pgvector, Redis, Grafana and MLflow live integration remain unverified here. No actual Gemini key or model-quality benchmark used. No Windows PowerShell or physical laptop test. GitHub CI not run. Local security checks are not a penetration test; no public SaaS or multi-tenant readiness claimed. Stress test does not establish exactly-once computation or indefinite uptime. Previous version evidence is retained for comparison.
