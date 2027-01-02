from datetime import datetime, timedelta, timezone

import db
import roles
import bot_listener
import admin_panel
import notifier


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

    def in_(self, key, values):
        self.filters.append((key, values))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def limit(self, _limit):
        return self

    def execute(self):
        rows = self.store[self.table_name]
        matches = [row for row in rows
                   if all(
                       str(row.get(key)) in {str(v) for v in value}
                       if isinstance(value, (list, tuple, set))
                       else str(row.get(key)) == str(value)
                       for key, value in self.filters
                   )]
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
    monkeypatch.setattr(roles, "is_backup_owner", lambda _: False)

    ends = db.add_subscription(7, 30, plan_id=2)
    status = db.subscription_status(42)

    assert 29 <= (ends - datetime.now(timezone.utc)).total_seconds() / 86400 <= 30
    assert store["users"][0]["trial_ends_at"] <= datetime.now(timezone.utc).isoformat()
    assert status["type"] == "paid"
    assert 29 <= status["days_left"] <= 30


def test_new_user_receives_a_seven_day_trial(monkeypatch):
    store = {"users": []}
    monkeypatch.setattr(db, "client", lambda: FakeClient(store))

    user = db.get_or_create_user(123, "trial_user")
    remaining = datetime.fromisoformat(user["trial_ends_at"]) - datetime.now(timezone.utc)

    assert user["telegram_id"] == "123"
    assert timedelta(days=6, hours=23) < remaining <= timedelta(days=7)


def test_expired_trial_does_not_grant_access(monkeypatch):
    store = {
        "users": [{"id": 7, "telegram_id": "42",
                   "trial_ends_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()}],
        "subscriptions": [],
    }
    monkeypatch.setattr(db, "client", lambda: FakeClient(store))
    monkeypatch.setattr(db, "is_owner", lambda _: False)
    monkeypatch.setattr(roles, "is_staff", lambda _: False)
    monkeypatch.setattr(roles, "is_backup_owner", lambda _: False)

    assert db.subscription_status(42)["type"] == "expired"
    assert not db.has_active_access(42)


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
    monkeypatch.setattr(roles, "is_backup_owner", lambda _: False)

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

def test_users_panel_includes_subscription_state_and_clickable_user(monkeypatch):
    now = datetime.now(timezone.utc)
    store = {
        "users": [{"id": 7, "telegram_id": "42", "username": "alice",
                   "created_at": now.isoformat(), "trial_ends_at": None}],
        "subscriptions": [{"id": 1, "user_id": 7, "plan_id": 2, "status": "active",
                           "created_at": now.isoformat(),
                           "ends_at": (now + timedelta(days=30)).isoformat()}],
        "plans": [{"id": 2, "name": "شهري"}],
    }
    monkeypatch.setattr(db, "client", lambda: FakeClient(store))
    monkeypatch.setattr(admin_panel.roles, "owner_id", lambda: "")
    monkeypatch.setattr(admin_panel.roles, "backup_owner_id", lambda: "")
    monkeypatch.setattr(admin_panel.roles, "staff", lambda: [])
    sent = []

    admin_panel.user_list(10, lambda *args, **kwargs: sent.append((args, kwargs)))

    assert sent[0][1]["inline"][0][0]["callback_data"] == "u_42"
    assert db.list_users_with_access()[0]["access_type"] == "paid"


def test_users_panel_clamps_invalid_page_and_summarizes_access(monkeypatch):
    monkeypatch.setattr(admin_panel.db, "list_users_with_access", lambda limit: [
        {"telegram_id": "42", "username": "alice", "access_type": "trial"},
        {"telegram_id": "43", "username": "bob", "access_type": "expired"},
    ])
    monkeypatch.setattr(admin_panel.roles, "owner_id", lambda: "")
    monkeypatch.setattr(admin_panel.roles, "backup_owner_id", lambda: "")
    monkeypatch.setattr(admin_panel.roles, "staff", lambda: [])
    sent = []

    admin_panel.user_list(10, lambda *args, **kwargs: sent.append((args, kwargs)), page=999)

    text = sent[0][0][1]
    assert "1-2 من 2" in text
    assert "نشط: 0" in text and "تجربة: 1" in text and "منتهٍ: 1" in text
    assert "up_" not in str(sent[0][1].get("inline", []))


def test_staff_assignment_callback_refreshes_commands(monkeypatch):
    sent = []
    refresh = []
    monkeypatch.setattr(bot_listener, "answer_callback", lambda *_: None)
    monkeypatch.setattr(bot_listener, "staff_gate", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(admin_panel.db, "find_user",
                        lambda target: {"id": 7, "telegram_id": str(target)})
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "set_staff",
                        lambda target, enabled: refresh.append((target, enabled)))
    monkeypatch.setattr(bot_listener, "setup_staff_menus", lambda: refresh.append("menus"))
    monkeypatch.setattr(bot_listener, "send",
                        lambda *args, **kwargs: sent.append(args))

    bot_listener.handle_callback({
        "id": "callback", "data": "ua_staffon_42",
        "from": {"id": 10}, "message": {"chat": {"id": 10}},
    })

    assert refresh == [("42", True), "menus"]
    assert any("مشرف" in message for _, message in sent)


def test_backup_owner_status_is_distinct_from_staff(monkeypatch):
    monkeypatch.setattr(db, "client", lambda: FakeClient({"users": [
        {"id": 7, "telegram_id": "42", "trial_ends_at": None}
    ]}))
    monkeypatch.setattr(db, "is_owner", lambda _: False)
    monkeypatch.setattr(roles, "is_backup_owner", lambda _: True)
    monkeypatch.setattr(roles, "is_staff", lambda _: True)

    assert db.subscription_status(42)["type"] == "backup"


def test_user_details_labels_backup_owner_before_staff(monkeypatch):
    monkeypatch.setattr(db, "get_user_with_access", lambda _: {
        "telegram_id": "42", "username": "backup", "access_type": "paid",
        "started": datetime.now(timezone.utc), "ends_at": datetime.now(timezone.utc) + timedelta(days=5),
        "plan": "شهري",
    })
    monkeypatch.setattr(roles, "owner_id", lambda: "10")
    monkeypatch.setattr(roles, "staff", lambda: ["42"])
    monkeypatch.setattr(roles, "backup_owner_id", lambda: "42")
    sent = []

    admin_panel.user_details(10, "42", lambda *args, **kwargs: sent.append((args, kwargs)))

    assert "مالك احتياطي (استرداد فقط)" in sent[0][0][1]


def test_monitor_notifications_fan_out_to_active_users(monkeypatch):
    class Response:
        status_code = 200

    sent_to = []
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", "100")
    monkeypatch.setattr(db, "list_users_with_access", lambda limit: [
        {"telegram_id": "100", "access_type": "paid"},
        {"telegram_id": "200", "access_type": "trial"},
        {"telegram_id": "300", "access_type": "expired"},
    ])
    monkeypatch.setattr(roles, "owner_id", lambda: "100")
    monkeypatch.setattr(roles, "staff", lambda: ["400"])
    monkeypatch.setattr(notifier.requests, "post",
                        lambda _url, json, timeout: sent_to.append(json["chat_id"]) or Response())

    ok, detail = notifier.send("signal")

    assert ok
    assert set(sent_to) == {"100", "200", "400"}
    assert detail == "delivered 3/3"


def test_explicit_notification_target_does_not_broadcast(monkeypatch):
    class Response:
        status_code = 200

    sent_to = []
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(notifier.requests, "post",
                        lambda _url, json, timeout: sent_to.append(json["chat_id"]) or Response())

    assert notifier.send("private", chat_id="555")[0]
    assert sent_to == ["555"]


def test_expired_user_command_menu_contains_payment_only(monkeypatch):
    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"ok": True}

    requests = []
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(notifier.requests, "post",
                        lambda url, json, timeout: requests.append(json) or Response())

    assert notifier.sync_chat_commands("42", "expired")
    assert requests[0]["commands"] == notifier.EXPIRED_COMMANDS
    assert requests[0]["scope"] == {"type": "chat", "chat_id": 42}


def test_start_for_expired_user_only_advertises_payment(monkeypatch):
    sent = []
    menu_updates = []
    monkeypatch.setattr(db, "get_or_create_user", lambda *args: {})
    monkeypatch.setattr(db, "subscription_status", lambda _: {"type": "expired"})
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "is_staff", lambda _: False)
    monkeypatch.setattr(notifier, "sync_chat_commands",
                        lambda uid, state: menu_updates.append((uid, state)))
    monkeypatch.setattr(bot_listener, "send",
                        lambda chat_id, text, **kwargs: sent.append(text))

    bot_listener.handle_command("/start", 42, chat_type="private")

    assert menu_updates == [(42, "expired")]
    assert "/subscribe" in sent[0]
    assert "/scan" not in sent[0]
    assert "/markets" not in sent[0]


def test_expired_user_cannot_run_market_commands(monkeypatch):
    sent = []
    monkeypatch.setattr(db, "get_or_create_user", lambda *args: {})
    monkeypatch.setattr(db, "has_active_access", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "is_owner", lambda _: False)
    monkeypatch.setattr(bot_listener.roles, "is_staff", lambda _: False)
    monkeypatch.setattr(bot_listener, "send", lambda _chat_id, text, **kwargs: sent.append(text))

    bot_listener.handle_command("/scan", 42, chat_type="private")

    assert len(sent) == 1
    assert "انتهت صلاحية حسابك" in sent[0]
    assert not any("تحليل حي" in message for message in sent)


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
