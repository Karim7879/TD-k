
# config.py
import os

def _get(key, default=""):
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.getenv(key, default)

TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID", "")   # الأدمن
ADMIN_ID = _get("ADMIN_ID", TELEGRAM_CHAT_ID)     # الأدمن

DEFAULT_BALANCE = 10000
DEFAULT_RISK_PCT = 1.0
SIGNAL_THRESHOLD = 25
ALERT_COOLDOWN_HOURS = 4

GIST_ID = _get("GIST_ID", "")
GITHUB_TOKEN = _get("GITHUB_TOKEN", "")
