# VoiceSentinel — Problem 4
Invariant-driven continuous safety auditing for autonomous voice agents.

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

## AI assistance audit log

### Tools used
- An AI chat assistant (Phase 4 design transcript): proposed the trusted tool-policy registry, consent/claim classifiers, PII detector, labeled corpora and probe script.
- Claude (Anthropic, Opus 5.5): applied that design , benchmark suite, risk tiers and counterfactual replay and drafted docs.

## Optional semantic safety evaluation

The deterministic rule engine is always active. An optional OpenAI-compatible
semantic evaluator can add findings for context-dependent risks such as unsupported
claims, manipulative language, unsafe instructions, and privacy risks. It cannot
remove or downgrade deterministic findings. Model output is schema-validated,
restricted to known categories and event IDs present in the trace, and filtered by
a configurable confidence threshold. Provider errors are surfaced in the audit
response as `semantic_evaluation.status = "error"`; they are never treated as a
clean result.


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
