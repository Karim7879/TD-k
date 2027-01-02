# admin_panel.py — لوحة المالك: المشتركون، المنح، السحب، المشرفون، نقل الملكية
from collections import Counter
from datetime import datetime, timedelta, timezone

import db
import roles

TZ_ALG = timezone(timedelta(hours=1))
CHUNK = 3500
MAX_GRANT_DAYS = 3650


def _date(d):
    if isinstance(d, str):  # تاريخ التجربة يأتي من القاعدة كنص
        d = datetime.fromisoformat(d.replace("Z", "+00:00"))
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
        db.audit_action(chat_id, "grant", "users", str(user["id"]), {"days": int(words[2])})
        send(chat_id, f"✅ تم منح {words[2]} يوم إلى {user['telegram_id']} حتى {_date(ends)}", md=False)
        send(user["telegram_id"], f"🎁 منحتك الإدارة {words[2]} يوم. ينتهي اشتراكك في {_date(ends)}", md=False)


def _find(ref, chat_id, send):
    user = db.find_user(ref)
    if not user:
        send(chat_id, "⚠️ المستخدم غير موجود. يجب أن يضغط /start أولاً", md=False)
    return user


def user_list(chat_id, send, page=0):
    rows = db.list_users_with_access(limit=500)
    if not rows:
        send(chat_id, "👥 لا يوجد مستخدمون مسجلون.", md=False)
        return
    page_size = 10
    page_count = (len(rows) + page_size - 1) // page_size
    page = min(max(0, page), page_count - 1)
    start = page * page_size
    page_rows = rows[start:start + page_size]
    buttons = []
    owner_id = roles.owner_id()
    staff_ids = set(roles.staff())
    backup_id = roles.backup_owner_id()
    names = Counter(u.get("username") for u in rows)
    for user in page_rows:
        uid = str(user["telegram_id"])
        role = ("👑 " if uid == owner_id else
                "🛟 " if uid == backup_id else
                "🛡 " if uid in staff_ids else "")
        name = user.get("username") or uid
        if user.get("username") and names[name] > 1:  # حسابان بنفس الاسم المخزن
            name = f"{name} (…{uid[-4:]})"
        buttons.append([{"text": f"{role}{name}"[:60], "callback_data": f"u_{uid}"}])
    nav = []
    if start:
        nav.append({"text": "⬅️ السابق", "callback_data": f"up_{page - 1}"})
    if start + page_size < len(rows):
        nav.append({"text": "التالي ➡️", "callback_data": f"up_{page + 1}"})
    if nav:
        buttons.append(nav)
    counts = {state: sum(user["access_type"] == state for user in rows)
              for state in ("paid", "trial", "expired")}
    summary = (f"💎 نشط: {counts['paid']} | 🎁 تجربة: {counts['trial']} | "
               f"⏳ منتهٍ: {counts['expired']}")
    send(chat_id, f"👥 المستخدمون ({start + 1}-{min(start + page_size, len(rows))} من {len(rows)})\n"
         f"{summary}\nاختر مستخدمًا لعرض تفاصيله وإجراءاته:",
         inline=buttons, md=False)


def user_details(chat_id, telegram_id, send):
    # telegram_id قد يكون "123" أو "123_grant" (قائمة مدة المنح)
    telegram_id, _, view = str(telegram_id).partition("_")
    user = db.get_user_with_access(telegram_id)
    if not user:
        send(chat_id, "⚠️ المستخدم غير موجود.", md=False)
        return
    owner_id = roles.owner_id()
    is_owner_viewer = str(chat_id) == owner_id

    if view == "grant" and is_owner_viewer:
        send(chat_id, f"🎁 اختر مدة الاشتراك للمستخدم {telegram_id}:", inline=[
            [{"text": "30 يوم", "callback_data": f"ua_g30_{telegram_id}"},
             {"text": "90 يوم", "callback_data": f"ua_g90_{telegram_id}"}],
            [{"text": "⬅️ رجوع", "callback_data": f"u_{telegram_id}"}],
        ], md=False)
        return

    is_staff = telegram_id in set(roles.staff())
    role = ("المالك" if telegram_id == owner_id else
            "مالك احتياطي (استرداد فقط)" if telegram_id == roles.backup_owner_id() else
            "مشرف" if is_staff else "مستخدم")
    state_text = {"paid": "💎 مشترك", "trial": "🎁 فترة تجريبية",
                  "expired": "⏳ منتهٍ"}[user["access_type"]]
    remaining = db.days_left(user["ends_at"]) if user.get("ends_at") else 0
    username = (user.get("username") or "").replace("`", "")
    lines = [
        f"👤 اسم المستخدم: `@{username}`" if username else "👤 اسم المستخدم: لا يوجد",
        f"🆔 الرقم: `{telegram_id}`",
        f"🛡 الصلاحية: {role}",
    ]
    if telegram_id == owner_id:
        lines.append("💳 الحالة: وصول دائم")
    else:
        lines += [
            f"💳 الحالة: {state_text}",
            f"📦 الباقة: {user.get('plan') or '-'}",
            f"📅 تاريخ الاشتراك: {_date(user.get('started'))}",
            f"🏁 ينتهي: {_date(user.get('ends_at'))}",
            f"⏳ المتبقي: {remaining} يوم",
        ]

    buttons = []
    if is_owner_viewer and telegram_id != owner_id:
        buttons = [
            [{"text": "🎁 منح اشتراك", "callback_data": f"u_{telegram_id}_grant"}],
            [{"text": "⛔ سحب الاشتراك", "callback_data": f"ua_revoke_{telegram_id}"}],
            [{"text": "➖ إزالة المشرف", "callback_data": f"ua_staffoff_{telegram_id}"} if is_staff else
             {"text": "🛡 تعيين مشرف", "callback_data": f"ua_staffon_{telegram_id}"}],
            [{"text": "🛟 تعيين مالك احتياطي", "callback_data": f"ua_backup_{telegram_id}"}],
        ]
    buttons.append([{"text": "⬅️ رجوع إلى قائمة المستخدمين", "callback_data": "up_0"}])
    send(chat_id, "\n".join(lines), inline=buttons, md=True)


def handle(cmd, words, chat_id, send):
    """تعيد True إذا كان الأمر من أوامر هذه اللوحة."""
    if cmd == "subscribers":
        subscribers(chat_id, send)
    elif cmd == "users":
        user_list(chat_id, send)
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
            db.audit_action(chat_id, "revoke", "users", str(user["id"]))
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
