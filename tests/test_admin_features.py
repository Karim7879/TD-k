from datetime import datetime, timedelta, timezone

import db
import roles
import bot_listener


class Result:
    def __init__(self, data=None):
        self.data = data or []


class Query:
    def __init__(self, store, table):
        self.store = store
        self.table_name = table
        self.action = "select"
        self.values = None
        self.filters = []

    def select(self, *_):
        self.action = "select"
        return self

    def insert(self, values):
        self.action = "insert"
        self.values = values
        return self

    def update(self, values):
        self.action = "update"
        self.values = values
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def execute(self):
        rows = self.store[self.table_name]
        matches = [row for row in rows
                   if all(str(row.get(key)) == str(value) for key, value in self.filters)]
        if self.action == "insert":
            row = dict(self.values, id=len(rows) + 1)
            rows.append(row)
            return Result([row])
        if self.action == "update":
            for row in matches:
                row.update(self.values)
            return Result(matches)
        return Result(matches)


class FakeClient:
    def __init__(self, store):
        self.store = store

    def table(self, name):
        return Query(self.store, name)


def test_approved_subscription_replaces_trial_and_status_reports_paid(monkeypatch):
    now = datetime.now(timezone.utc)
    store = {
        "users": [{"id": 7, "telegram_id": "42",
                   "trial_ends_at": (now + timedelta(days=5)).isoformat()}],
        "subscriptions": [],
    }
    monkeypatch.setattr(db, "client", lambda: FakeClient(store))
    monkeypatch.setattr(db, "is_owner", lambda _: False)
    monkeypatch.setattr(roles, "is_staff", lambda _: False)

    ends = db.add_subscription(7, 30, plan_id=2)
    status = db.subscription_status(42)

    assert 29 <= (ends - datetime.now(timezone.utc)).total_seconds() / 86400 <= 30
    assert store["users"][0]["trial_ends_at"] <= datetime.now(timezone.utc).isoformat()
    assert status["type"] == "paid"
    assert 29 <= status["days_left"] <= 30


def test_payment_approval_creates_paid_access_immediately(monkeypatch):
    now = datetime.now(timezone.utc)
    store = {
        "users": [
            {"id": 7, "telegram_id": "42",
             "trial_ends_at": (now + timedelta(days=5)).isoformat()},
            {"id": 9, "telegram_id": "99"},
        ],
        "subscriptions": [],
        "payment_requests": [{"id": 1, "user_id": 7, "plan_id": 2, "status": "pending"}],
        "plans": [{"id": 2, "duration_days": 30}],
    }
    monkeypatch.setattr(db, "client", lambda: FakeClient(store))
    monkeypatch.setattr(db, "is_owner", lambda _: False)
    monkeypatch.setattr(roles, "is_staff", lambda _: False)

    assert db.approve_payment(1, 99)
    status = db.subscription_status(42)

    assert store["payment_requests"][0]["status"] == "approved"
    assert status["type"] == "paid"
    assert 29 <= status["days_left"] <= 30


def test_recovery_code_is_restricted_to_configured_backup_owner(monkeypatch):
    monkeypatch.setattr(roles, "RECOVERY_CODE", "a-strong-recovery-code-123")
    monkeypatch.setattr(roles, "_blocked", lambda _: False)
    monkeypatch.setattr(roles, "_read", lambda key: [] if key == "recovery_used" else None)
    monkeypatch.setattr(roles, "backup_owner_id", lambda: "456")
    failed = []
    monkeypatch.setattr(roles, "_fail", failed.append)

    state, old_owner = roles.recover("123", "a-strong-recovery-code-123")

    assert (state, old_owner) == ("wrong", None)
    assert failed == ["123"]


def test_missing_owner_pin_fails_closed(monkeypatch):
    monkeypatch.setattr(roles, "OWNER_PIN", "")

    assert not roles.is_unlocked("123")


def test_owner_subscribe_command_opens_subscriber_panel(monkeypatch):
    seen = []
    monkeypatch.setattr(db, "get_or_create_user", lambda *args: {})
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: True)
    monkeypatch.setattr(bot_listener.roles, "is_staff", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "is_unlocked", lambda _: True)
    monkeypatch.setattr(bot_listener, "OWNER_PIN", "configured")
    monkeypatch.setattr(bot_listener.admin_panel, "handle",
                        lambda cmd, words, uid, send: seen.append(cmd) or True)

    bot_listener.handle_command("/subscribe", 42, chat_type="private")

    assert seen == ["subscribers"]


def test_owner_admin_gate_requires_pin_configuration(monkeypatch):
    sent = []
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: True)
    monkeypatch.setattr(bot_listener, "OWNER_PIN", "")
    monkeypatch.setattr(bot_listener, "send", lambda *args, **kwargs: sent.append(args))

    assert not bot_listener.staff_gate(42)
    assert "OWNER_PIN" in sent[0][1]


def test_telegram_admin_command_menu_has_arabic_descriptions(monkeypatch):
    calls = []
    monkeypatch.setattr(bot_listener.roles, "staff", lambda: ["88"])
    monkeypatch.setattr(bot_listener.roles, "owner_id", lambda: "42")
    monkeypatch.setattr(bot_listener, "_api", lambda method, payload: calls.append(payload))

    bot_listener.setup_staff_menus()

    owner_commands = calls[-1]["commands"]
    assert calls[-1]["scope"]["chat_id"] == 42
    assert ("start", "🏠 البداية") in [
        (command["command"], command["description"]) for command in owner_commands
    ]
    assert any(command["command"] == "setowner" for command in owner_commands)
    assert any("نقل الملكية" in command["description"] for command in owner_commands)


def test_start_command_restores_telegram_menu_without_reply_keyboard(monkeypatch):
    sent = []
    monkeypatch.setattr(db, "get_or_create_user", lambda *args: {})
    monkeypatch.setattr(db, "subscription_status", lambda _: {"type": "new"})
    monkeypatch.setattr(bot_listener, "send",
                        lambda chat_id, text, **kwargs: sent.append(kwargs))
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "is_staff", lambda _: False)

    bot_listener.handle_command("/start", 42, chat_type="private")

    assert sent[0]["remove_keyboard"] is True
