from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "supabase_schema.sql").read_text(encoding="utf-8")
MIGRATIONS = "\n".join(p.read_text(encoding="utf-8")
                      for p in sorted((ROOT / "migrations").glob("*.sql")))


def test_schema_has_audit_log_and_rls():
    assert "create table if not exists audit_log" in SCHEMA
    assert "alter table audit_log         enable row level security" in SCHEMA
    assert "trg_log_signal_changes" in SCHEMA
    # لا توجد سياسات قراءة عامة على الجداول الحساسة
    assert "for select using (true)" not in SCHEMA


def test_schema_has_dedupe_indexes():
    assert "uq_signals_open_slot" in SCHEMA
    assert "uq_signal_events_state" in SCHEMA
    assert "idx_signals_symbol_state" in SCHEMA
    assert "idx_signals_closed_at" in SCHEMA


def test_migrations_add_job_locks_and_integrity():
    assert "try_job_lock" in MIGRATIONS
    assert "pg_try_advisory_lock" in MIGRATIONS
    assert "cancelled" in MIGRATIONS
    assert "uq_signals_open_slot" in MIGRATIONS


def test_secrets_are_not_hardcoded():
    config = (ROOT / "config.py").read_text(encoding="utf-8")
    assert '_get("SUPABASE_SERVICE_KEY"' in config
    assert '_get("TELEGRAM_BOT_TOKEN"' in config
    assert "_get(\"OPENROUTER_API_KEY\"" in config


def test_job_lock_uses_rpc(monkeypatch):
    import db

    class FakeClient:
        def rpc(self, name, params):
            assert name == "try_job_lock"
            assert params["p_key"] == "tdk-test"
            return type("R", (), {"data": True, "execute": lambda self: self})()

    monkeypatch.setattr(db, "client", lambda: FakeClient())
    assert db.try_acquire_job_lock("tdk-test", "runner", 60) is True