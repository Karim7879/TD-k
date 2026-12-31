# weekly_report.py — تلخيص أسبوعي لإشارات البوت ونتائجها (الخميس 22:00 بتوقيت الجزائر)
import sys
from datetime import datetime, timedelta, timezone
from db import client
from store import get_open_signals
from notifier import send

TZ = timezone(timedelta(hours=1))
RESULTS = {"tp2_hit": "🏆 الهدف الثاني", "sl_hit": "🛑 وقف", "expired": "⏳ انتهت"}

def fetch(since):
    c = client()
    if not c:
        raise RuntimeError("Supabase غير متصلة")
    closed = (c.table("signals").select("*").in_("state", list(RESULTS))
              .gte("closed_at", since.isoformat()).order("closed_at").execute().data or [])
    new = c.table("signals").select("id").gte("created_at", since.isoformat()).execute().data or []
    return len(new), closed, get_open_signals()

def build(now, new_count, closed, open_signals):
    count = lambda state: sum(1 for s in closed if s["state"] == state)
    wins, losses = count("tp2_hit"), count("sl_hit")
    pnls = [float(s.get("final_pnl_pct") or 0) for s in closed]
    lines = [
        "🗓 *TD-K — التلخيص الأسبوعي*",
        f"من {(now - timedelta(days=7)):%m-%d} إلى {now:%m-%d}",
        "━━━━━━━━━━━━━━━━",
        f"📨 إشارات جديدة: {new_count}",
        f"📁 أُغلقت: {len(closed)} (🏆 {wins} | 🛑 {losses} | ⏳ {count('expired')})",
    ]
    if wins + losses:
        lines.append(f"📈 نسبة النجاح: {wins / (wins + losses) * 100:.0f}% من {wins + losses} صفقة محسومة")
    if closed:
        lines.append(f"💰 مجموع حركة السعر: {sum(pnls):+.2f}% (قبل السبريد)")
        lines += ["", "*الصفقات المغلقة:*"]
        for s, pnl in list(zip(closed, pnls))[-30:]:
            lines.append(f"#{s['id']} {s.get('symbol', 'XAUUSD')} {s['direction'].upper()} — "
                         f"{RESULTS[s['state']]} {pnl:+.2f}%")
    if open_signals:
        lines += ["", f"*ما زالت مفتوحة: {len(open_signals)}*"]
        for s in open_signals:
            tp1 = " (حققت الهدف الأول)" if s["state"] == "tp1_hit" else ""
            lines.append(f"#{s['id']} {s.get('symbol', 'XAUUSD')} {s['direction'].upper()}{tp1}")
    if 0 < wins + losses < 30:
        lines += ["", "ℹ️ العدد قليل ولا يكفي للحكم على أداء البوت."]
    return "\n".join(lines)

def main():
    now = datetime.now(TZ)
    message = build(now, *fetch(now - timedelta(days=7)))
    print(message)
    ok, info = send(message)
    if not ok:
        print("تعذر الإرسال:", info)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
