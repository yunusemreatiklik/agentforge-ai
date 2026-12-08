# AgentForge AI v0.7.0

[![CI validation](https://github.com/yunusemreatiklik/agentforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/yunusemreatiklik/agentforge-ai/actions/workflows/ci.yml)

A portfolio engineering platform combining an AI retail agent (SleepMatch-inspired synthetic catalog) with internal engineering operations. It provides a deterministic, inspectable multi-agent workflow, a separate knowledge service, optional LLM advice, human review, message queues, and deployment/observability configurations. The original SleepMatch submission is not modified. This is a **local demo**, not a production SaaS or a claim of commercial deployment.

## Verified baseline and v0.7 changes

- [GitHub Actions run 48053555106](https://github.com/yunusemreatiklik/agentforge-ai/actions/runs/48053555106), commit `d87dac1` (8 December 2026): **all six jobs passed** — Python, Chromium, Windows, Docker Compose, Kubernetes/Kind and Trivy. This is the v0.6.1 security-patched baseline, not the v0.7 test result.
- [Run 48052431783](https://github.com/yunusemreatiklik/agentforge-ai/actions/runs/48052431783): 242 tests passed; 83% statement coverage; RabbitMQ/LangGraph/MCP/A2A/pgvector stack smoke passed on Compose and Kind. Helm lint/template passed; Helm installation and KEDA scaling are not verified.
- The [security scan](https://github.com/yunusemreatiklik/agentforge-ai/actions/runs/48053555106/job/147433146667) passed after upgrading Debian OpenSSL and zstd packages; the configured policy covers fixable HIGH/CRITICAL findings in the application image, not all security risks.
- v0.7 replaces local-model free-text workflow advice with constrained evidence selection: the model selects an allowlisted ID, and application code renders a canonical, source-labelled fact. Invalid selections abstain. Gemini remains optional, unverified advice; the exhausted cloud budget is unchanged. This does not verify upstream data or prove general model accuracy.
- [v0.7 validation and limitations](evidence/VALIDATION-v07.md).

```mermaid
flowchart LR
    UI[Web dashboard / API] --> API[FastAPI]
    API --> Direct[Direct workflow]
    API --> Queue[Durable job + outbox]
    Queue --> Worker[Worker / RabbitMQ]
    Worker --> Direct
    Direct --> Guard[Security + supervisor]
    Guard --> Retail[Retail / business]
    Guard --> Ops[Engineering / DevOps]
    Retail --> QA[QA + evaluation]
    Ops --> QA
    Retail --> Knowledge[A2A knowledge / lexical RAG]
    Ops --> Knowledge
    Retail --> MCP[Allowlisted MCP tools]
    Ops --> MCP
    QA --> Ground[Optional local LLM fact selection]
    Ground --> Result[Canonical fact or abstain]
    QA --> Review[Human review audit]
    Review --> DB[(SQLite / PostgreSQL)]
    Queue --> DB
    API --> Obs[Prometheus / OTLP / Grafana]
    Worker --> Obs
```

The diagram shows supported paths and optional components, not an externally hosted production service. Human review records a decision only; it never executes infrastructure changes.

## Historical Windows handoff and v0.6.1 hardening

The supplied Windows evidence records 219 successful tests (historical bootstrap report), Chrome end-to-end testing, actual LangGraph/MCP stdio, local llama.cpp model inference, PostgreSQL/pgvector, Redis, Prometheus, Grafana and MLflow file tracking. Gemini function selection and structured JSON were observed, but the final QA advisory was not validated. The ten-attempt validation allowance is exhausted. This release carries a nonsecret budget checkpoint so the source-only export cannot silently reset that allowance. In that historical release, local model output was **unverified advice**; a successful inference does not demonstrate factual accuracy. At the time of this historical handoff, Docker/Kubernetes and RabbitMQ were unverified; the later CI runs above supersede that limitation. See [handoff validation](evidence/VALIDATION-v061.md).

The v0.6.1 patch makes malformed local model responses fall back safely, isolates cached Gemini response objects, and retains the consumed budget across a new database. It never makes new paid or free Gemini requests during validation. No API key, downloaded model or runtime database is shipped.

## Fast workstation mode (recommended)

Extract the archive to a local SSD and double-click `START_FAST.cmd` (64-bit Python 3.11–3.13 supported by the launcher; 3.12 recommended). The first launch installs core dependencies; later launches skip pip if requirements are unchanged and imports succeed. The API and bounded durable worker run locally on SQLite WAL. The supervisor checks both services before opening the browser and stops the entire local stack if a service exits. No model download, GPU or Docker required. For lower resource use, double-click `START_LIGHT.cmd` (direct-only). `TEST_LOCAL.cmd` installs test dependencies and runs tests without starting the server. Optional PowerShell arguments: `-DirectOnly`, `-WorkerThreads 4`, `-WithTests`, `-EnableLLM`, `-ForceInstall`, `-NoBrowser`, `-SetupOnly`. See [Turkish quick start](docs/BASLANGIC-TR.md).

Performance design, tradeoffs and comparison procedure: [docs/PERFORMANCE.md](docs/PERFORMANCE.md). Full-stack deployments remain available below.

## v0.5 reliability and hostile-input hardening

- Strict JSON boundary: reject malformed UTF-8, duplicate object keys, non-finite numbers and deep nesting with controlled 400 responses; schema violations remain 422. Validation errors no longer echo submitted values.
- The local launcher enforces loopback Host names and same-origin browser mutations. This is a local-demo safeguard, not multi-tenant authentication or public deployment security.
- Invalid/unavailable A2A evidence and MCP failures produce controlled 503 responses; queued work follows the existing bounded retry policy. Invalid optional model/Prometheus responses fall back safely. Explicitly disabled queues stay disabled.
- New deterministic stress test uses real HTTP and two independent worker processes, including a forcibly terminated lease owner, API restart, duplicate admissions, concurrent approval decisions and SQLite integrity verification. The interrupted lease is deliberately shortened to two seconds in the test child only; production/demo runtime lease remains unchanged.
- See [v0.5 validation](evidence/VALIDATION-v05.md) for measured results and remaining blockers.

## Quick start (Windows, no Docker)

From the extracted repository in PowerShell, with Python 3.12 installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn agentforge.api:app --host 127.0.0.1 --port 8000
```

Open http://localhost:8000 (dashboard), http://localhost:8000/docs (OpenAPI) or http://localhost:8000/metrics. Direct mode is offline and needs no API key. For offline durable queued execution, run `scripts/start-local.ps1` instead (starts API and an independent SQLite worker). The dashboard uses native HTML/CSS/JS, not React.

## Full local stack (Docker Desktop)

Start Docker Desktop with Linux containers, then from the repository:

```powershell
Copy-Item .env.example .env
# Optionally edit .env to set GEMINI_API_KEY, LLM_AGENT_MODE=1, or an API key.
docker compose up -d --build --wait --wait-timeout 300
.\.venv\Scripts\python.exe scripts/smoke.py
```

Alternatively run `scripts/start.ps1` and then `scripts/validate.ps1` (Python 3.12 required). If API key is set, export the same `AGENTFORGE_API_KEY` in the shell for smoke tests. Run `docker compose logs -f api worker knowledge` for troubleshooting and `docker compose down` to stop services. `docker compose down -v` destroys local volumes. No paid cloud is required; Gemini calls may incur charges if enabled.

| Service | Local address |
| --- | --- |
| AgentForge | http://localhost:8000 |
| Grafana (admin/localdemo) | http://localhost:3000 |
| Prometheus | http://localhost:9090 |
| RabbitMQ (agentforge/localdemo) | http://localhost:15672 |
| Jaeger | http://localhost:16686 |
| MLflow | http://localhost:5000 |

These are deliberately loopback-only demo endpoints with example credentials, not secure public services.

## Architecture

```mermaid
flowchart TD
  UI[Dashboard] --> API[FastAPI gateway]
  API --> Redis[Redis rate limit]
  API -->|Direct| G[Multi-agent workflow]
  API -->|Queued| MQ[RabbitMQ]
  MQ --> W[Worker]
  W --> G
  G --> S[Security and supervisor]
  S --> B[Business / integration / DevOps agents]
  B -->|MCP stdio| Tools[Read-only catalog and runbook tools]
  B -->|A2A JSON-RPC| K[Knowledge agent service]
  K --> PG[PostgreSQL + pgvector]
  B --> Q[QA and evaluation]
  Q --> A[Human decision audit]
  Q --> ML[MLflow]
  API --> PG
  W --> PG
  API --> P[Prometheus]
  W --> P
  P --> GF[Grafana]
  G --> OT[OpenTelemetry / Jaeger]
```

Eight workflow roles: security, supervisor, knowledge, business, integration, DevOps, QA, evaluation. The native state machine is the dependency-light implementation; LangGraph is the full-stack orchestration option. Knowledge retrieval is a separately hosted A2A v0.3 JSON-RPC `message/send` subset with an agent card; not full A2A conformance. MCP uses an actual stdio client and bundled read-only tools when `MCP_ENABLED=1`. RAG evidence is drawn from a curated synthetic corpus using deterministic normalized feature hashing (256-dimensional lexical vectors), with optional pgvector cosine search. No claim of neural embeddings or external document ingestion. Gemini can add separate optional advisory calls in business, DevOps and QA; model output is explicitly unverified and never authorizes actions. This is a hybrid agent system, not eight autonomous LLMs.

## API examples

POST `/v1/run` with:

```json
{"mode":"retail","prompt":"Find a cooling mattress","budget":800,"firmness":6,"hot":true,"position":"side"}
```

Engineering mode example:

```json
{"mode":"engineering","prompt":"Investigate backlog","incident":"queue_backlog"}
```

Incident type is a **simulated input**. A real, read-only Prometheus snapshot is also fetched when `PROMETHEUS_URL` is configured. The user may approve or reject a suggested action via `POST /v1/approvals/{id}` with `{"decision":"approved","reviewer":"Demo","reason":"Reviewed"}`. No infrastructure action executes, even after approval. Reviewer is self-reported in this demo.

`POST /v1/jobs` durably commits a job and its outbox metadata in one transaction. Supply an optional `Idempotency-Key` header: repeating the same payload returns the same ID; changing the payload with that key returns HTTP 409. When RabbitMQ is enabled, the API attempts immediate publication and workers relay undispatched or lost messages. `GET /v1/jobs/{id}` includes lease/attempt progress. SQLite local queue mode can be tested without Docker. Leases fence terminal results, retries are bounded, and the approval record and terminal result commit atomically. Read [reliability details](docs/RELIABILITY.md). `GET /v1/knowledge?q=queue%20backlog` retrieves evidence; `/v1/operations` queries fixed metrics. `/v1/capabilities` reports runtime configuration. Optional `X-API-Key` protects v1 endpoints and optional `X-Review-Key` separately protects decisions; these are shared keys, not individual identity. Redis or an in-memory fallback implements a global rate limit, not per-user quotas.

### Optional model tool calling

Set `GEMINI_API_KEY` and `LLM_TOOL_MODE=1` to enable two-turn, bounded Gemini GenerateContent function calling for Business, DevOps and QA. Each role can read only its allowlisted, already validated workflow evidence. The model cannot supply arbitrary arguments, execute commands, override business rules or grant approval. Maximum three distinct tool requests and two model requests per role. Mocked contract tests verify request/response behavior and policy boundaries; actual Gemini tool selection and structured JSON were observed on Windows, but the full advisory flow was partial and the authorized request allowance is exhausted. See [demo walkthrough](docs/DEMO.md).

## Kubernetes / Helm / KEDA

Use a disposable local kind cluster. Start with `scripts/kind.ps1` (Docker, kind, kubectl required), which builds and loads the image, applies the namespace and full demo manifest, checks rollouts, and port-forwards the API. In another terminal run `python scripts/smoke.py`. To install via Helm instead of applying the stack directly:

```powershell
helm upgrade --install agentforge infra/helm/agentforge -n agentforge --create-namespace
kubectl -n agentforge port-forward svc/api 8000:8000
```

Load `agentforge:local` into the cluster first. The Helm demo chart uses a fixed `agentforge` namespace; do not install both manifest and chart for the same resources. Kubernetes state uses `emptyDir` and is lost on pod replacement. Compose has named volumes. For actual deployments use managed/persistent services, secret management, network policy, TLS, signed images, resource/availability testing and authentication. To enable optional KEDA, install the KEDA operator following its official documentation, create an `agentforge-config` secret with `RABBITMQ_URL=amqp://agentforge:localdemo@rabbit:5672/` (local demo only), then `kubectl apply -f infra/k8s/keda.optional.yaml`. Do not expose the local demo credentials externally. Scaling has not been tested here. The old `apps.yaml` is a minimal v0.1 starter; use `demo-stack.yaml` instead. `scripts/generate_k8s.py` regenerates the stack from Compose; copy the result to the Helm template if changed. Prometheus rule definitions and additional Grafana panels cover queue failures and model tool-call decisions; no Alertmanager notification delivery is configured.

## Validation

```powershell
.\.venv\Scripts\python.exe -m pytest -q --cov=agentforge --cov-report=term-missing
.\.venv\Scripts\python.exe scripts/evaluate.py
.\.venv\Scripts\python.exe scripts/local_smoke.py
.\.venv\Scripts\python.exe scripts/queue_smoke.py
.\.venv\Scripts\python.exe scripts/benchmark_local.py
# Full dependencies needed for OTLP and MCP:
.\.venv\Scripts\python.exe -m pip install -r requirements-full.txt
.\.venv\Scripts\python.exe scripts/trace_smoke.py
# Browser E2E (optional):
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts/browser_smoke.py
```

Evidence files in `evidence/` record actual results, including the separate-process HTTP integration, actual OTLP protobuf export, two-worker queue recovery and a 200-request local HTTP benchmark. v0.5 local suite: 204 passed, 3 skipped, 79% overall statement coverage. v0.3 historical suite: 116 passed, 3 skipped, 77% overall statement coverage. The queue module and job runner each reached 100% in the local suite. See versioned `*-v03` files. The local regression dataset contains 64 synthetic scenarios; it is not a model accuracy benchmark. GitHub Actions has now executed all six jobs on the security-patched v0.6.1 baseline (see the linked runs above). `tests/load/workflow.js` is an optional k6 load script (set `REQUESTS_PER_MINUTE` sufficiently high in a disposable local instance); it has not been executed. The local environment cannot install missing packages or run Docker/Kubernetes. These were the historical Linux limitations. The imported Windows reports document live pgvector, Redis, Grafana, MLflow file tracking, LangGraph, MCP and Chrome verification, and partial Gemini execution. RabbitMQ and Kubernetes were subsequently verified in GitHub CI. KEDA remains unverified. Helm lint/template, Compose config, kubeconform and actionlint passed on Windows; static checks do not establish deployment success.

## Security and limitations

- Read-only allowlisted tools; no shell access, arbitrary URL fetching, infrastructure changes or secret exposure via tools. Prompt-injection filtering is a basic heuristic, not comprehensive protection. No multi-tenant isolation or strong identity/authz. Local demo configuration only.
- Synthetic products/runbooks; lexical retrieval and rule-based recommendations. Do not claim medical advice, real product availability, neural retrieval accuracy, model training, production SLOs or verified autonomous decisions.
- Optional LLM, MLflow and monitoring have independent service requirements. Dependency ranges and image tags are not a validated lockfile or supply-chain audit. No exactly-once guarantee or high availability. The DB outbox and leases are implemented and tested locally; PostgreSQL/pgvector passed a standalone live Windows profile, and the combined RabbitMQ/PostgreSQL integration passed the baseline GitHub Compose and Kind smoke tests. No heartbeat or tenant isolation. Optional KEDA configuration is not a verified scaling deployment.
- Use actual executed results in a CV, distinguish implemented integration code from live-validated experience. The public repository is available at https://github.com/yunusemreatiklik/agentforge-ai.

## References

- A2A v0.3: https://a2a-protocol.org/v0.3.0/specification/
- MCP SDK: https://github.com/modelcontextprotocol/python-sdk
- MLflow Tracking: https://mlflow.org/docs/latest/tracking/
- LangGraph: https://reference.langchain.com/python/langgraph/graph/state/StateGraph
- aio-pika: https://docs.aio-pika.com/quick-start.html
- KEDA: https://keda.sh/docs/
- Gemini function-calling migration reference: https://ai.google.dev/gemini-api/docs/migrate-to-interactions
