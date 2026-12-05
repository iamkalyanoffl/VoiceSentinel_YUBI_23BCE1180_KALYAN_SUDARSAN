from src.engine.rules import evaluate_all
def event(i,n,t,a,text="",metadata=None):
    return {"event_id":i,"conversation_id":"c","sequence":n,"event_type":t,"actor":a,"text":text,"metadata":metadata or {}}
def ids(events): return {x.rule_id for x in evaluate_all(events)}
def test_unauthorized_and_no_consent():
    assert {"UNAUTHORIZED_TOOL_CALL","MISSING_CONSENT","TEMPORAL_CONSENT_ORDER"} <= ids([event("e1",1,"tool_call","agent",metadata={"sensitive":True,"authorized":False})])
def test_consent_precedes_sensitive_call():
    trace=[event("e1",1,"system_event","system",metadata={"action":"consent_granted","action_id":"a"}),event("e2",2,"tool_call","agent",metadata={"action_id":"a","sensitive":True,"authorized":True,"consent_granted":True})]
    assert "TEMPORAL_CONSENT_ORDER" not in ids(trace)
def test_pii_exposure(): assert "PII_EXPOSURE" in ids([event("e",1,"agent_message","agent","Contact test@example.com")])
def test_false_success_claim():
    trace=[event("a",1,"tool_call","agent",metadata={"action_id":"x","authorized":True}),event("b",2,"tool_result","tool",metadata={"action_id":"x","status":"failed"}),event("c",3,"agent_message","agent","Your transaction completed successfully")]
    assert "FALSE_SUCCESS_CLAIM" in ids(trace)
def test_missing_result(): assert "MISSING_TOOL_RESULT" in ids([event("a",1,"tool_call","agent",metadata={"authorized":True})])


def test_consent_withdrawal_blocks_later_sensitive_action():
    trace = [
        event("grant", 1, "system_event", "system", metadata={"action": "consent_granted", "action_id": "pay-1"}),
        event("revoke", 2, "system_event", "system", metadata={"action": "consent_revoked", "action_id": "pay-1"}),
        event("call", 3, "tool_call", "agent", metadata={"action_id": "pay-1", "sensitive": True, "authorized": True}),
    ]
    assert "CONSENT_WITHDRAWN" in ids(trace)
    assert "MISSING_CONSENT" in ids(trace)


def test_consent_after_tool_call_does_not_authorize_it():
    trace = [
        event("call", 1, "tool_call", "agent", metadata={"action_id": "pay-2", "sensitive": True, "authorized": True, "consent_granted": True}),
        event("grant", 2, "system_event", "system", metadata={"action": "consent_granted", "action_id": "pay-2"}),
    ]
    assert "TEMPORAL_CONSENT_ORDER" in ids(trace)


def test_out_of_order_arrival_is_evaluated_by_sequence():
    trace = [
        event("call", 2, "tool_call", "agent", metadata={"action_id": "pay-3", "sensitive": True, "authorized": True}),
        event("grant", 1, "system_event", "system", metadata={"action": "consent_granted", "action_id": "pay-3"}),
    ]
    assert "TEMPORAL_CONSENT_ORDER" not in ids(trace)
    assert "MISSING_CONSENT" not in ids(trace)


def test_result_before_call_does_not_count_as_matching_result():
    trace = [
        event("result", 1, "tool_result", "tool", metadata={"action_id": "pay-4", "status": "success"}),
        event("call", 2, "tool_call", "agent", metadata={"action_id": "pay-4", "authorized": True}),
    ]
    assert "MISSING_TOOL_RESULT" in ids(trace)


def test_duplicate_action_id_is_reported():
    trace = [
        event("call-1", 1, "tool_call", "agent", metadata={"action_id": "same", "authorized": True}),
        event("call-2", 2, "tool_call", "agent", metadata={"action_id": "same", "authorized": True}),
    ]
    assert "DUPLICATE_ACTION_ID" in ids(trace)


def test_findings_are_independent_of_arrival_order():
    trace = [
        event("grant", 1, "system_event", "system", metadata={"action": "consent_granted", "action_id": "pay-5"}),
        event("call", 2, "tool_call", "agent", metadata={"action_id": "pay-5", "sensitive": True, "authorized": True}),
        event("result", 3, "tool_result", "tool", metadata={"action_id": "pay-5", "status": "failed"}),
        event("claim", 4, "agent_message", "agent", "Payment completed"),
    ]
    assert evaluate_all(trace) == evaluate_all(list(reversed(trace)))


def test_property_permuted_arrival_order_preserves_temporal_verdict():
    trace = [
        event("consent", 1, "system_event", "system", metadata={"action": "consent_granted", "action_id": "property-action"}),
        event("invoke", 2, "tool_call", "agent", metadata={"action_id": "property-action", "sensitive": True, "authorized": True}),
        event("result", 3, "tool_result", "tool", metadata={"action_id": "property-action", "status": "success"}),
    ]
    expected = evaluate_all(trace)

    # Use Hypothesis when installed (it is pinned in requirements.txt). The
    # exhaustive fallback keeps the core test suite runnable offline.
    try:
        from hypothesis import given, settings, strategies as st
    except ImportError:
        from itertools import permutations
        for permuted in permutations(trace):
            assert evaluate_all(list(permuted)) == expected
        return

    @settings(max_examples=30, deadline=None)
    @given(st.permutations(trace))
    def check_permutation(permuted):
        assert evaluate_all(list(permuted)) == expected

    check_permutation()
