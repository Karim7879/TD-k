import pytest

import db
import notifier
import roles


class Response:
    status_code = 200


def test_notifier_excludes_expired_users_from_broadcast(monkeypatch):
    sent_to = []
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", None)
    monkeypatch.setattr(db, "list_users_with_access", lambda limit: [
        {"telegram_id": "100", "access_type": "paid"},
        {"telegram_id": "200", "access_type": "trial"},
        {"telegram_id": "300", "access_type": "expired"},
        {"telegram_id": "400", "access_type": "new"},
    ])
    monkeypatch.setattr(roles, "owner_id", lambda: "100")
    monkeypatch.setattr(roles, "staff", lambda: [])
    monkeypatch.setattr(notifier.requests, "post",
                        lambda _url, json, timeout: sent_to.append(json["chat_id"]) or Response())

    ok, detail = notifier.send("signal")

    assert ok
    assert set(sent_to) == {"100", "200"}
    assert "300" not in sent_to and "400" not in sent_to
    assert detail == "delivered 2/2"


def test_notifier_explicit_target_can_reach_admin_only(monkeypatch):
    sent_to = []
    monkeypatch.setattr(notifier, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(notifier, "TELEGRAM_CHAT_ID", None)
    monkeypatch.setattr(notifier.requests, "post",
                        lambda _url, json, timeout: sent_to.append(json["chat_id"]) or Response())

    assert notifier.send("private", chat_id="555")[0]
    assert sent_to == ["555"]