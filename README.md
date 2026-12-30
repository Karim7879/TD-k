# TD-K — نظام تحليل الذهب والفوركس

نظام آلي يحلل **XAUUSD و EURUSD و GBPUSD و USDJPY**، ويرسل الإشارات إلى Telegram، ويتابع الصفقات الافتراضية حتى إغلاقها، ويعرض النتائج في لوحة Streamlit.

> ⚠️ **تنبيه:** أداة تعليمية للتحليل الآلي، وليست نصيحة مالية. لا توجد ضمانة للربح، ودرجة التقييم ليست احتمال نجاح. المستخدم وحده مسؤول عن قراراته.

## المكونات

| المكون | التقنية | الدور |
|---|---|---|
| المراقب | GitHub Actions | تحليل كل 5 دقائق وتتبع كل دقيقة |
| البوت | GitHub Actions | أوامر Telegram والاشتراكات |
| اللوحة | Streamlit | عرض السوق والإشارات والدقة |
| قاعدة البيانات | Supabase | المستخدمون والإشارات والمدفوعات |
| تطبيق Android | WebView | فتح اللوحة والبوت من الهاتف |

## كيف تصدر الإشارة

1. **المحركات:** الاتجاه متعدد الأطر (1d, 4h, 1h, 15m)، والزخم، وSmart Money (OB, FVG, BOS, Sweep)، والأخبار. ويضاف للذهب محرك الماكرو.
2. **أخبار الأزواج:** يقيّم الذكاء الاصطناعي تأثير كل خبر على USD وEUR وGBP وJPY. وزنها في الفوركس 15% عند توفرها فقط.
3. **الإجماع:** نتيجة لا تقل عن 25 (للشراء) أو -25 (للبيع)، مع اتفاق 55% من الأوزان.
4. **التقييم الصارم:** لا إشارة دون 70 من 100.
5. **التوقف:** قرب الأخبار الأمريكية القوية.

## إدارة الصفقة

| البند | القيمة |
|---|---|
| وقف الخسارة | 1.5 × ATR |
| الهدف الأول | ضعف مسافة الوقف |
| الهدف الثاني | ثلاثة أضعاف مسافة الوقف |
| مدة الصلاحية | 48 ساعة |
| الحد الأقصى للصفقات المفتوحة | 5، وصفقة واحدة لكل رمز |
| حد الخسائر اليومي | 3 خسائر (بتوقيت UTC) |

حالات الإشارة: `open` و`tp1_hit` و`tp2_hit` و`sl_hit` و`expired` و`cancelled`.

## التثبيت

### 1. Supabase
نفّذ `supabase_schema.sql` في SQL Editor، **ثم نفّذ هذا** لحفظ أسعار الفوركس بدقة:

```sql
alter table signals
  alter column entry type numeric(18,6),
  alter column stop_loss type numeric(18,6),
  alter column take_profit_1 type numeric(18,6),
  alter column take_profit_2 type numeric(18,6);
alter table signal_events
  alter column price type numeric(18,6);
```

### 2. متغيرات البيئة
تضاف في **GitHub ← Settings ← Secrets and variables ← Actions**، وفي **Streamlit ← Settings ← Secrets**.

| المتغير | الوصف |
|---|---|
| `TELEGRAM_BOT_TOKEN` | مفتاح البوت من BotFather |
| `TELEGRAM_CHAT_ID` | معرف المحادثة التي تستقبل الإشارات |
| `ADMIN_ID` | معرف المدير (الافتراضي `TELEGRAM_CHAT_ID`) |
| `SUPABASE_URL` | رابط المشروع |
| `SUPABASE_KEY` | المفتاح العام |
| `SUPABASE_SERVICE_KEY` | مفتاح الخدمة، **سري** |
| `OPENROUTER_API_KEY` | تحليل الأخبار بالذكاء الاصطناعي |
| `OPENROUTER_MODEL` | اختياري |
| `USDT_TRC20` و `BTC_ADDRESS` | عناوين استقبال الاشتراكات |

**لا تكتب أي مفتاح داخل الكود أو في هذا الملف.**

### 3. Streamlit
أنشئ تطبيقاً من المستودع، وحدد `app.py` ملفاً رئيسياً.

### 4. GitHub Actions

| الملف | الوظيفة | التشغيل |
|---|---|---|
| `monitor.yml` | المراقب والبوت | مجدول ويدوي |
| `tests.yml` | الاختبارات | عند كل رفع |
| `maintenance.yml` | فحص الكود والنظام | كل 6 ساعات وعند الرفع أو يدوياً |
| `backtest.yml` | اختبار تاريخي للذهب | يدوي |
| `build-apk.yml` | بناء تطبيق Android | يدوي |

## أوامر البوت

| للجميع | للمدير |
|---|---|
| `/start` `/status` `/subscribe` | `/users` `/pending` |
| `/price` `/markets` `/scan` | `/approve` `/reject` |
| `/news` `/signals` `/stats` | `/broadcast` |
| `/paid` `/support` `/cancel` | |

بعض الأوامر تتطلب اشتراكاً فعالاً. الفترة التجريبية 7 أيام، والخطط: 15 USDT شهرياً، و40 لثلاثة أشهر، و130 سنوياً. تُراجع المدفوعات يدوياً.

## هيكل المشروع

| الملف | الدور |
|---|---|
| `app.py` و `pages/` | اللوحة وصفحتا الذكاء السوقي والدقة |
| `monitor.py` | حلقة المراقبة |
| `tracker.py` | تتبع الصفقات واستعادتها |
| `store.py` | عمليات قاعدة البيانات الحساسة |
| `db.py` | المستخدمون والاشتراكات والإحصائيات |
| `bot_listener.py` | أوامر البوت |
| `notifier.py` | رسائل Telegram |
| `data_engine.py` | الأسعار والشموع |
| `consensus_engine.py` و `scoring_engine.py` | القرار والتقييم |
| `technical_engine.py` و `smc_engine.py` | التحليل الفني |
| `news_engine.py` و `pair_news.py` | أخبار الذهب والأزواج |
| `intelligence.py` و `reasoning.py` و `regime.py` | التقويم وتحليل السوق |
| `accuracy.py` | دقة الإشارات |
| `ml_engine.py` و `evaluation.py` | تجارب وتقييم، والتعلم الآلي غير مستخدم في القرار |
| `maintenance.py` و `backtest.py` | الفحص والاختبار التاريخي |
| `config.py` | الإعدادات والرموز |

## الاختبارات

```bash
pip install -r requirements.txt pytest
python -m pytest -q
```

تغطي دورة حياة الصفقة، والاستعادة، ومحاكاة انقطاع Telegram وقاعدة البيانات، وأخبار الأزواج، وحساب الدقة.

## مشاكل شائعة

| المشكلة | الحل |
|---|---|
| `ConnectError` في Streamlit | تحقق من `SUPABASE_URL` ثم أعد تشغيل التطبيق |
| لا تصل رسائل Telegram | تحقق من المفتاح ومعرف المحادثة وأنك أرسلت `/start` |
| المراقب متوقف | راجع Actions ثم اضغط Run workflow |
| نبض المراقبة | `select value from system_meta where key='heartbeat';` |

## حدود معروفة

- تتبع الذهب يعتمد على السعر اللحظي، وقد تفوته لمسة حدثت أثناء الانقطاع.
- جدولة GitHub Actions قد تتأخر، فهو ليس خادماً دائماً.
- مصادر الأسعار والأخبار المجانية قد تتعطل أو تتأخر.
- الاختبار التاريخي للذهب فقط، ولا يثبت أداءً مستقبلياً.
- أوزان المحركات لم تُثبت بنتائج حقيقية كافية.
