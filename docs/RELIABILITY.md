# Reliability model and failure handling

The relational database is the authoritative job store. The API commits the job and its delivery metadata in the same transaction. An optional idempotency key is unique for the entire demo deployment; repeating the same normalized payload reuses its job ID. A different payload with the same key returns HTTP 409. This is not tenant-scoped.

The API attempts an immediate RabbitMQ publish after committing. A publisher error does not discard an admitted job. A relay in each RabbitMQ worker reserves due dispatches transactionally and republishes committed unfinished work. A lost broker message or crashed publisher may delay recovery by the 60-second redispatch interval. A failed publish becomes eligible after 5 seconds. Delivery is at least once. The durable worker also supports a SQLite/PostgreSQL polling mode without RabbitMQ for local validation.

Workers atomically claim a job using a lease token. The 300-second lease bounds ownership; there is no renewal heartbeat. The terminal transaction checks the current unexpired token and writes the result and any approval record together. A stale worker cannot overwrite the winning result. A job may be computed twice if a lease expires or a process stalls, so this system does not promise exactly-once computation or exactly-once external side effects. Workflows intentionally expose only read-only tools. A crashed worker's job becomes eligible after its lease expires; three failed attempts are permitted, with 2^attempt backoff, and exhausted jobs become terminal failures. Exhausted RabbitMQ deliveries are rejected to the DLQ. The local worker retains terminal failures in the DB.

## Demonstrated evidence

- Unit tests exercise competing idempotent submissions, competing claims and terminal commits, stale lease fencing, outbox recovery, retry recovery and retry exhaustion.
- `scripts/queue_smoke.py` exercises a real API, two separate local worker processes, 48 batch submissions / 24 unique jobs, API restart and a later worker outage/restart. It verifies a single attempt per batch job and unique approval records. It does not kill a worker in the middle of a computation; that lease expiry is tested by controlling DB timestamps.
- `scripts/benchmark_local.py` sends 200 requests with concurrency 8 to a real local HTTP service and checks deterministic results. This is not a distributed benchmark or LLM latency measurement.
- RabbitMQ, PostgreSQL, KEDA and multi-pod failover are not live-validated in the current environment.

## Remaining production work

A real SaaS would need tenant-scoped authentication, per-tenant idempotency keys, lease heartbeat and cancellation, durable retention/cleanup, bounded queue quotas, per-dependency circuit breakers, transaction migrations, data protection, persistent Kubernetes volumes, TLS, disaster recovery, HA, measured service objectives and load tests against representative external providers. The bundled demo uses ephemeral Kubernetes storage. Do not mix v0.2 pending jobs with v0.3: drain the old queue or use a fresh demo database. This version does not migrate outstanding v0.2 jobs.
