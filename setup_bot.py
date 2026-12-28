# setup_bot.py
import requests
from config import TELEGRAM_BOT_TOKEN

COMMANDS = [
    {"command": "scan",   "description": "🔍 تحليل السوق الكامل"},
    {"command": "news",   "description": "📰 أخبار الفوركس والذهب"},
    {"command": "price",  "description": "💵 سعر الذهب الحالي"},
    {"command": "signal", "description": "🎯 حالة الإشارة"},
    {"command": "status", "description": "⚙️ حالة المنظومة"},
    {"command": "help",   "description": "❓ المساعدة"},
    {"command": "support","description": "📞 اتصل بالدعم"},
]

def main():
    r1 = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setMyCommands",
        json={"commands": COMMANDS}, timeout=10
    )
    print("setMyCommands:", r1.status_code, r1.text)

    # تفعيل زر القائمة
    r2 = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/setChatMenuButton",
        json={"menu_button": {"type": "commands"}}, timeout=10
    )
    print("setChatMenuButton:", r2.status_code, r2.text)

if __name__ == "__main__":
    main()
