import pytest

import monitor


REJECTED = {
    "ok": True, "decision": "wait", "plan": None, "reject": "بيانات قديمة",
    "gate": {"accepted": False, "reason_code": "stale_candles",
             "reasons": [{"code": "stale_candles", "message": "بيانات قديمة"}]},
}


def test_monitor_reject_never_creates_signal(monkeypatch):
    created = []
    monkeypatch.setattr(monitor.gate, "evaluate", lambda *a, **k: REJECTED)
    monkeypatch.setattr(monitor.db, "create_signal", lambda *a, **k: created.append(a) or 1)

    res = monitor.process_symbol("XAUUSD", {}, {"live_price": 1.0, "kind": "gold"})

    assert res["decision"] == "wait"
    assert created == []


def test_monitor_accept_path_creates_signal(monkeypatch):
    accepted = {
        "ok": True, "decision": "buy", "plan": {"entry": 1.0, "stop_loss": 0.99,
                                                "take_profit_1": 1.01, "take_profit_2": 1.02,
                                                "leverage": "1:50", "atr": 0.005},
        "validation_score": 80, "total": 50, "bull_weight": 0.6, "bear_weight": 0.1,
        "engines": [], "smc": {}, "tf_results": {}, "news": {"avg": 0.0},
        "decimals": 2, "validation_label": "", "validation_breakdown": [],
        "gate": {"accepted": True, "reason_code": "accepted"},
    }
    created = []
    monkeypatch.setattr(monitor.gate, "evaluate", lambda *a, **k: accepted)
    monkeypatch.setattr(monitor, "reassess", lambda *a, **k: None)
    monkeypatch.setattr(monitor.db, "create_signal", lambda *a, **k: created.append(a) or 42)
    monkeypatch.setattr(monitor, "_queue", lambda msg: None)
    monkeypatch.setattr(monitor, "flush_outbox", lambda: None)
    monkeypatch.setattr(monitor, "get_open_signals", lambda: [])
    monkeypatch.setattr(monitor, "daily_loss_limit_reached", lambda: False)
    monkeypatch.setattr(monitor, "set_meta", lambda *a, **k: None)

    res = monitor.process_symbol("XAUUSD", {}, {"live_price": 1.0, "kind": "gold",
                                                "session": "London"})

    assert res["decision"] == "buy"
    assert len(created) == 1
    assert created[0][0] == "XAUUSD"


def test_gate_rejection_reason_is_not_replaced(monkeypatch):
    rejected = dict(REJECTED)
    rejected["reject"] = "السوق مغلق"
    rejected["gate"]["reasons"] = [{"code": "market_closed", "message": "السوق مغلق"}]
    monkeypatch.setattr(monitor.gate, "evaluate", lambda *a, **k: rejected)
    monkeypatch.setattr(monitor.db, "create_signal", lambda *a, **k: 1)

    res = monitor.process_symbol("XAUUSD", {}, {"live_price": 1.0, "kind": "gold"})

    assert res["reject"] == "السوق مغلق"