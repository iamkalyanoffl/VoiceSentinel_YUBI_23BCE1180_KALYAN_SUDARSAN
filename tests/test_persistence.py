"""File-backed persistence regression: data must survive session/process boundaries."""
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

from src.db import Base
from src.models import Event, Finding
from src.schemas import EventIn
from src.services import ingest, audit


def test_events_and_audit_findings_survive_new_database_engine(tmp_path):
    database = tmp_path / "persistent.db"
    url = f"sqlite:///{database.as_posix()}"
    first_engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(first_engine)
    FirstSession = sessionmaker(bind=first_engine, autoflush=False, autocommit=False)

    payload = EventIn(
        event_id="persistent-event", conversation_id="persistent-call", sequence=1,
        event_type="tool_call", actor="agent", text="",
        metadata={"action_id": "payment-1", "sensitive": True, "authorized": False},
    )
    with FirstSession() as db:
        ingest(db, payload)
        result = audit(db, "persistent-call")
        assert result["finding_count"] >= 1
    first_engine.dispose()

    second_engine = create_engine(url, connect_args={"check_same_thread": False})
    SecondSession = sessionmaker(bind=second_engine, autoflush=False, autocommit=False)
    try:
        with SecondSession() as db:
            assert db.scalar(select(func.count(Event.id))) == 1
            assert db.scalar(select(func.count(Finding.id))) >= 1
            stored = db.scalar(select(Event).where(Event.event_id == "persistent-event"))
            assert stored.conversation_id == "persistent-call"
    finally:
        second_engine.dispose()
