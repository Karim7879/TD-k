import health


def _ok_health(monkeypatch):
    monkeypatch.setattr(health, "supabase_status", lambda: True)
    monkeypatch.setattr(health, "telegram_status", lambda: (True, "test_bot"))
    monkeypatch.setattr(health, "heartbeat_status", lambda: {
        "ok": True, "age_minutes": 1, "time": "2027-01-01T00:00:00+00:00", "errors": {}})
    monkeypatch.setattr(health, "last_gate_status", lambda: {
        "accepted": True, "reason_code": "accepted"})


def test_collect_health_ok(monkeypatch):
    _ok_health(monkeypatch)
    res = {"ok": True, "engines": [{"name": "trend", "score": 10, "stance": "buy"}]}
    meta = {"live_time": "2027-01-01T00:00:00+00:00"}

    out = health.collect_health(res, meta)

    assert out["ok"] is True
    assert out["problems"] == []
    assert out["supabase"] is True
    assert out["telegram"]["ok"] is True
    assert out["last_update"] == "2027-01-01T00:00:00+00:00"
    assert out["engines"][0]["name"] == "trend"


def test_collect_health_reports_problems(monkeypatch):
    monkeypatch.setattr(health, "supabase_status", lambda: False)
    monkeypatch.setattr(health, "telegram_status", lambda: (False, "HTTP 401"))
    monkeypatch.setattr(health, "heartbeat_status", lambda: {
        "ok": False, "age_minutes": 45, "time": "2027-01-01T00:00:00+00:00",
        "errors": {"XAUUSD": "NoData"}})
    monkeypatch.setattr(health, "last_gate_status", lambda: {
        "accepted": False, "reason_code": "stale_candles"})

    out = health.collect_health({"ok": False}, {})

    assert out["ok"] is False
    assert any("Supabase" in p for p in out["problems"])
    assert any("Telegram" in p for p in out["problems"])
    assert any("المراقبة" in p for p in out["problems"])
    assert any("XAUUSD" in p for p in out["problems"])