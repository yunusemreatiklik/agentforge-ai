# Five-minute technical walkthrough

1. Start the dependency-light local version with `scripts/start-local.ps1` on Windows. The native workflow and independent SQLite worker require no LLM key or Docker. The dashboard displays actual runtime settings.
2. In retail mode, select side sleeper, budget £700, firmness 6 and Runs hot. Submit. Explain deterministic ranking, knowledge evidence, QA checks, and why the sample catalog is clearly synthetic.
3. Switch to engineering mode and simulate a queue backlog. Inspect the diagnosis, source runbook, trace and proposed actions. Approve with the human review UI. Show that no infrastructure action executes.
4. Switch to queued mode and submit a task. Explain idempotency, job leases, outbox recovery, and retry fencing. Run `python scripts/queue_smoke.py` to reproduce the restart evidence.
5. Open `/docs` and `/metrics`. Explain bounded tool authority, Prometheus counters, Grafana panels and optional OpenTelemetry. Demonstrate the full-stack services only if the local Compose smoke test has actually passed.

Optional: supply your own `GEMINI_API_KEY` and set `LLM_TOOL_MODE=1`. The model selects allowlisted, argument-free evidence tools and returns unverified advice. It cannot change deterministic ranking, execute commands, approve actions or deploy software. Provider calls may cost money and live validation is required.

## Interview discussion

- Why relational admission + at-least-once delivery? It prevents a broker publish failure from losing an accepted job. Exactly-once computation is not guaranteed.
- Why native and LangGraph modes? The native state machine makes the core offline and testable; LangGraph is an optional orchestration implementation.
- Why MCP vs A2A? MCP exposes tools, while the independent knowledge service uses a narrow A2A message/send subset. Neither full-stack transport has been validated together with RabbitMQ here.
- Why human review? An AI recommendation is not authorization. The review record is audited but does not execute changes.
- Why separate model advice and rules? Stable eligibility and security constraints are deterministic; probabilistic advice may be useful but is not a source of authority.
