import gate


def test_blocks_signal_when_market_closed(monkeypatch):
    fake = {"ok": True, "decision": "buy", "plan": {"entry": 1}, "validation_score": 90}
    monkeypatch.setattr(gate.consensus_engine, "evaluate", lambda *a, **k: dict(fake))
    monkeypatch.setattr(gate, "market_is_open", lambda meta: False)
    res = gate.evaluate({}, {})
    assert res["decision"] == "wait" and res["plan"] is None
    assert res["reject"] == "السوق مغلق"
