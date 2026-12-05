# Problem 4 — AI Voice Agent Safety & Invariant Verification
**Candidate:** [Full Name] | **Institution/Roll:** VIT Chennai | [Roll Number]  
**Repository:** [GitHub URL] | **Target commit:** [Commit SHA]

## 1. Problem Definition
Voice agents may violate policy through unsafe responses, unauthorized tool use, missing consent, sensitive-data exposure or inconsistent behavior across turns. Message-level moderation cannot reliably detect violations dependent on event order or conversation state. VoiceSentinel audits structured traces and returns evidence-backed findings.

## 2. Solution Approach and Use Case
Events are validated and ordered by conversation sequence. Deterministic checks inspect sensitive-data patterns, consent and tool authorization. A temporal verifier detects sensitive actions without preceding consent, missing tool results and success claims after failed tool results. Findings include rule ID, severity, explanation and evidence event IDs. Stored traces can be replayed after policy changes. Optional semantic evaluation is additive and cannot suppress deterministic findings.

## 3. User Interface Design
A React dashboard summarizes conversations, events and severity-based findings. FastAPI exposes an OpenAPI interface at `/docs` for direct testing.

## 4. System Architecture & Technical Approach
FastAPI/Pydantic validates ingestion; SQLAlchemy persists events and findings. A modular deterministic rule engine is separated from API concerns. Temporal checks evaluate the complete ordered trace rather than network arrival order. Database uniqueness constraints enforce globally unique event IDs and unique `(conversation_id, sequence)` pairs. SQLite supports local execution; Docker Compose configures PostgreSQL with a persistent named volume. `/health` checks process liveness and `/ready` checks database connectivity. The optional OpenAI-compatible semantic adapter is disabled by default, validates structured outputs and is advisory only.

## 5. Invariants, Concurrency & Edge Conditions
Identical event-ID/payload retries are idempotent; conflicting payload reuse and sequence collisions are rejected. Sensitive tool calls require a preceding action-scoped consent grant and explicit authorization. Revocation invalidates consent for later actions. Tool results must follow invocations in logical sequence. Missing results and ambiguous reused action IDs are reported. Tests cover concurrent SQLite writers, arrival-order permutations, semantic-provider failure and file-backed persistence across fresh database engines. PostgreSQL runtime behavior still requires the Docker smoke check described in README.

## 6. Empirical Benchmarks & Performance Metrics
On Python 3.13.5/Linux x86_64, 10,000-event in-memory rule-engine medians were 31.479 ms (clean, 0 findings), 155.160 ms (violation-heavy, 40,000 findings) and 76.134 ms (mixed, 20,000 findings). These exclude HTTP, database, network and semantic-provider latency. The violation profile demonstrates that materializing many findings is substantially more expensive than a clean trace. Run the included benchmark commands on the target environment before making deployment claims.

## 7. Trade-Off Analysis & Scalability Limits
The rule engine is deterministic and explainable, but regex PII checks are not production DLP. The semantic model adds cost, latency and provider dependency, so it remains optional and cannot override hard rules. The supplied benchmark is not an end-to-end 100,000-daily-call SLA test. At 10x load, likely bottlenecks include database write contention, trace materialization and finding persistence. Next steps are measured PostgreSQL load tests, partitioned event storage, bounded audit batches and durable asynchronous workers. Enforcement must remain at the trusted tool gateway; this service is an audit layer.

## 8. AI Assistance Audit Log
[Complete this section with the actual AI assistants and developer tools used, what they contributed, and one real flawed suggestion or assumption that you personally identified and corrected. Do not claim an incident that did not occur.]
