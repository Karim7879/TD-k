# CHANGELOG.md — سجل التغييرات

## [S-Class / v2.0] — 2027-01-01

### Added
- `gate.py` كبوابة قرار واحدة: فحص ساعات السوق + جودة البيانات قبل المحركات، أسباب رفض/قبول مرقمة، و`plan` فقط عند القبول.
- `market_hours.py` منفصل لساعات التداول، وأُغلق الحلقة المزدوجة بين `monitor` و`gate`.
- `data_quality.audit` بأسباب/أكواد (`missing_candles`, `stale_candles`, `missing_live_price`, `live_price_gap`) مع إبقاء `check`.
- `intelligence.py`: فلترة زمنية 48 ساعة، استبعاد المستقبل، ربط بالأصول، تحليل أطر 1h/4h/1d، و`by_asset`.
- `news_engine.py`: فلترة 24 ساعة، `ts`/`assets`، و`mode: ai|fallback` مع `fallback_reason`، و`link_news_to_assets`.
- `pair_news.py`: فلترة محدثة/cache آمنة، وحالة `mode/fallback_reason` للزوج.
- `tracker.py`: إلغاء idempotent، واستعادة `recover_open_signals`، ومنع تكرار Outbox، وتسجيل الأحداث.
- `db.py`: حدث `created` في `signal_events`، ودعم `cancelled`، و`try_acquire_job_lock`.
- `store.py`: `get_signal_events`, `cancel_signal`, وإضافة `cancelled` للحالات المغلقة.
- `notifier.py`: `format_cancelled`, `check_telegram` (`getMe`).
- `health.py`: حصر صحة Supabase/Telegram/النبضة/Gate/المحركات/آخر تحديث.
- `app.py`: لوحة صحة + تحذيرات Gate + وقت تحديث حقيقي.
- `admin_panel.py`: ترقيم صفحات آمن + ملخص الحالات (paid/trial/expired).
- `bot_listener.py`: `/cancel_signal <id>` للمالك/المشرف، وحجب الأوامر التحليلية للمنتهين مع إبقاء الاشتراك/الدعم.
- `maintenance.py`: فحوصات schema/Telegram، قفل مهمة، تسجيل JSON منظّم.
- `migrations/001_audit_log.sql`, `002_signal_integrity.sql`, `003_job_locks.sql`.
- `supabase_schema.sql`: `audit_log` + trigger، فهارس dedupe/unique، RLS بدون سياسات عامة، `job_locks` و`try_job_lock`.
- `logging_config.py`, `.env.example`, `ARCHITECTURE.md`, `TROUBLESHOOTING.md`, `tests` جديدة.
- Workflow concurrency/permissions، وتحديث README للترحيل/النسخ المجانية/الاختبارات.

### Changed
- `monitor.process_symbol` يمر عبر Gate فقط (لا تحقق مزدوج)، ويسجّل Gate في اللقطة.
- `notifier.send` يبقى يبث لـ paid/trial فقط (اختبارات صريحة).
- `data_quality.check` واجهة غير متوقفة، لكن `gate` استخدم `audit`.
- `store.CLOSED_STATES` يشمل `cancelled`.
- `pair_news._rated_news` يحمي من كاش `None` ويفلتر زمنياً.

### Fixed
- `news_engine` كان يبنى `"assets"` بشكل خاطئ (قوائم بدل مفاتيح) — سُصل.
- `intelligence.fetch_news` كان يحتاج `requests` — استُعيد الاستيراد.
- `monitor` لم يكن يستدعي الاستعادة صراحةً — أُضيف `recover_open_signals` في بداية التشغيل.
- `admin_panel.user_list` يتعامل مع صف خارج النطاق ويعرض ملخص.
- `notifier` لم يكن لديه فحص صحة بوت — أُضيف `check_telegram`.

### Tests
- 67 اختباراً passing (قبل هذه الخطوة): Gate bypass، دورة حياة، إشعارات/انتهاء، صحة/سكيمات، أخبار، إدارة.
- تشمل حالات: رفض Gate قبل المحرك، منع إنشاء إشارة، إلغاء/استعادة/تكرار، Fallback وربط الأصول، استبعاد المنتهي من البث، فهارس/RLS، صحة كاملة.

### Security / Ops
- الأسرار في Secrets/ENV فقط؛ `.env.example` بدون قيم.
- لا سياسات RLS عامة؛ service_role للعمليات.
- أقفال مهام + concurrency + read-only permissions في Actions.
- الترحيلات idempotent مع إلغاء تكرار مبدئي (خدار: نسخة احتياطية أول مرة).

### Notes
- `backup_owner`/استعادة الملكية لم تتغير؛ `RECOVERY_CODE` يبقى سراً و16 حرفاً كحد أدنى.
- Gold tracking يعتمد على السعر الحي؛ فقدان اللمسات أثناء الانقطاع حدود معروفة.