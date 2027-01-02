# TROUBLESHOOTING.md — استكشاف الأعطال

## 1. أولاً: أين تتحقق؟
1. **Streamlit**: افتح expander “صحة النظام”؛ راجع Supabase/Telegram/النبضة/آخر تحديث/المشاكل.
2. **GitHub Actions**: راجع تشغيل `monitor`/`maintenance`/`tests` والسجل.
3. **Supabase**: تحقق من الجداول (`signals`, `signal_events`, `audit_log`, `job_locks`) ومن أن الترحيلات منفّذة.
4. **السجل**: التطبيق يطبع JSON lines؛ ابحث عن `"event":"gate.rejected"` أو `gate.accepted` و`reason_code`.
5. **تيليغرام**: `/status` للحساب، وتحقق من `getMe` عبر الصحة/الصيانة.

## 2. Gate ترفض كل شيء
- **السوق مغلق**: تحقق من التوقيت/عطلة الأسبوع وساعة التسوية 17:00 نيويورك.
- **بيانات قديمة**: `last_candle_1h` قديم > 3 دقائق في `market_is_open`، أو شموع 15m/1h أكبر من الحدود في `data_quality`.
- **نقص شموع**: أقل من 50 شمعة مغلقة لأي إطار؛ تأكد أن المصدر يعيد بيانات كافية وأن الشموع المكوّنة مستبعدة.
- **فجوة سعر حي**: السعر الحي بعيد > 2% (ذهب) أو 1% (فوركس) عن إغلاق 15m؛ قد يكون سعراً قديمًا/مصدراً مختلفاً.
- **خطأ محرك**: `gate.ok=false` و`reason_code=engine_error`؛ راجع `consensus_engine`/المكوّنات والسجل.
- حلّ أول سبب في `gate.reasons` (بالترتيب)؛ لا تحاول تجاوز Gate يدوياً.

## 3. الإشارات لا تُرسل
- تحقق أن `monitor` يعمل وأن `db.create_signal` يُرجع معراً (لا `None`/خطأ Supabase).
- راجع Outbox: `select value from system_meta where key='outbox';` إن كانت رسالة معلّقة، تحقق من تيليغرام/الصلاحيات.
- التكرار/الحد: حتى 5 إشارات مفتوحة، واحدة لكل رمز، وحد 3 خسائر يومياً.
- إن كانت الإشارة مفتوحة لكن لا تحديثات: تحقق من سعر حي/شموم، ومن `tracker` عبر `recover_open_signals`.
- `cancelled` لا ترسل إشارات دخول؛ تحقق من `signal_events`.

## 4. الإشعارات تتوقف بعد التجربة/الاشتراك
- السلوك مقصود: `notifier.send` يبث فقط لـ `paid/trial`، وأوامر التحليل محجوبة عند `expired`.
- `/subscribe` و`/support` و`/start` و`/status` تبقى متاحة.
- إن كان مستخدم منتظماً لا يستقبل إشعاراً رغم نشاطه: راجع `db.subscription_status`/صلاحيته، وتأكد أن `notifier.TELEGRAM_CHAT_ID`/المستخدمين غير فارغين، وأن المفتاح صحيح.
- بعد تجديد يدوي (`/grant` أو اعتماد دفعة) قد تحتاج إعادة تعيين قائمة الأوامر عبر `/start` أو انتظار تحديث القوائم.

## 5. Telegram
- `getMe` fails: token خاطئ/محذوف/مقيد؛ أعد إنشاء البوت أو حدّث السر.
- `HTTP 400 chat not found`: لم يبدأ المستخدم البوت أو `chat_id` خاطئ.
- `HTTP 429`: معدل؛ ترقّح/أجل الرسائل في Outbox.
- Markdown خطأ: `notifier.send` يعيد المحاولة بدون `parse_mode`؛ راجع الرسائل الطويلة/الرموز.

## 6. Supabase / الاشتراكات / المدفوعات
- `Supabase غير متصلة`: تحقق `SUPABASE_URL`/`SUPABASE_SERVICE_KEY`، وشبكة، وخدمة Supabase.
- اشتراك لا يظهر: راجع `subscriptions.status='active'` و`ends_at`، و`users.trial_ends_at`; `approve_payment` ينشئ اشتراكاً فورياً.
- دفعة تُعالج مرتين: `_claim_payment` يغيّر الحالة من pending فقط؛ إن فشل الاشتراك تُعاد إلى pending. راجع السجل.
- `payment_requests.reviewed_by` يخص `users.id` لا رقم تيليغرام.

## 7. قاعدة البيانات والترحيلات
- `uq_signals_open_slot` مرفوض: توجد إشارات مفتوحة مكررة؛ شغّل `migrations/002_signal_integrity.sql` (يُلغي التكرار ويبقى الأقدم).
- `uq_signal_events_state` مرفوض: أحداث مكررة؛ نفس الترحيل يُزيل المكرر.
- `audit_log`/`job_locks` غير موجود: نفّذ `001`/`003`.
- بعد ترحيل تدميري/إلغاء تكرار: خذ نسخة تحتي أول مرة؛ الترحيل idempotent لكنه يغيّر حالات.
- RLS: لا تفعل وصول anon؛ استخدم مفتاح الخدمة من Secrets. إذا فشل قراءة عبر التطبيق، تأكد أن `db.client()` يستخدم `SUPABASE_SERVICE_KEY`.

## 8. الصيانة/التداخل
- “مهمة صيانة أخرى قيد التشغيل”: القفل أو concurrency يمنع التداخل؛ انتظر أو نفّذ يدويًا بعد انتهاء التجربة.
- heartbeat قديم > 20 دقيقة: المراقبة متوقفة/فشلت؛ راجع Actions والمشاكل، وأعد التشغيل.
- `maintenance.py` يفحص الكود/الجداول/النبضة/Telegram/الترحيلات؛ استخدم `--code` لفحص دون Supabase.
- إن كانت الساعات المجانية للمطورين محدودة: قلّل تكرار Cron/مدة الحلقة، ودرّب على حاسوب دائم إن لزم؛ GitHub لا يضيف وقتاً ثابتاً.

## 9. Streamlit
- الصفحة لا تُظهر بيانات: تحقق من Secrets و`client()`، و`data_engine`/المصادر.
- التحديث التلقائي ثقيل: قلّل interval أو استخدم Cache TTL.
- `app.py` يحتاج `streamlit-autorefresh` و`plotly` في requirements.
- في Streamlit Community Cloud قد تنام التطبيق بعد خمسة عشر دقيقة نشاط؛ هذا سلوك مجاني متوقع.

## 10. ما لا يجب فعله
- لا تضف سياسة RLS `using (true)` للجداول الحساسة.
- لا تخزن الأسرار في الكود/الاختبارات/الـ README.
- لا تتجاوز Gate أو تستدعى consensus مباشرة في مسار إصدار إشارة.
- لا تعتمد على `cancelled` كإشارة دخول؛ هي إغلاق/إلغاء.