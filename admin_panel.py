# admin_panel.py — لوحة المالك: المشتركون، المنح، السحب، المشرفون، نقل الملكية
from datetime import timedelta, timezone

import db
import roles

TZ_ALG = timezone(timedelta(hours=1))
CHUNK = 3500
MAX_GRANT_DAYS = 3650


def _date(d):
    return d.astimezone(TZ_ALG).strftime("%Y-%m-%d") if d else "-"


def _name(row):
    return f"@{row['username']}" if row.get("username") else "بدون اسم"


def _send_long(send, chat_id, blocks):
    """تقسيم القوائم الطويلة لأن تيليغرام يحد طول الرسالة."""
    text = ""
    for block in blocks:
        if text and len(text) + len(block) > CHUNK:
            send(chat_id, text, md=False)
            text = ""
        text += block + "\n\n"
    send(chat_id, text.strip(), md=False)


def subscribers(chat_id, send):
    rows = db.list_subscribers()
    active = [r for r in rows if db.days_left(r["ends_at"]) > 0]
    ended = [r for r in rows if db.days_left(r["ends_at"]) == 0]
    blocks = [f"👥 المشتركون النشطون: {len(active)} | المنتهية: {len(ended)}"]
    for r in active:
        blocks.append(
            f"👤 {_name(r)} | {r['telegram_id']}\n"
            f"💎 الباقة: {r['plan']}\n"
            f"📅 تاريخ الاشتراك: {_date(r['started'])}\n"
            f"🏁 ينتهي: {_date(r['ends_at'])}\n"
            f"⏳ المتبقي: {db.days_left(r['ends_at'])} يوم")
    if ended:
        blocks.append("⌛ آخر الاشتراكات المنتهية:\n" + "\n".join(
            f"• {_name(r)} | {r['telegram_id']} | {_date(r['ends_at'])}" for r in ended[-10:]))
    _send_long(send, chat_id, blocks)


def grant(words, chat_id, send):
    if len(words) != 3 or not words[2].isdecimal() or not 0 < int(words[2]) <= MAX_GRANT_DAYS:
        send(chat_id, f"📝 الصيغة: /grant الرقم_أو_@الاسم عدد_الأيام (1-{MAX_GRANT_DAYS})", md=False)
        return
    user = _find(words[1], chat_id, send)
    if user:
        ends = db.add_subscription(user["id"], int(words[2]))
        send(chat_id, f"✅ تم منح {words[2]} يوم إلى {user['telegram_id']} حتى {_date(ends)}", md=False)
        send(user["telegram_id"], f"🎁 منحتك الإدارة {words[2]} يوم. ينتهي اشتراكك في {_date(ends)}", md=False)


def _find(ref, chat_id, send):
    user = db.find_user(ref)
    if not user:
        send(chat_id, "⚠️ المستخدم غير موجود. يجب أن يضغط /start أولاً", md=False)
    return user


def handle(cmd, words, chat_id, send):
    """تعيد True إذا كان الأمر من أوامر هذه اللوحة."""
    if cmd == "subscribers":
        subscribers(chat_id, send)
    elif cmd == "grant":
        grant(words, chat_id, send)
    elif cmd == "admins":
        members = roles.staff()
        backup = roles.backup_owner_id()
        send(chat_id, "🛡 المشرفون:\n" + ("\n".join(members) or "لا يوجد")
             + f"\n\n👑 المالك الاحتياطي: {backup or 'غير معيّن'}"
             + "\n\n/addadmin رقم\n/removeadmin رقم\n/setbackup رقم\n/setowner رقم", md=False)
    elif cmd in ("revoke", "addadmin", "removeadmin", "setowner", "setbackup"):
        if len(words) < 2:
            send(chat_id, f"📝 الصيغة: /{cmd} الرقم_أو_@الاسم", md=False)
            return True
        user = _find(words[1], chat_id, send)
        if not user:
            return True
        target = user["telegram_id"]
        words[1] = target
        if roles.is_owner(target):
            send(chat_id, "⚠️ لا يمكن تنفيذ هذا على حساب المالك.")
        elif cmd == "revoke":
            db.revoke_access(user["id"])
            send(chat_id, f"⛔ تم سحب اشتراك {target}", md=False)
        elif cmd == "addadmin":
            roles.set_staff(target, True)
            send(chat_id, f"✅ أصبح {target} مشرفاً: يرى المشتركين ويعتمد الدفعات.", md=False)
            send(target, "🛡 تم تعيينك مشرفاً. أرسل /help", md=False)
        elif cmd == "removeadmin":
            roles.set_staff(target, False)
            send(chat_id, f"✅ أزيل الإشراف عن {target}", md=False)
        elif cmd == "setbackup":
            roles.set_backup_owner(target)
            send(chat_id, f"✅ تم تعيين {target} مالكاً احتياطياً. لا يمكنه استعادة الملكية إلا برمز الاسترداد.", md=False)
            send(target, "🛡 تم تعيينك مالكاً احتياطياً. استخدم /recover مع رمز الاسترداد فقط عند تعذر وصول المالك.", md=False)
        elif [w.lower() for w in words[2:]] != ["confirm"]:
            send(chat_id, f"⚠️ ستفقد ملكية البوت. للتأكيد أرسل:\n/setowner {target} confirm", md=False)
        else:
            roles.transfer(target)
            send(chat_id, f"✅ نُقلت الملكية إلى {target}", md=False)
            send(target, "👑 أصبحت مالك البوت.", md=False)
    else:
        return False
    return True
