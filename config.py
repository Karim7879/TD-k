# config.py — الإعدادات النهائية (لا تحتوي أي أسرار)
import os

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

# ================== Telegram ==================
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID", "")
ADMIN_ID = _get("ADMIN_ID", TELEGRAM_CHAT_ID)

# ================== حماية المالك (من GitHub Secrets فقط) ==================
OWNER_PIN = _get("OWNER_PIN", "")          # كلمة سر لوحة الإدارة
RECOVERY_CODE = _get("RECOVERY_CODE", "")  # رمز استرجاع الملكية (16 حرفاً على الأقل)

# ================== AI ==================
AI_PROVIDER = _get("AI_PROVIDER", "openrouter").lower()
OPENROUTER_API_KEY = _get("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = _get("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
GROQ_API_KEY = _get("GROQ_API_KEY", "")

# ================== Supabase ==================
SUPABASE_URL = _get("SUPABASE_URL", "")
SUPABASE_KEY = _get("SUPABASE_KEY", "")
SUPABASE_SERVICE_KEY = _get("SUPABASE_SERVICE_KEY", "")

# ================== Payment Wallets ==================
USDT_TRC20 = _get("USDT_TRC20", "")
BTC_ADDRESS = _get("BTC_ADDRESS", "")

# ================== Trading ==================
DEFAULT_BALANCE = 10000
DEFAULT_RISK_PCT = 1.0
SIGNAL_THRESHOLD = 25
CONFIDENCE_AGREEMENT_MIN = 0.55
MAX_OPEN_SIGNALS = 5
TRIAL_DAYS = 7
SIGNAL_EXPIRY_HOURS = 48

# ================== Multi-Symbol Configuration ==================
SYMBOLS = {
    "XAUUSD": {"yf": "GC=F",     "kind": "gold",  "decimals": 2},
    "EURUSD": {"yf": "EURUSD=X", "kind": "forex", "decimals": 4},
    "GBPUSD": {"yf": "GBPUSD=X", "kind": "forex", "decimals": 4},
    "USDJPY": {"yf": "USDJPY=X", "kind": "forex", "decimals": 3},
}
