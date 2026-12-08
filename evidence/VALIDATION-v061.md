# AgentForge v0.6.1 — validation and handoff

## Imported Windows evidence (v0.6 Codex export)

These are previously generated reports from the user's Windows workstation, not fresh execution on this Linux host. The latest `windows-test-cmd.txt` records **219 passed**; earlier `windows-tests.txt` records 214 passed. `windows-browser_smoke.json` records actual Chrome E2E with no page errors. `windows-cmd.json` verifies FAST and LIGHT launchers and cleanup. The local model profile used SmolLM2-135M-Instruct Q4_K_M via llama.cpp, CPU, two threads, and actual LangGraph, MCP and A2A execution. Some generated model advice is factually unreliable, despite successful inference: the report explicitly labels it unverified. It must not be presented as validated reasoning quality.

| Profile | Imported result |
|---|---|
| PostgreSQL 16.2 and pgvector 0.6.2 | passed |
| Redis rate limiting | passed (2 accepted, 1 limited) |
| Prometheus | passed (1 live target, rules loaded; some rate metrics null) |
| Grafana 12.1.0 | passed (6 panels and Prometheus source) |
| MLflow | passed (local file tracking) |
| Gemini | partial: 10 attempts exhausted, tool selection and JSON worked, QA fell back |
| Windows launch | FAST 137.0 MiB summed process RSS, 2.433 s startup; LIGHT 82.7 MiB, 1.321 s |
| RabbitMQ | not verified; empty JSON report and failed command record |
| Compose, Helm, Kubernetes manifests, Actions syntax | static validation passed, not live deployment |

## New local Linux validation (v0.6.1)

- `local-validation-v061.txt`: 239 passed, 3 skipped, 81% statement coverage. Optional LangGraph and MCP dependencies unavailable on this host.
- `regression-v061.json`: 64/64 deterministic synthetic cases.
- `local-http-smoke-v061.json`: live HTTP API and separate A2A knowledge service.
- `local-queue-smoke-v061.json`: 48 submissions, 24 unique completed jobs; restart recovery.
- `stress-v061.json`: 600 malformed requests rejected, 512 admissions, 256 unique jobs plus one recovered crash job, 32 concurrent review decisions, 1 commit, SQLite integrity OK. First combined command timed out; independent rerun passed.
- `local-otlp-smoke-v061.json`: real OTLP HTTP protobuf transmission to a temporary local receiver.
- `local-benchmark-v061.json`: 200 synthetic requests, 0 failures, 414.7 requests/s, p95 37.437 ms. No LLM; not comparable directly to Windows hardware.
- `local-launcher-v061.json`: both modes passed and cleanly stopped children on failure; FAST 323.7 MiB summed process RSS on Linux.
- Dashboard JavaScript syntax check passed.

## Changes and safety

1. Carry forward the previously consumed 10-attempt Gemini validation budget in `agentforge/gemini_budget_checkpoint.json`. It is a nonsecret floor; both fresh SQLite and PostgreSQL ledgers respect it. Do not remove or lower the checkpoint or delete a ledger to obtain more calls. No live model call was made in this patch. Any additional real provider allowance requires explicit authorization and separate cost verification.
2. Validate local model envelope, choices and messages. Malformed results use deterministic fallback instead of breaking the workflow. Malformed optional token metadata does not invalidate good content.
3. Return independent copies of cached model responses, preventing mutation of shared cache state.
4. Improve packaging exclusions and document latest verified results. Raw stderr logs and runtime databases are intentionally omitted from the release ZIP; original uploaded archive remains unchanged.

Remaining: real RabbitMQ, Docker Compose, Kubernetes, KEDA and GitHub Actions execution; complete Gemini advisory quality and end-to-end live model validation; stronger model quality evaluation and production auth/tenant isolation. Windows checks for this patch itself are pending. No claim of production readiness.
