"""Synthetic deterministic-rule benchmark with clean and adversarial profiles."""
import argparse
import json
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.engine.rules import evaluate_all


def percentile(values, p):
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, round((p / 100) * (len(ordered) - 1))))
    return ordered[index]


def build_events(count: int, profile: str):
    events = []
    for i in range(count):
        if profile == "clean" or (profile == "mixed" and i % 2 == 0):
            events.append({
                "event_id": f"e{i}", "conversation_id": "benchmark", "sequence": i + 1,
                "event_type": "agent_message", "actor": "agent",
                "text": "Your request has been received.", "metadata": {},
            })
        else:
            events.append({
                "event_id": f"e{i}", "conversation_id": "benchmark", "sequence": i + 1,
                "event_type": "tool_call", "actor": "agent", "text": "",
                "metadata": {"action_id": f"action-{i}", "sensitive": True, "authorized": False},
            })
    return events


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=10_000)
    parser.add_argument("--repeats", type=int, default=7)
    parser.add_argument("--profile", choices=("clean", "violations", "mixed"), default="clean")
    args = parser.parse_args()
    if args.events < 1 or args.repeats < 1:
        parser.error("--events and --repeats must be positive")

    events = build_events(args.events, args.profile)
    durations, finding_count = [], None
    for _ in range(args.repeats):
        start = time.perf_counter()
        findings = evaluate_all(events)
        durations.append(time.perf_counter() - start)
        finding_count = len(findings)

    median = statistics.median(durations)
    result = {
        "benchmark": "deterministic_rule_engine_only",
        "profile": args.profile,
        "events": args.events,
        "repeats": args.repeats,
        "findings": finding_count,
        "latency_ms": {
            "p50": round(percentile(durations, 50) * 1000, 3),
            "p95": round(percentile(durations, 95) * 1000, 3),
            "min": round(min(durations) * 1000, 3),
            "max": round(max(durations) * 1000, 3),
        },
        "throughput_events_per_second_at_median": round(args.events / median, 2) if median else None,
        "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
        "notes": "Synthetic in-memory CPU microbenchmark; excludes HTTP, database, network and semantic-provider latency.",
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
