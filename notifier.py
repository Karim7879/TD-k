# notifier.py
import json
import os
import requests
from datetime import datetime, timedelta
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, ALERT_COOLDOWN_HOURS, GIST_ID, GITHUB_TOKEN

STATE_FILE = "state.json"

def _gist_url():
    return f"https://api.github.com/gists/{GIST_ID}"

def _load_state():
    if GIST_ID and GITHUB_TOKEN:
        try:
            r = requests.get(_gist_url(), timeout=10)
            if r.status_code == 200:
                return json.loads(r.json()["files"]["tdk_state.json"]["content"])
        except Exception:
            pass
    if os.path.exists(STATE_FILE):
        try:
            return json.load(open(STATE_FILE))
        except Exception:
            return {}
    return {}

def _save_state(state):
    if GIST_ID and GITHUB_TOKEN:
        try:
            requests.patch(
                _gist_url(),
                headers={"Authorization": f"token {GITHUB_TOKEN}"},
                json={"files": {"tdk_state.json": {"content": json.dumps(state)}}},
                timeout=10,
            )
            return
        except Exception:
            pass
    try:
        json.dump(state, open(STATE_FILE, "w"))
    except Exception:
        pass

def can_send_signal(direction):
    state = _load_state()
    last = state.get(f"last_{direction}")
    if not last:
        return True
    try:
        return datetime.now() - datetime.fromisoformat(last) > timedelta(hours=ALERT_COOLDOWN_HOURS)
    except Exception:
        return True

def mark_sent(direction):
    state = _load_state()
    state[f"last_{direction}"] = datetime.now().isoformat()
    _save_state(state)

def send_telegram_message(text, chat_id=None):
    if not TELEGRAM_BOT_TOKEN:
        return False, "لا يوجد توكن"
    target = chat_id or TELEGRAM_CHAT_ID
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": target, "text": text, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=15)
        if r.status_code == 200:
            return True, "تم"
        payload.pop("parse_mode", None)
        r2 = requests.post(url, json=payload, timeout=15)
        if r2.status_code == 200:
            return True, "تم (بدون تنسيق)"
        return False, f"فشل: {r.status_code}"
    except Exception as e:
        return False, f"خطأ: {e}"
