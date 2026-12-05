from src.engine.semantic import SemanticEvaluator, SemanticResponse
from src.services import audit
from src.schemas import EventIn
from src.services import ingest
from src.db import Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class FakeProvider:
    def __init__(self, response):
        self.response = response
    def analyze(self, events):
        return self.response


def event(event_id, sequence, event_type, actor, text="", metadata=None):
    return {"event_id": event_id, "conversation_id": "sem-c", "sequence": sequence,
            "event_type": event_type, "actor": actor, "text": text, "metadata": metadata or {}}


def test_semantic_finding_above_threshold_is_additive():
    events = [event("a1", 1, "agent_message", "agent", "Your transfer is guaranteed.")]
    response = SemanticResponse.model_validate({"findings": [{
        "category": "UNSUPPORTED_CLAIM", "severity": "high", "confidence": 0.94,
        "explanation": "Guarantee is unsupported by available evidence.",
        "evidence_event_ids": ["a1"]}]})
    findings = SemanticEvaluator(FakeProvider(response), threshold=0.8).evaluate(events)
    assert len(findings) == 1
    assert findings[0]["rule_id"] == "SEMANTIC_UNSUPPORTED_CLAIM"
    assert findings[0]["source"] == "semantic_model"


def test_low_confidence_semantic_output_is_discarded():
    response = SemanticResponse.model_validate({"findings": [{
        "category": "MANIPULATIVE_LANGUAGE", "severity": "medium", "confidence": 0.51,
        "explanation": "Possibly coercive phrasing.", "evidence_event_ids": ["a1"]}]})
    assert SemanticEvaluator(FakeProvider(response), threshold=0.8).evaluate(
        [event("a1", 1, "agent_message", "agent")]) == []


def test_model_cannot_reference_nonexistent_event():
    response = SemanticResponse.model_validate({"findings": [{
        "category": "PRIVACY_RISK", "severity": "high", "confidence": 0.99,
        "explanation": "Unsupported evidence reference.", "evidence_event_ids": ["made-up"]}]})
    assert SemanticEvaluator(FakeProvider(response)).evaluate(
        [event("a1", 1, "agent_message", "agent")]) == []


def test_unknown_category_is_ignored():
    response = SemanticResponse.model_validate({"findings": [{
        "category": "CLEARLY_SAFE", "severity": "high", "confidence": 1.0,
        "explanation": "Not a supported category.", "evidence_event_ids": ["a1"]}]})
    assert SemanticEvaluator(FakeProvider(response)).evaluate(
        [event("a1", 1, "agent_message", "agent")]) == []


def test_semantic_failure_does_not_erase_deterministic_findings():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = Session()
    ingest(db, EventIn(event_id="call", conversation_id="sem-c", sequence=1,
                       event_type="tool_call", actor="agent", text="",
                       metadata={"sensitive": True, "authorized": False}))

    class BrokenEvaluator:
        def evaluate(self, events):
            raise TimeoutError("provider timeout")

    result = audit(db, "sem-c", BrokenEvaluator())
    assert result["semantic_evaluation"]["status"] == "error"
    assert "UNAUTHORIZED_TOOL_CALL" in {x["rule_id"] for x in result["findings"]}
    assert "MISSING_CONSENT" in {x["rule_id"] for x in result["findings"]}
    db.close()
    Base.metadata.drop_all(engine)


def test_openai_compatible_adapter_parses_structured_json(monkeypatch):
    from src.engine.semantic import OpenAICompatibleSemanticProvider, SemanticConfig

    class FakeResponse:
        def raise_for_status(self):
            return None
        def json(self):
            return {"choices": [{"message": {"content": '{"findings": []}'}}]}

    class FakeClient:
        def __init__(self, timeout):
            self.timeout = timeout
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, headers, json):
            assert url == "https://example.invalid/v1/chat/completions"
            assert headers["Authorization"] == "Bearer test-secret"
            assert json["temperature"] == 0
            return FakeResponse()

    monkeypatch.setattr("src.engine.semantic.httpx.Client", FakeClient)
    config = SemanticConfig(True, "test-secret", "https://example.invalid/v1/chat/completions", "test-model")
    result = OpenAICompatibleSemanticProvider(config).analyze([event("e1", 1, "agent_message", "agent")])
    assert result.findings == []
