# v0.4 validation and limitations

- Local unit/API tests: 143 passed, 3 skipped; 77% coverage of the `agentforge` package. See `local-validation-v04.txt`. The launcher tests are included in the test count but the launcher script is outside package coverage.
- Local deterministic regression: see `regression-v04.json`.
- Alternating five-run v0.3/v0.4 HTTP benchmark: see `performance-comparison-v04-final.json`; 200 requests at eight concurrent clients per run, no model calls. Median throughput 328.19 → 508.68 requests/s, median p95 71.901 → 39.020 ms. Seven-document retrieval microbenchmark 298.61 → 19.841 µs. These are measurements from the test host, not the intended Windows laptop.
- Real supervisor smoke: `local-launcher-v04.json` records startup, combined RSS, real direct and queued HTTP calls, child-failure cleanup. The Python supervisor was executed; the Windows PowerShell bootstrap was not executed on this host.
- The full Docker Compose, RabbitMQ, PostgreSQL, Kubernetes, Helm, KEDA, Grafana and real Gemini integrations remain unverified in a live deployment here; no claim of production readiness. CI workflows, including a new Windows job, are supplied but have not been executed on GitHub.
- No GPU inference, no real LLM accuracy or model-quality measurements. The native workflow and RAG ranking preserve deterministic behavior; the lexical hashing retriever is not a neural embedding model. Full synchronization and durable job semantics remain enabled.
