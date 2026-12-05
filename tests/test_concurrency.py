"""Concurrency regression tests for event-ingestion invariants."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from src.db import Base
from src.models import Event
from src.schemas import EventIn
from src.services import ingest


def _session_factory(path: Path):
    engine = create_engine(
        f"sqlite:///{path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_pre_ping=True,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, autocommit=False)


def test_concurrent_retries_of_same_event_are_idempotent(tmp_path):
    engine, sessions = _session_factory(tmp_path / "concurrent-idempotency.db")
    payload = EventIn(
        event_id="same-event", conversation_id="concurrent-call", sequence=1,
        event_type="user_message", actor="user", text="hello", metadata={},
    )

    def submit(_):
        with sessions() as db:
            row, created = ingest(db, payload)
            return row.event_id, created

    try:
        with ThreadPoolExecutor(max_workers=12) as pool:
            outcomes = list(pool.map(submit, range(48)))
        assert all(event_id == "same-event" for event_id, _ in outcomes)
        assert sum(created for _, created in outcomes) == 1
        with sessions() as db:
            assert db.scalar(select(func.count(Event.id))) == 1
    finally:
        engine.dispose()


def test_concurrent_distinct_events_cannot_claim_same_sequence(tmp_path):
    engine, sessions = _session_factory(tmp_path / "concurrent-sequence.db")

    def submit(index):
        payload = EventIn(
            event_id=f"event-{index}", conversation_id="same-conversation", sequence=1,
            event_type="user_message", actor="user", text=f"message-{index}", metadata={},
        )
        with sessions() as db:
            try:
                ingest(db, payload)
                return "created"
            except ValueError:
                return "conflict"

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(submit, range(16)))
        assert outcomes.count("created") == 1
        assert outcomes.count("conflict") == 15
        with sessions() as db:
            assert db.scalar(select(func.count(Event.id))) == 1
    finally:
        engine.dispose()
