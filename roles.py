# roles.py — المالك والمشرفون وقفل الإدارة واسترجاع الملكية
import hashlib
import hmac
import json
import time

from config import ADMIN_ID, OWNER_PIN, RECOVERY_CODE
from db import client, save_json

SESSION_HOURS = 12
MAX_TRIES = 5
BLOCK_SECONDS = 3600
MIN_RECOVERY_LEN = 16


def _read(key):
    """يرفع الخطأ عند تعطل القاعدة حتى لا تعود الملكية لحساب قديم بالخطأ."""
    c = client()
    if not c:
        raise RuntimeError("Supabase غير متصلة")
    res = c.table("system_meta").select("value").eq("key", key).execute()
    value = res.data[0]["value"] if res.data else None
    return json.loads(value) if value else None


def owner_id():
    # الملكية المنقولة من البوت تبقى سارية ما دام ADMIN_ID في GitHub لم يتغير
    moved = _read("owner_override")
    if moved and moved.get("env") == str(ADMIN_ID):
        return moved["id"]
    if str(ADMIN_ID).isdigit():
        return str(ADMIN_ID)
    rows = client().table("users").select("telegram_id").eq("is_owner", True).limit(1).execute().data
    return rows[0]["telegram_id"] if rows else ""

def backup_owner_id():
    backup = _read("backup_owner") or {}
    if backup.get("env") == str(ADMIN_ID):
        return str(backup.get("id") or "")
    return ""

def is_backup_owner(uid):
    try:
        return str(uid) == backup_owner_id()
    except Exception as e:
        print("is_backup_owner:", e)
        return False

def is_owner(uid):
    try:
        return str(uid) == owner_id()
    except Exception as e:
        print("is_owner:", e)
        return False


def staff():
    try:
        return _read("staff_list") or []
    except Exception as e:
        print("staff:", e)
        return []


def is_staff(uid):
    return str(uid) in staff()


def set_staff(uid, enabled):
    members = [m for m in staff() if m != str(uid)]
    if enabled:
        members.append(str(uid))
    save_json("staff_list", members)
    try:
        from db import audit_action
        audit_action(ADMIN_ID or "system", "staff_set", "roles", str(uid),
                     {"enabled": bool(enabled)})
    except Exception:
        pass


# ---------- قفل لوحة المالك ----------
def _same(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


def _blocked(uid):
    tries = _read(f"tries_{uid}") or {}
    return tries.get("until", 0) > time.time()


def _fail(uid):
    count = (_read(f"tries_{uid}") or {}).get("count", 0) + 1
    if count >= MAX_TRIES:
        save_json(f"tries_{uid}", {"count": 0, "until": time.time() + BLOCK_SECONDS})
    else:
        save_json(f"tries_{uid}", {"count": count})


def is_unlocked(uid):
    if not OWNER_PIN:
        return False
    try:
        session = _read(f"session_{uid}") or {}
        # تغيير OWNER_PIN يلغي كل الجلسات القديمة
        return (session.get("until", 0) > time.time()
                and session.get("pin") == hashlib.sha256(OWNER_PIN.encode()).hexdigest())
    except Exception as e:
        print("is_unlocked:", e)
        return False


def login(uid, pin):
    """يعيد: ok | wrong | blocked"""
    if _blocked(uid):
        return "blocked"
    if not OWNER_PIN or not _same(pin, OWNER_PIN):
        _fail(uid)
        return "wrong"
    save_json(f"session_{uid}", {"until": time.time() + SESSION_HOURS * 3600,
                                 "pin": hashlib.sha256(OWNER_PIN.encode()).hexdigest()})
    save_json(f"tries_{uid}", {})
    return "ok"


def logout(uid):
    save_json(f"session_{uid}", {})


# ---------- نقل الملكية ----------
def transfer(new_id):
    new_id = str(new_id)
    old_id = owner_id()
    save_json("owner_override", {"id": new_id, "env": str(ADMIN_ID)})
    save_json("backup_owner", {})
    save_json("staff_list", [])
    logout(old_id)
    logout(new_id)
    try:
        from db import audit_action
        audit_action(ADMIN_ID or "system", "ownership_transfer", "users", new_id,
                     {"old_owner": old_id})
    except Exception:
        pass
    c = client()
    c.table("users").update({"is_owner": False}).eq("is_owner", True).execute()
    c.table("users").update({"is_owner": True}).eq("telegram_id", new_id).execute()
    return old_id

def set_backup_owner(new_id):
    new_id = str(new_id)
    if not new_id.isdigit() or new_id == owner_id():
        raise ValueError("المالك الاحتياطي يجب أن يكون مستخدماً آخر برقم تيليغرام صالح")
    save_json("backup_owner", {"id": new_id, "env": str(ADMIN_ID)})
    try:
        from db import audit_action
        audit_action(ADMIN_ID or "system", "backup_owner_set", "roles", new_id)
    except Exception:
        pass

def recover(uid, code):
    """يعيد: (الحالة، المالك السابق) والحالة: ok | wrong | blocked. كل رمز يُستعمل مرة واحدة."""
    if _blocked(uid):
        return "blocked", None
    digest = hashlib.sha256(RECOVERY_CODE.encode()).hexdigest()
    used = _read("recovery_used") or []
    backup = backup_owner_id()
    if ((backup and str(uid) != backup)
            or len(RECOVERY_CODE) < MIN_RECOVERY_LEN
            or digest in used or not _same(code, RECOVERY_CODE)):
        _fail(uid)
        return "wrong", None
    old_id = transfer(uid)
    save_json("recovery_used", used + [digest])
    return "ok", old_id
