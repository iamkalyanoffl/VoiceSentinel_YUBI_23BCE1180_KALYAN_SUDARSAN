import hashlib
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .models import Event, Finding
from .engine.rules import evaluate_all
def to_dict(r):
    return {"event_id":r.event_id,"conversation_id":r.conversation_id,"sequence":r.sequence,"event_type":r.event_type,"actor":r.actor,"text":r.text,"metadata":r.metadata_json or {}}
def ingest(db,p):
    old=db.scalar(select(Event).where(Event.event_id==p.event_id))
    if old:
        # Idempotency is valid only when the same key is replayed with the same
        # payload. Reusing an event_id for different data is a conflict.
        same = (
            old.conversation_id == p.conversation_id
            and old.sequence == p.sequence
            and old.event_type == p.event_type
            and old.actor == p.actor
            and old.text == p.text
            and (old.metadata_json or {}) == p.metadata
        )
        if not same:
            raise ValueError("event_id already exists with a different payload")
        return old,False
    row=Event(event_id=p.event_id,conversation_id=p.conversation_id,sequence=p.sequence,event_type=p.event_type,actor=p.actor,text=p.text,metadata_json=p.metadata)
    db.add(row)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        # Resolve a concurrent retry of the same event_id as idempotent.
        old=db.scalar(select(Event).where(Event.event_id==p.event_id))
        if old:
            same = (
                old.conversation_id == p.conversation_id
                and old.sequence == p.sequence
                and old.event_type == p.event_type
                and old.actor == p.actor
                and old.text == p.text
                and (old.metadata_json or {}) == p.metadata
            )
            if same: return old,False
            raise ValueError("event_id already exists with a different payload")
        raise ValueError("Duplicate sequence number for this conversation")
    db.refresh(row); return row,True
def audit(db,cid,semantic_evaluator=None):
    rows=db.scalars(select(Event).where(Event.conversation_id==cid).order_by(Event.sequence)).all()
    events=[to_dict(r) for r in rows]
    # Normalize both evaluator outputs into one serializable representation.
    normalized=[]
    for finding in evaluate_all(events):
        normalized.append({"rule_id":finding.rule_id,"severity":finding.severity,
                           "explanation":finding.explanation,
                           "evidence_event_ids":finding.evidence_event_ids,
                           "source":"deterministic","confidence":None})
    semantic_status = "disabled"
    semantic_error = None
    if semantic_evaluator is not None:
        try:
            # Semantic findings are additive only; deterministic findings are immutable.
            for finding in semantic_evaluator.evaluate(events):
                normalized.append({**finding,"source":"semantic_model"})
            semantic_status = "completed"
        except Exception as exc:  # provider outage / malformed model output
            semantic_status = "error"
            semantic_error = type(exc).__name__

    db.query(Finding).filter(Finding.conversation_id==cid).delete()
    result=[]
    for item in normalized:
        evidence=item["evidence_event_ids"]
        key=hashlib.sha256((cid+item["rule_id"]+"|".join(evidence)).encode()).hexdigest()
        db.add(Finding(finding_key=key,conversation_id=cid,rule_id=item["rule_id"],
                       severity=item["severity"],explanation=item["explanation"],
                       evidence_event_ids=evidence,source=item.get("source","deterministic"),
                       confidence=item.get("confidence")))
        result.append({k:item[k] for k in ("rule_id","severity","explanation","evidence_event_ids","source","confidence") if k in item and item[k] is not None})
    db.commit()
    return {"conversation_id":cid,"event_count":len(events),"finding_count":len(result),
            "findings":result,"semantic_evaluation":{"status":semantic_status,"error_type":semantic_error}}
