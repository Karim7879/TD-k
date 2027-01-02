import gate


def test_blocks_signal_when_market_closed(monkeypatch):
    fake = {"ok": True, "decision": "buy", "plan": {"entry": 1}, "validation_score": 90}
    called = []
    monkeypatch.setattr(gate.consensus_engine, "evaluate",
                        lambda *a, **k: called.append(True) or dict(fake))
    monkeypatch.setattr(gate, "market_is_open", lambda meta: False)
    res = gate.evaluate({}, {"symbol": "EURUSD", "live_price": 1.1})
    assert res["decision"] == "wait" and res["plan"] is None
    assert res["reject"] == "السوق مغلق"
    assert res["gate"]["accepted"] is False
    assert res["closed"] is True
    assert res["live_price"] == 1.1
    assert called == []


def test_blocks_bad_data_before_consensus(monkeypatch):
    called = []
    monkeypatch.setattr(gate, "market_is_open", lambda meta: True)
    monkeypatch.setattr(gate.consensus_engine, "evaluate",
                        lambda *a, **k: called.append(True))

    res = gate.evaluate({}, {"symbol": "EURUSD"})

    assert res["decision"] == "wait"
    assert res["plan"] is None
    assert res["gate"]["accepted"] is False
    assert {item["code"] for item in res["gate"]["reasons"]} >= {
        "missing_candles", "missing_live_price"
    }
    assert res["gate"]["data_quality"] == "rejected"
    assert called == []


def test_marks_successful_consensus_as_gate_accepted(monkeypatch):
    expected = {"ok": True, "decision": "buy", "plan": {"entry": 1.1}}
    monkeypatch.setattr(gate, "market_is_open", lambda meta: True)
    monkeypatch.setattr(gate.data_quality, "audit", lambda data, meta: (data, []))
    monkeypatch.setattr(gate.consensus_engine, "evaluate", lambda *a, **k: expected)

    res = gate.evaluate({"1h": "clean"}, {"symbol": "EURUSD"})

    assert res["decision"] == "buy"
    assert res["gate"]["accepted"] is True
    assert res["gate"]["reason_code"] == "accepted"


def test_engine_failure_is_not_reported_as_accepted_wait(monkeypatch):
    monkeypatch.setattr(gate, "market_is_open", lambda meta: True)
    monkeypatch.setattr(gate.data_quality, "audit", lambda data, meta: (data, []))
    monkeypatch.setattr(gate.consensus_engine, "evaluate",
                        lambda *a, **k: {"ok": False, "error": "engine failed"})

    res = gate.evaluate({}, {})

    assert res["ok"] is False
    assert res["gate"]["accepted"] is False
    assert res["gate"]["reason_code"] == "engine_error"
