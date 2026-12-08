# Local performance design (v0.4)

## Profiles for a Windows workstation

The primary use case is a 6-core/12-thread Intel Core i7-9750H laptop, 8 GB RAM and a 4 GB NVIDIA GTX 1650 GPU with SSD storage. These are the intended target specifications, not hardware available to the validation environment.

| Profile | Services | Recommended use |
| --- | --- | --- |
| Fast local (default) | API, SQLite WAL, one independent worker with two threads | Development, interview demo, deterministic agent workflows |
| Direct only | API, SQLite WAL | Lowest background resource use; no durable queue worker |
| Local with model | Fast local plus optional Gemini API | Model-based advisory; external model latency and cost apply |
| Full infrastructure | Docker Compose: PostgreSQL/pgvector, RabbitMQ, Redis, MCP, LangGraph, Grafana, Prometheus, Jaeger, MLflow | Integration and platform-engineering demonstration |
| Kubernetes | Existing Helm/kind manifests and KEDA configuration | Deployment validation, not everyday laptop development |

Windows: double-click `START_FAST.cmd` after extracting the archive, or run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local.ps1`. The first run requires 64-bit Python 3.11–3.13 (3.12 preferred) and downloads dependencies; subsequent starts skip installation when the requirements and Python version match. Use `-ForceInstall` if packages are manually changed. `-DirectOnly` skips the worker; `-WorkerThreads 4` allows four outstanding local jobs, though SQLite serializes writes and the Python GIL limits CPU-heavy throughput. Default 2 is intentionally conservative, not a measured optimum for the target laptop. `-WithTests` installs development dependencies and runs tests before launch. The launcher binds to loopback. `-EnableLLM` permits inherited Gemini settings; by default the launcher clears cloud-model and distributed-service settings for that process. Do not copy secrets into source files. A separate PowerShell process keeps your parent environment unchanged. The supervisor checks ports and process readiness before opening the browser. `START_LIGHT.cmd` uses direct mode; `TEST_LOCAL.cmd` runs the tests without launching services.

The fast profile deliberately does not require GPU or Docker. GPU acceleration has no material benefit for these small lexical vector operations and deterministic workflow; actual local neural models would require a separate inference backend and measurement. The GPU is not used by the current application. Cloud model latency cannot be inferred from local deterministic benchmarks.

## Performance changes and invariants

* Precompute seven immutable corpus document vectors; sparse, sorted hash feature representations preserve the original normalized scoring and tie order. No user prompt or result is cached. Existing PostgreSQL vector format remains dense and compatible.
* Reuse the compiled LangGraph graph rather than compile every request. Optional dependency unavailable locally; graph execution must still be verified through full CI.
* SQLite WAL with FULL synchronous durability; allows concurrent reads while writes commit. Never disable fsync merely to obtain higher benchmark throughput. Store on a local disk, not a network share or cloud-synced directory; shut down processes before moving/copying the database, or use SQLite's backup API.
* Retrieve job result and lease metadata in one joined SQL read, without decoding original task JSON. Keep transactional outbox, fencing, retries, approvals, and idempotency.
* Bound local worker concurrency to 1–8 threads; adaptive poll 25–250 ms, immediate wake on completed futures. Browser polls at 100 ms then exponentially backs off to 1.5 s, with a 180 s deadline. No automatic infrastructure mutation.
* Cheap authentication and local admission checks avoid thread pool dispatch; remote Redis admission stays off the event loop.
* Skip package installation on repeated Windows launches. Optional full infrastructure remains available; it is not started by the fast profile.

## Reproduction

`python -m pytest -q --cov=agentforge` and `python scripts/evaluate.py` validate behavior. `python scripts/benchmark_local.py` sends 200 mixed retail/engineering requests using eight concurrent HTTP clients. `python scripts/compare_performance.py ../agentforge-ai-v0.3 --rounds 5` compares alternating same-host runs and a 10,000-query retrieval microbenchmark. Keep other programs idle for meaningful comparisons. `python scripts/queue_smoke.py` checks duplicate submission, approval uniqueness and process restart recovery. Results include measurement noise; never equate synthetic throughput with live LLM capacity.

## Remaining full-stack bottlenecks

MCP currently starts a subprocess per invocation; a persistent MCP session or streamable HTTP service could improve full-stack latency, but requires real dependency and protocol validation. MLflow logging is synchronous and may dominate full-stack requests. Use fast local profile for interactive development; do not claim full-stack performance until measured. Neither a Windows benchmark nor Docker/Kubernetes/real Gemini validation was possible in the current environment.

## Measured local launcher footprint

See `evidence/local-launcher-v04.json` for actual startup and combined process RSS, direct request and queued completion measurements on the current validation host. RSS sums can count shared pages more than once. Windows hardware has not been measured. The 8 GB machine should normally use the fast profile; direct mode is appropriate when available memory is limited. Do not run Docker Desktop, Kubernetes and a local LLM together on this machine as a default. Full-stack CI remains separate.
