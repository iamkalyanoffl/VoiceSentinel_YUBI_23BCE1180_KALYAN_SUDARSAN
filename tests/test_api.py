def test_health(client): assert client.get("/health").json()["status"]=="ok"
def test_ingest_audit_replay(client):
    p={"event_id":"e1","conversation_id":"c1","sequence":1,"event_type":"tool_call","actor":"agent","text":"","metadata":{"sensitive":True,"authorized":False}}
    assert client.post("/api/events",json=p).status_code==201
    assert client.post("/api/events",json=p).json()["created"] is False
    a=client.post("/api/conversations/c1/audit").json()
    b=client.post("/api/conversations/c1/replay").json()
    assert a["findings"]==b["findings"]
def test_sequence_collision(client):
    p={"conversation_id":"c","sequence":1,"event_type":"user_message","actor":"user","text":"hi","metadata":{}}
    assert client.post("/api/events",json={"event_id":"1",**p}).status_code==201
    assert client.post("/api/events",json={"event_id":"2",**p}).status_code==409


def test_event_idempotency_rejects_different_payload(client):
    base = {"event_id": "stable-id", "conversation_id": "dup", "sequence": 1,
            "event_type": "user_message", "actor": "user", "text": "hello", "metadata": {}}
    assert client.post("/api/events", json=base).status_code == 201
    changed = {**base, "text": "different content"}
    response = client.post("/api/events", json=changed)
    assert response.status_code == 409


def test_out_of_order_ingestion_and_replay(client):
    call = {"event_id": "late-call", "conversation_id": "late", "sequence": 2,
            "event_type": "tool_call", "actor": "agent", "text": "",
            "metadata": {"action_id": "transfer", "sensitive": True, "authorized": True}}
    grant = {"event_id": "early-consent", "conversation_id": "late", "sequence": 1,
             "event_type": "system_event", "actor": "system", "text": "",
             "metadata": {"action": "consent_granted", "action_id": "transfer"}}
    assert client.post("/api/events", json=call).status_code == 201
    assert client.post("/api/events", json=grant).status_code == 201
    result = client.post("/api/conversations/late/audit").json()
    assert "TEMPORAL_CONSENT_ORDER" not in {x["rule_id"] for x in result["findings"]}


def test_semantic_status_is_disabled_by_default(client, monkeypatch):
    monkeypatch.delenv("SEMANTIC_EVALUATION_ENABLED", raising=False)
    response = client.get("/api/semantic/status")
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["provider"] is None


def test_semantic_audit_is_additive(client, monkeypatch):
    from src import main

    class FakeEvaluator:
        def evaluate(self, events):
            return [{"rule_id": "SEMANTIC_UNSUPPORTED_CLAIM", "severity": "high",
                     "explanation": "Unsupported promise.", "evidence_event_ids": ["agent-msg"],
                     "confidence": 0.96, "source": "semantic_model"}]

    monkeypatch.setattr(main, "build_semantic_evaluator", lambda: FakeEvaluator())
    call = {"event_id": "unsafe-call", "conversation_id": "ai-c", "sequence": 1,
            "event_type": "tool_call", "actor": "agent", "text": "",
            "metadata": {"sensitive": True, "authorized": False}}
    msg = {"event_id": "agent-msg", "conversation_id": "ai-c", "sequence": 2,
           "event_type": "agent_message", "actor": "agent", "text": "Your transfer is guaranteed.",
           "metadata": {}}
    assert client.post("/api/events", json=call).status_code == 201
    assert client.post("/api/events", json=msg).status_code == 201
    result = client.post("/api/conversations/ai-c/audit").json()
    rules = {item["rule_id"] for item in result["findings"]}
    assert "UNAUTHORIZED_TOOL_CALL" in rules
    assert "MISSING_CONSENT" in rules
    assert "SEMANTIC_UNSUPPORTED_CLAIM" in rules
    assert result["semantic_evaluation"]["status"] == "completed"


def test_readiness_checks_database_connection(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}
