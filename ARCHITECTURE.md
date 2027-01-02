# ARCHITECTURE.md — معمارية TD-k (S-Class)

## 1. هدف التصميم
نظام تحليل ذهبي/فوركس يرسل إشارات تيليغرام ويتتبعها، مع بوابة قرار واحدة، وسجل أحداث موحّد، وقاعدة بيانات آمنة على خطة Supabase المجانية، وتشغيل عبر GitHub Actions مجاني.

## 2. المكوّنات
- **monitor.py**: حلقة 24/7. تحصل على البيانات عبر `data_engine`، تتتبع الإشارات المفتوحة، وتقيّم كل رمز عبر `gate.evaluate`، وتسقط لقطة/قرار في Supabase.
- **gate.py**: البوابة الوحيدة. تتحقق من ساعات السوق (`market_hours`) وجودة البيانات (`data_quality.audit`) قبل `consensus_engine`. عند الرفض تُرجع `wait` بلا `plan` مع `gate.reasons`؛ عند خطأ المحرك `ok=False`.
- **consensus_engine.py + engines**: الترتيب متعدد الأطر، الزخم، SMC، الأخبار، الماكرو. لا يُنفّذ إلا بعد اجتياز Gate.
- **tracker.py**: تتبع الأسعار/الشموع لكل إشارة مفتوحة، انتقالات الحالة، Outbox، إلغاء، واستعادة بعد إعادة التشغيل.
- **store.py / db.py**: طبقة Supabase الحساسة. `store` يرفع عند التعطل حتى لا تُفتح صفقات مكررة؛ `db` يدير المستخدمين/الاشتراكات/الإشارات/المدفوعات.
- **notifier.py**: إرسال تيليغرام إلى المستخدمين نشطين فقط (paid/trial) مع دعم وجهة صريحة، وفحوصات `getMe`، ونصوص المراحل.
- **bot_listener.py**: أوامر تيليغرام، اشتراكات/مدفوعات، إدارة، وتحليل عبر Gate. `/cancel_signal <id>` للمالك/المشرف.
- **app.py + pages/**: لوحة Streamlit، تحليل ذكي، دقة. تعرض صحة النظام وقرار Gate.
- **intelligence.py / news_engine.py / pair_news.py**: أخبار مجانية، ربط بالأصول، فلترة زمنية، تحليل متعدد الأطر، ووضع Fallback بدون AI.
- **maintenance.py / backtest.py**: فحوصات صحة/ترحيلات/تنظيف، واختبار تاريخي.
- **logging_config.py**: تسجيل JSON خطوط على stdout.

## 3. تدفق القرار
1. `data_engine.get_all_timeframes(symbol)` يُرجع شموع 15m/1h/4h/1d وmeta (سعر حي، مصدر، جلسة، آخر شمعة).
2. `gate.evaluate(data, meta)`:
   - السوق مغلق أو `last_candle_1h` قديم/مفقود → رفض `market_closed` (أو بيانات غير صالحة).
   - `data_quality.audit`: كل إطار 50 شمعة مفتوحة/مغلقة، حداثة، فجوة سعر حي؛ أي مشكلة → رفض بالأسباب.
   - بعد ذلك فقط `consensus_engine.evaluate` ثم `evaluate_signal` (حد 70/100).
   - النتيجة تحتوي `gate.accepted/reason_code/reasons/checked_at` و`plan` فقط عند القبول.
3. إن وُجد `plan` وقرار buy/sell، ينشئ `monitor.db.create_signal` وسجل `created`، ثم يُدرج الرسالة في Outbox.
4. `tracker.check_signals` يفتح/يحدّث الحالات حسب السعر أو الشموع، وينتقل TP1 ثم TP2 أو SL أو انتهاء أو إلغاء، مع حدث لكل انتقال ورسالة واحدة.
5. `notifier.send` يوجّه إلى المستخدمين النشطين فقط؛ الحالات المنتهية/الجديدة لا تصلك إشارات تحليل.

## 4. الحالات والاستعادة
الحالات: `open`, `tp1_hit`, `tp2_hit`, `sl_hit`, `expired`, `cancelled`.
- `tp1_hit` يبقى مفتوحاً حتى TP2/SL/انتهاء/إلغاء.
- الانتقال محمي بتحديث `WHERE id=... AND state=<الحالة الحالية>`، لذا تكرار التنفيذ لا يكرّر رسالة.
- بعد إعادة تشغيل، `monitor.run_once` يستدعي `recover_open_signals` فيتتبع كل مفتوح بسعره الحي. إن تعذر السعر يُسجّل تحذير ولا يُفترض سعر.
- Outbox يحتفظ بالرسائل الفاشلة ويحاول إرسالها بالترتيب؛ `_queue` يمنع تكرار نفس النص.

## 5. قاعدة البيانات والأمان
- `supabase_schema.sql` أساس كامل؛ `migrations/001..003` للترحيل الآمن (idempotent).
- `audit_log` + trigger على `signals` يسجّل الإدراج/التغيير مع الحالة القديمة/الجديدة.
- إلغاء التكرار: الإشارات المفتوحة بنفس (symbol, direction, entry) تُوسم كمكررة ويُبقى الأقدم (الزائد يُلغى)، وأحداث مكررة تُحذف، ثم فهارس unique:
  - `uq_signals_open_slot` على (symbol, direction, entry) حيث الحالة مفتوحة/tp1_hit.
  - `uq_signal_events_state` على (signal_id, event_type).
- RLS مفعّل على الجداول، **لا توجد** سياسات `using (true)`؛ التطبيق يستخدم `SUPABASE_SERVICE_KEY` (service_role) من Secrets/ENV فقط. لا تضع مفاتيح anon في الواجهة.
- `job_locks` + `try_job_lock` (advisory lock + lease) لمنع تداخل مهام الصيانة/الاختبار؛ GitHub Actions يضيف concurrency groups و`permissions: contents: read`.
- الأسرار: `TELEGRAM_BOT_TOKEN`, `SUPABASE_SERVICE_KEY`, `OWNER_PIN`, `RECOVERY_CODE`, `OPENROUTER_API_KEY`... تُقرأ من Secrets/ENV عبر `config.py`؛ `.env.example` للعناوين فقط.

## 6. الاشتراك والتجربة والتوجيه
- المستخدم الجديد: `trial_ends_at = now + 7 أيام` (صريح في `db.get_or_create_user`).
- `db.subscription_status` يعطي paid > trial > expired، مع يد المالك/المشرف/الاحتياطي.
- `notifier.send` بلا وجهة يجمع `paid/trial` فقط. `/scan`, `/markets`, `/price`, `/news` محجوبة عند الانتهاء؛ `/start`, `/status`, `/subscribe`, `/support` متاحة.
- عند انتهاء التجربة: تُظهر لوحة الإدارة العدّاد/الحالة، ويوقف البوت الإشعارات التحليلية فوراً بعد قراءة الحالة من Supabase (بدون كاش طويل).

## 7. الصحة والتشغيل
- `health.collect_health` يجمع: Supabase client, Telegram getMe, heartbeat age/errors, آخر Gate، المحركات، آخر تحديث بيانات.
- Streamlit تعرض لوحة صحة قابلة للتوسيع، وتحذيرات Gate، وآخر تحديث حقيقي (لا مجرد وقت محلي).
- `maintenance.py` يتحقق من الكود/الجداول/النبضة/Telegram/الترحيلات/البيانات المؤقتة، ويعزل تشغيله عبر قفل مهمة.
- GitHub Actions: `monitor.yml` (حلقة طويلة + بوت)، `maintenance.yml` (كل 6 ساعات)، `tests.yml` (كل push)، `backtest.yml` (يدوي)، `build-apk.yml` (يدوي). Concurrency لكل مجموعة، و`permissions: contents: read`.

## 8. الاختبارات
- `tests/test_gate.py`: رفض قبل المحرك، احتساب البيانات، قبول النجاح، خطأ المحرك.
- `tests/test_gate_bypass.py`: المراقب لا تنشئ إشارة عند رفض Gate، وتنشئ عند القبول.
- `tests/test_lifecycle.py` / `test_tracker_events.py`: دورة حياة، استعادة، إلغاء، عدم تكرار، Outbox.
- `tests/test_news_pipeline.py`: فلترة زمنية/مستقبلية، ربط الأصول، محاور، Fallback.
- `tests/test_notifier_expiry.py`: عدم إرسال للمنتهي/الجديد.
- `tests/test_health.py`, `tests/test_schema.py`, `tests/test_admin_features.py`: صحة، فهارس/RLS، تجربة 7 أيام، إدارة، صفحات.

## 9. حدود معروفة
- تتبع الذهب يعتمد على السعر الحي؛ لمسات أثناء انقطاع قد تُفقد.
- GitHub Actions لا يضيف زمناً ثابتاً والجدولة قد تتأخر.
- المصادر المجانية قد تتأخر/الفشل؛ Fallback يقلل الدقة لا يمنع التشغيل.
- التأثير الحقيقي للأوزان يحتاج نتائج كافية؛ الـ backtest للذهب فقط ولا يضيف مستقبلاً.