from datetime import datetime, timezone, timedelta

import pytest

import tracker


@pytest.fixture
def env(monkeypatch):
    e = {"signals": [], "outbox": [], "events": [], "sent": [], "online": True}

    def transition(sig, state, price, note=""):
        row = next(x for x in e["signals"] if x["id"] == sig["id"])
        if row["state"] != sig["state"]:
            return False
        row["state"] = state
        e["events"].append((sig["id"], state, price, note))
        return True

    def send(text):
        if e["online"]:
            e["sent"].append(text)
        return e["online"], ""

    monkeypatch.setattr(tracker.store, "get_open_signals",
                        lambda: [dict(x) for x in e["signals"] if x["state"] in ("open", "tp1_hit")])
    monkeypatch.setattr(tracker.store, "transition_signal", transition)
    monkeypatch.setattr(tracker.store, "load_outbox", lambda: list(e["outbox"]))
    monkeypatch.setattr(tracker.store, "save_outbox", lambda items: e.update(outbox=list(items)))
    monkeypatch.setattr(tracker, "send", send)
    monkeypatch.setattr(tracker, "flush_outbox", lambda: None)
    return e


def signal(sid=1, hours_ago=5, **kw):
    created = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return {"id": sid, "symbol": "EURUSD", "direction": "buy", "state": "open",
            "entry": 1.1000, "stop_loss": 1.0950, "take_profit_1": 1.1050,
            "take_profit_2": 1.1100, "created_at": created.isoformat(), **kw}


def test_cancel_is_logged_once(env):
    env["signals"] = [signal()]
    assert tracker.cancel_signal(1, "test cancel") is True
    assert tracker.cancel_signal(1, "test cancel") is False
    assert [e[1] for e in env["events"]] == ["cancelled"]
    assert len(env["outbox"]) == 1


def test_cancel_does_not_resend_after_restart(env):
    env["signals"] = [signal()]
    tracker.cancel_signal(1, "test cancel")
    # محاكاة إعادة تشغيل: الإشارة أصبحت مغلقة لن تظهر في المفتوحة
    env["signals"][0]["state"] = "cancelled"
    assert tracker.cancel_signal(1, "test cancel") is False
    assert len(env["outbox"]) == 1


def test_recover_uses_live_prices(monkeypatch, env):
    env["signals"] = [signal()]
    calls = []
    monkeypatch.setattr(tracker, "check_signals",
                        lambda live, sym, candles=None: calls.append((live, sym)))

    assert tracker.recover_open_signals({"EURUSD": 1.1060}) == 1
    assert calls == [(1.1060, "EURUSD")]


def test_recover_skips_symbol_without_price(monkeypatch, env):
    env["signals"] = [signal()]
    calls = []

    def boom(sym):
        raise AssertionError("should not fetch")

    monkeypatch.setattr("data_engine.get_all_timeframes", boom)
    assert tracker.recover_open_signals({}) == 0
    assert calls == []