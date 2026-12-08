# v0.7.0 — validation record (8 December 2026)

## Verified v0.6.1 baseline

- [CI run 48053555106, commit d87dac1](https://github.com/yunusemreatiklik/agentforge-ai/actions/runs/48053555106): six successful jobs. Docker and Kubernetes deployment smoke tests passed; Helm lint/template only. Trivy passed its fixable HIGH/CRITICAL policy after four OS packages were updated. This does not certify all dependencies or deployments.
- [CI run 48052431783](https://github.com/yunusemreatiklik/agentforge-ai/actions/runs/48052431783): 242 passing tests, 83% statement coverage, successful real Compose/Kind smoke; the original Trivy action reference failed. Subsequent runs corrected it.
- On Windows, 242/242 tests and 64/64 synthetic regression cases passed. Two 200-request offline HTTP benchmarks completed without failure. The stress test completed 257 unique jobs, rejected 600 invalid inputs, recovered a terminated worker lease and checked database integrity. A real local llama.cpp run made five model requests, but its free-text advisory confused a similarity score with a percentage and invented task statistics. No further cloud model calls were authorized.

## New v0.7 local validation

| Test | Result |
|---|---|
| Pytest including new constrained selection tests | 253 passed, 3 skipped (LangGraph/MCP unavailable in this environment) |
| Statement coverage (local optional dependencies absent) | 82% |
| Synthetic deterministic regression | 64/64 passed |
| Separate-process local HTTP smoke | Passed |
| JavaScript syntax check | Passed |
| Browser E2E | Attempted; local Chromium navigation blocked by environment policy; CI revalidation needed |

The new tests exercise malicious/invalid fact selections, duplicate JSON keys, unavailable/non-finite metrics, typed source attribution, bounded five-request workflow, safe abstention and agent-only mode. They mock local model responses, not model inference. Real llama.cpp constrained selection and the full v0.7 CI run remain to be validated. No paid API calls were made. No claim of general factual accuracy, full A2A conformance, Helm installation, KEDA scaling, or production readiness.

The model now chooses an allowed evidence ID, and the application renders the corresponding fact rather than displaying generated free-text in the local workflow. Invalid output is withheld. Upstream evidence quality and fact relevance still matter; Gemini's legacy unverified advisory is unchanged. Human review does not execute mutations.
