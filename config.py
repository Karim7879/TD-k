# config.py
import os

def _get(key, default=""):
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass
    val = os.getenv(key, "")
    if val and val.strip():
        return val.strip()
    return default

_FALLBACK_TOKEN = "7845451891:AAGpP9R5pdrOD4-njfzRNs4wqdCJQeNyhBE"
_FALLBACK_CHAT_ID = "5365890786"

TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN", _FALLBACK_TOKEN)
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID", _FALLBACK_CHAT_ID)
ADMIN_ID = _get("ADMIN_ID", TELEGRAM_CHAT_ID)

DEFAULT_BALANCE = 10000
DEFAULT_RISK_PCT = 1.0
SIGNAL_THRESHOLD = 25
ALERT_COOLDOWN_HOURS = 4

GIST_ID = _get("GIST_ID", "")
GITHUB_TOKEN = _get("GITHUB_TOKEN", "")
