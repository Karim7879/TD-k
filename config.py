# config.py — نسخة آمنة (تقرأ من .env محلياً ومن Secrets على السيرفر)
import os

# دعم ملف .env للتشغيل المحلي
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

def _get(key, default=""):
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            v = str(st.secrets[key]).strip()
            if v:
                return v
    except Exception:
        pass
    v = os.getenv(key, "")
    return v.strip() if v and v.strip() else default

# لا توجد أي مفاتيح مكتوبة هنا — كلها تأتي من .env أو GitHub/Streamlit Secrets
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID", "")
ADMIN_ID = _get("ADMIN_ID", TELEGRAM_CHAT_ID)

AI_PROVIDER = _get("AI_PROVIDER", "openrouter").lower()
OPENROUTER_API_KEY = _get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = _get("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
GROQ_API_KEY = _get("GROQ_API_KEY", "")
GEMINI_API_KEY = _get("GEMINI_API_KEY", "")

DEFAULT_BALANCE = 10000
DEFAULT_RISK_PCT = 1.0
SIGNAL_THRESHOLD = 25
ALERT_COOLDOWN_HOURS = 4

GIST_ID = _get("GIST_ID", "")
GITHUB_TOKEN = _get("GITHUB_TOKEN", "")
