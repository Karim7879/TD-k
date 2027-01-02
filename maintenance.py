# maintenance.py — فحص صحة وتنظيف دوري (لا يمس الإشارات ولا المدفوعات)
import pathlib
import socket
import sys
from datetime import datetime, timezone

from logging_config import get_logger, setup_logging

log = get_logger("maintenance")


def check_code(root="."):
    """يكشف الملفات المبتورة أو التي فيها خطأ كتابة (يستثني مجلدات البيئة)."""
    skip_dirs = {".git", "__pycache__", ".venv", "venv", "env", "node_modules", "site-packages"}
    problems = []
    for path in pathlib.Path(root).rglob("*.py"):
        if any(part in skip_dirs for part in path.parts):
            continue
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (SyntaxError, ValueError) as e:
            problems.append(f"{path} سطر {getattr(e, 'lineno', '?')}: خطأ كتابة")
    return problems


def check_system(c):
    problems = []
    for table in ("users", "signals", "payment_requests", "system_meta"):
        try:
            c.table(table).select("*").limit(1).execute()
        except Exception as e:
            problems.append(f"جدول {table}: {type(e).__name__}")
    from db import load_json
    beat = load_json("heartbeat")
    if not beat:
        problems.append("المراقبة لم تسجل أي نبض")
    else:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(beat["time"])).total_seconds() / 60
        if age > 20:
            problems.append(f"المراقبة متوقفة منذ {age:.0f} دقيقة")
        for symbol, error in (beat.get("errors") or {}).items():
            problems.append(f"{symbol}: {error}")
    return problems


def check_schema(c):
    """يتحقق من وجود جداول الترحيلات الحساسة (audit_log/job_locks)."""
    problems = []
    for table in ("audit_log", "job_locks", "signal_events", "signals"):
        try:
            c.table(table).select("*").limit(1).execute()
        except Exception as e:
            problems.append(f"جدول {table} غير موجود/غير متاح: {type(e).__name__}")
    return problems


def check_telegram():
    try:
        from notifier import check_telegram
        return check_telegram()
    except Exception as e:
        return False, type(e).__name__


def clean_meta(c):
    """يحذف المفاتيح المؤقتة: الفارغة، ومتابعة الصفقات المغلقة."""
    open_rows = c.table("signals").select("id").in_("state", ["open", "tp1_hit"]).execute().data or []
    open_ids = {str(r["id"]) for r in open_rows}
    removed = 0
    for row in c.table("system_meta").select("key,value").execute().data or []:
        key, value = row["key"], row["value"]
        prefix, _, suffix = key.partition("_")
        closed = prefix in ("warned", "report") and suffix not in open_ids
        empty = key.startswith(("pending_tx_", "support_pending_")) and not value
        if closed or empty:
            c.table("system_meta").delete().eq("key", key).execute()
            removed += 1
    return removed


def main(code_only=False):
    problems = check_code()
    removed = 0
    if not code_only and not problems:
        from db import client
        c = client()
        if not c:
            problems.append("Supabase غير متصلة")
        else:
            problems += check_system(c)
            problems += check_schema(c)
            ok, detail = check_telegram()
            if not ok:
                problems.append(f"Telegram: {detail}")
            try:
                removed = clean_meta(c)
            except Exception as e:
                problems.append(f"التنظيف: {type(e).__name__}")
    status = "\n".join(f"❌ {p}" for p in problems) or "✅ كل الفحوص سليمة"
    report = f"🧹 TD-K — الفحص الدوري\n{status}\n🗑 مفاتيح مؤقتة حُذفت: {removed}"
    log.info("maintenance.finished", extra={"event": "maintenance.finished",
                                           "problems": len(problems), "cleaned": removed})
    print(report)
    if not code_only:
        try:
            from notifier import send
            from config import ADMIN_ID
            send(report, ADMIN_ID)
        except Exception as e:
            print("تعذر إرسال التقرير:", type(e).__name__)
    return 1 if problems else 0


if __name__ == "__main__":
    setup_logging()
    code_only = "--code" in sys.argv
    if not code_only:
        from db import client, try_acquire_job_lock
        c = client()
        if c and not try_acquire_job_lock("tdk-maintenance", socket.gethostname(), 1800):
            print("⏳ مهمة صيانة أخرى قيد التشغيل — تخطّي هذا التشغيل")
            sys.exit(0)
    sys.exit(main(code_only=code_only))