from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session
from .db import Base, engine, get_db, upgrade_schema
from .models import Event, Finding
from .schemas import EventIn
from .services import ingest, audit, to_dict
from .engine.semantic import build_semantic_evaluator, SemanticConfig

Base.metadata.create_all(bind=engine)
upgrade_schema()

app = FastAPI(title="VoiceSentinel API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """Liveness probe: the process is responding."""
    return {"status": "ok"}


@app.get("/ready")
def readiness(db: Session = Depends(get_db)):
    """Readiness probe: the configured database accepts queries."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database_unavailable") from exc
    return {"status": "ready", "database": "ok"}


@app.post("/api/events", status_code=201)
def create_event(p: EventIn, db: Session = Depends(get_db)):
    try:
        row, created = ingest(db, p)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    return {"created": created, "event": to_dict(row)}


@app.post("/api/conversations/{cid}/audit")
def run_audit(cid: str, db: Session = Depends(get_db)):
    try:
        evaluator = build_semantic_evaluator()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(503, str(exc))
    return audit(db, cid, evaluator)


@app.post("/api/conversations/{cid}/replay")
def replay(cid: str, db: Session = Depends(get_db)):
    try:
        evaluator = build_semantic_evaluator()
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(503, str(exc))
    return audit(db, cid, evaluator)


@app.get("/api/semantic/status")
def semantic_status():
    config = SemanticConfig.from_env()
    return {
        "enabled": config.enabled,
        "provider": "openai-compatible" if config.enabled else None,
        "model": config.model if config.enabled else None,
        "confidence_threshold": config.threshold,
    }


@app.get("/api/conversations")
def conversations(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Event.conversation_id, func.count(Event.id)).group_by(Event.conversation_id)
    ).all()
    return [{"conversation_id": cid, "event_count": count} for cid, count in rows]


@app.get("/api/conversations/{cid}")
def detail(cid: str, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Event).where(Event.conversation_id == cid).order_by(Event.sequence)
    ).all()
    if not rows:
        raise HTTPException(404, "Conversation not found")
    findings = db.scalars(select(Finding).where(Finding.conversation_id == cid)).all()
    return {
        "events": [to_dict(row) for row in rows],
        "findings": [
            {
                "rule_id": item.rule_id,
                "severity": item.severity,
                "explanation": item.explanation,
                "evidence_event_ids": item.evidence_event_ids,
                "source": item.source,
                "confidence": item.confidence,
            }
            for item in findings
        ],
    }


@app.get("/api/metrics")
def metrics(db: Session = Depends(get_db)):
    return {
        "conversations": db.scalar(select(func.count(func.distinct(Event.conversation_id)))) or 0,
        "events": db.scalar(select(func.count(Event.id))) or 0,
        "findings": db.scalar(select(func.count(Finding.id))) or 0,
        "critical": db.scalar(
            select(func.count(Finding.id)).where(Finding.severity == "critical")
        ) or 0,
    }
