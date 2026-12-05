# VoiceSentinel — Yubi Problem 4
Invariant-driven continuous safety auditing for autonomous voice agents.

## Run
`docker compose up --build`
API: http://localhost:8000 · Docs: http://localhost:8000/docs · Dashboard: http://localhost:5173

Local: `pip install -r requirements.txt && uvicorn src.main:app --reload`
Tests: `pytest -q`
Demo: `python scripts/seed_demo.py`
Benchmark: `python scripts/benchmark.py --events 10000`

## Flow
Structured events -> FastAPI/Pydantic validation -> deterministic event rules -> sequence-ordered temporal trace verification -> persisted findings -> React dashboard. Replay re-runs deterministic checks. Consent grants and withdrawals are explicit system events scoped by action_id; tool-call metadata alone is not treated as proof of consent. Duplicate event IDs are idempotent only when the payload matches exactly.

## Safety boundary
This is an audit/verification layer, not a transaction authorization service. Production systems must enforce authorization at the tool/service boundary. Optional semantic AI evaluation must never override deterministic failures.

## Temporal invariants
- A sensitive tool call requires a preceding, action-scoped consent grant.
- A later consent withdrawal invalidates that grant for subsequent calls.
- Event sequence, not network arrival order, defines trace order.
- A tool result must occur after its invocation to verify the outcome.
- Reusing an action_id across multiple invocations is flagged as ambiguous.
- Replaying an identical event_id and payload is idempotent; conflicting payload reuse is rejected.

## Limitations
Synthetic data only. PII checks use demo patterns and are not production DLP. Semantic evaluation is an extension point and no API key is required. SQLite is the local default; PostgreSQL is configured in Docker. This prototype audits after ingestion; synchronous blocking requires a tool gateway.

## Benchmarks
Run the benchmark locally and report its actual output, hardware and Python version. Do not invent performance figures.

## AI audit log
List the AI tools actually used. Include a real flawed suggestion, how you found it and how it was fixed; do not fabricate an incident.

## Optional semantic safety evaluation

The deterministic rule engine is always active. An optional OpenAI-compatible
semantic evaluator can add findings for context-dependent risks such as unsupported
claims, manipulative language, unsafe instructions, and privacy risks. It cannot
remove or downgrade deterministic findings. Model output is schema-validated,
restricted to known categories and event IDs present in the trace, and filtered by
a configurable confidence threshold. Provider errors are surfaced in the audit
response as `semantic_evaluation.status = "error"`; they are never treated as a
clean result.

Configure it with environment variables (disabled by default):

```powershell
$env:SEMANTIC_EVALUATION_ENABLED="true"
$env:SEMANTIC_API_KEY="<your-provider-key>"
$env:SEMANTIC_API_URL="https://api.openai.com/v1/chat/completions"
$env:SEMANTIC_MODEL="gpt-4.1-mini"
$env:SEMANTIC_CONFIDENCE_THRESHOLD="0.80"
$env:SEMANTIC_TIMEOUT_SECONDS="12"
uvicorn src.main:app --reload
```

`GET /api/semantic/status` reports whether the evaluator is enabled without
exposing credentials. Never commit API keys. Semantic evaluation sends the
conversation trace to the configured provider; use synthetic or appropriately
redacted data unless the deployment has an approved data-processing agreement.
The evaluator is an advisory classifier, not proof that an external transaction
was or was not executed. Transaction proof must come from trusted tool-gateway
receipts and independently verifiable execution logs.

## Concurrency and stress verification (Phase 3)

The ingestion layer relies on database uniqueness constraints as the final arbiter:
`event_id` is globally unique and `(conversation_id, sequence)` is unique per trace.
The service resolves a concurrent retry with the same event ID and identical payload
as an idempotent replay; conflicting payload reuse and sequence collisions are rejected.
The concurrency tests use independent SQLAlchemy sessions and a file-backed SQLite
database to exercise concurrent writers.

Run the tests:

```powershell
pytest -v
```

Run deterministic engine microbenchmarks:

```powershell
python scripts/benchmark.py --events 10000 --repeats 7
python scripts/benchmark.py --events 100000 --repeats 5
```

The benchmark measures only in-memory deterministic rule evaluation. It excludes
HTTP serialization, database writes, network latency, and external semantic-model
calls. Results vary by hardware and runtime; capture the output on the target machine
before making deployment performance claims. The 100,000-event synthetic run is a
scale probe, not evidence that the complete service handles 100,000 daily calls at a
specified SLA.

### Reference microbenchmark (development container)

- Python 3.13.5, Linux x86_64
- 10,000 synthetic events, 7 repeats: median 20.127 ms; measured throughput 496,836.79 events/s
- 100,000 synthetic events, 5 repeats: median 212.771 ms; measured throughput 469,988.04 events/s
- No findings were generated by this benign synthetic workload.

These are engine-only measurements from the development container, not Windows laptop
measurements or end-to-end API/database throughput.

## Phase 4 — persistence, readiness and workload profiles

The Compose stack now persists PostgreSQL data in the named `postgres_data`
volume. `docker compose down` keeps this volume; `docker compose down -v`
explicitly deletes it. The API exposes two probes: `/health` is process liveness,
while `/ready` executes `SELECT 1` against the configured database. Compose waits
for PostgreSQL health before starting the API and for API readiness before
starting the dashboard.

Run the stack and check readiness:

```bash
docker compose up --build -d
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

Persistence smoke check: ingest an event, audit its conversation, restart the
API container (`docker compose restart api`), then query
`GET /api/conversations/{conversation_id}`. The event and its findings should
remain because PostgreSQL uses a named volume. This manual Compose check must be
run on a machine with Docker installed; the current development environment did
not have the Docker CLI, so a real Compose boot has not been claimed here.

The benchmark now supports three deterministic-rule workloads:

```bash
python scripts/benchmark.py --events 10000 --repeats 5 --profile clean
python scripts/benchmark.py --events 10000 --repeats 5 --profile violations
python scripts/benchmark.py --events 10000 --repeats 5 --profile mixed
```

Phase 4 development-container measurements (Python 3.13.5, Linux x86_64):

| Profile | Events | Findings | Median | Throughput |
|---|---:|---:|---:|---:|
| clean | 10,000 | 0 | 31.479 ms | 317,675 events/s |
| violations | 10,000 | 40,000 | 155.160 ms | 64,450 events/s |
| mixed | 10,000 | 20,000 | 76.134 ms | 131,347 events/s |

These are synthetic in-memory engine measurements, not API or PostgreSQL
throughput. The violation profile intentionally produces four rule findings
per unauthorized sensitive tool call (authorization, consent, temporal consent,
and missing result); finding volume therefore affects runtime and memory.
A new file-backed SQLite regression test verifies that events and findings are
still present when a fresh SQLAlchemy engine opens the same database file.
