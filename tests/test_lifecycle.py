from datetime import datetime, timezone, timedelta
import pandas as pd
import pytest
import tracker

@pytest.fixture
def env(monkeypatch):
    e = {"signals": [], "outbox": [], "sent": [], "online": True}

    def transition(sig, state, price, note=""):
        row = next(x for x in e["signals"] if x["id"] == sig["id"])
        row["state"] = state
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
    return e

def signal(sid=1, hours_ago=5, **kw):
    created = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    return {"id": sid, "symbol": "EURUSD", "direction": "buy", "state": "open",
            "entry": 1.1000, "stop_loss": 1.0950, "take_profit_1": 1.1050,
            "take_profit_2": 1.1100, "created_at": created.isoformat(), **kw}

def candles(*ranges, hours_ago=4):
    start = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours_ago)
    return pd.DataFrame([{"Low": lo, "High": hi} for lo, hi in ranges],
                        index=pd.date_range(start, periods=len(ranges), freq="15min"))

def run(env, live=1.1000, c=None):
    tracker.check_signals(live, "EURUSD", c)
    return env["signals"][0]["state"]

@pytest.mark.parametrize("live,state", [(1.0940, "sl_hit"), (1.1060, "tp1_hit"),
                                        (1.1110, "tp2_hit"), (1.1010, "open")])
def test_live_price(env, live, state):
    env["signals"] = [signal()]
    assert run(env, live) == state

def test_sell(env):
    env["signals"] = [signal(direction="sell", stop_loss=1.1050,
                             take_profit_1=1.0950, take_profit_2=1.0900)]
    assert run(env, 1.0890) == "tp2_hit"

def test_recovery_target_before_stop(env):
    env["signals"] = [signal()]
    assert run(env, c=candles((1.1000, 1.1110), (1.0940, 1.1000))) == "tp2_hit"

def test_recovery_tp1_then_stop(env):
    env["signals"] = [signal()]
    assert run(env, c=candles((1.1000, 1.1060), (1.0940, 1.1000))) == "expired"  # خروج عند الدخول
    assert len(env["sent"]) == 2

def test_expired_ignores_late_price(env):
    env["signals"] = [signal(hours_ago=60)]
    assert run(env, 1.1110) == "expired"

def test_no_duplicate_message(env):
    env["signals"] = [signal()]
    run(env, 1.1060)
    run(env, 1.1060)
    assert len(env["sent"]) == 1

def test_telegram_outage(env):
    env["signals"] = [signal()]
    env["online"] = False
    run(env, 1.1110)
    assert env["sent"] == [] and len(env["outbox"]) == 1
    env["online"] = True
    run(env)
    assert len(env["sent"]) == 1 and env["outbox"] == []

def test_bad_signal_is_isolated(env):
    env["signals"] = [signal(1, stop_loss=1.2), signal(2)]
    with pytest.raises(RuntimeError):
        tracker.check_signals(1.1110, "EURUSD")
    assert env["signals"][1]["state"] == "tp2_hit"

def test_database_outage_raises(env, monkeypatch):
    def down():
        raise ConnectionError
    monkeypatch.setattr(tracker.store, "get_open_signals", down)
    with pytest.raises(ConnectionError):
        tracker.check_signals(1.1, "EURUSD")
    assert env["sent"] == []
