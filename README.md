# TD-K — Gold & Forex Analysis System

An automated system that analyzes **XAUUSD, EURUSD, GBPUSD, and USDJPY**, sends signals to Telegram, tracks virtual trades until closure, and displays results on a Streamlit dashboard.

> ⚠️ **Disclaimer:** An educational tool for automated analysis, not financial advice. There is no guarantee of profit, and the validation score is not a probability of success. The user is solely responsible for their decisions.

## Components

| Component | Technology | Role |
|---|---|---|
| Monitor | GitHub Actions | Analyzes every 5 minutes and tracks every minute |
| Bot | GitHub Actions | Telegram commands and subscriptions |
| Dashboard | Streamlit | Displays market, signals, and accuracy |
| Database | Supabase | Users, signals, and payments |
| Android App | WebView | Opens the dashboard and bot from mobile |

## How Signals Are Generated

1. **Gate:** The single decision entry point checks market hours and candle quality before running any analysis engine. Monitor, bot scans, and dashboard decisions all use its result.
2. **Engines:** Multi-timeframe trend (1d, 4h, 1h, 15m), momentum, Smart Money (OB, FVG, BOS, Sweep), and news. A macro engine is added for Gold.
3. **Pair News:** AI evaluates the impact of each news item on USD, EUR, GBP, and JPY. Its weight in Forex is 15% only when available.
4. **Strict Validation:** No signal below 70 out of 100; Gate rejection reasons are shown rather than replaced by a separate dashboard decision.
5. **Pause:** Near high-impact US news.

## Trade Management

| Item | Value |
|---|---|
| Stop Loss | 1.5 × ATR |
| Take Profit 1 | Double the stop distance |
| Take Profit 2 | Triple the stop distance |
| Validity Duration | 48 hours |
| Max Open Trades | 5, and one trade per symbol |
| Daily Loss Limit | 3 losses (UTC time) |

Signal states: `open`, `tp1_hit`, `tp2_hit`, `sl_hit`, `expired`, and `cancelled`.

## Installation

### 1. Supabase
Run `supabase_schema.sql` in the SQL Editor, **then run this** to store Forex prices accurately:

```sql
alter table signals
  alter column entry type numeric(18,6),
  alter column stop_loss type numeric(18,6),
  alter column take_profit_1 type numeric(18,6),
  alter column take_profit_2 type numeric(18,6);
alter table signal_events
  alter column price type numeric(18,6);
```

### 2. Environment Variables
Added in **GitHub ← Settings ← Secrets and variables ← Actions**, and in **Streamlit ← Settings ← Secrets**.

| Variable | Description |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot token from BotFather |
| `TELEGRAM_CHAT_ID` | Chat ID that receives signals |
| `ADMIN_ID` | Admin ID (default `TELEGRAM_CHAT_ID`) |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_KEY` | Public key |
| `SUPABASE_SERVICE_KEY` | Service key, **secret** |
| `OPENROUTER_API_KEY` | AI news analysis |
| `OPENROUTER_MODEL` | Optional |
| `USDT_TRC20` & `BTC_ADDRESS` | Subscription receiving addresses |

**Do not write any key inside the code or in this file.**

### 3. Streamlit
Create an app from the repository, and set `app.py` as the main file.

### 4. GitHub Actions

| File | Function | Trigger |
|---|---|---|
| `monitor.yml` | Monitor and bot | Scheduled and manual |
| `tests.yml` | Tests | On every push |
| `maintenance.yml` | Code and system check | Every 6 hours, on push, or manually |
| `backtest.yml` | Historical backtest for Gold | Manual |
| `build-apk.yml` | Build Android app | Manual |

## Bot Commands

| For Everyone | For Admin |
|---|---|
| `/start` `/status` `/subscribe` | `/users` `/pending` |
| `/price` `/markets` `/scan` | `/approve` `/reject` |
| `/news` `/signals` `/stats` | `/broadcast` |
| `/paid` `/support` `/cancel` | |

Some commands require an active subscription. New users receive a 7-day free trial. Signal notifications are sent only to users with active trial or paid access; when access expires, analytical commands and signal notifications stop while `/subscribe` and `/support` remain available. Plans are: 15 USDT monthly, 40 for three months, and 130 annually. Payments are reviewed manually.

The GitHub Actions schedules are configurable in `.github/workflows/monitor.yml`. The current long-running schedules can exceed GitHub's free monthly runner-minute allowance; using only free plans requires reducing their frequency and/or run duration. GitHub may also delay scheduled jobs.

## Project Structure

| File | Role |
|---|---|
| `app.py` & `pages/` | Dashboard and Market Intelligence & Accuracy pages |
| `monitor.py` | Monitoring loop |
| `tracker.py` | Trade tracking and recovery |
| `store.py` | Sensitive database operations |
| `db.py` | Users, subscriptions, and statistics |
| `bot_listener.py` | Bot commands |
| `notifier.py` | Telegram messages |
| `data_engine.py` | Prices and candles |
| `consensus_engine.py` & `scoring_engine.py` | Decision and validation |
| `technical_engine.py` & `smc_engine.py` | Technical analysis |
| `news_engine.py` & `pair_news.py` | Gold and pair news |
| `intelligence.py`, `reasoning.py`, & `regime.py` | Calendar and market analysis |
| `accuracy.py` | Signal accuracy |
| `ml_engine.py` & `evaluation.py` | Experiments and evaluation; ML is not used in decisions |
| `maintenance.py` & `backtest.py` | Diagnostics and historical backtest |
| `config.py` | Settings and symbols |

## Tests

```bash
pip install -r requirements.txt pytest
python -m pytest -q
```

Covers trade lifecycle, recovery, simulated Telegram and database outages, pair news, and accuracy calculation.

## Common Issues

| Issue | Solution |
|---|---|
| `ConnectError` in Streamlit | Check `SUPABASE_URL` then restart the app |
| Telegram messages not arriving | Check token, chat ID, and that you sent `/start` |
| Monitor stopped | Review Actions then press Run workflow |
| Monitor heartbeat | `select value from system_meta where key='heartbeat';` |

## Known Limitations

- Gold tracking relies on live price, and may miss a touch that occurred during an outage.
- GitHub Actions scheduling may be delayed, as it is not a permanent server.
- Free price and news sources may fail or lag.
- Historical backtest is for Gold only, and does not prove future performance.
- Engine weights have not been proven with sufficient real results.

## S-Class Upgrades (v2.0)

- **Single Gate:** `gate.py` is the only decision entry point. `monitor`, `/scan`, `/markets`, and the dashboard all pass data through market-hours + data-quality checks before any engine runs. Rejections include reason codes/messages and never produce a plan.
- **Structured decisions:** Gate results expose `gate.accepted`, `gate.reason_code`, `gate.reasons`, and `gate.checked_at`; monitor snapshots store the same metadata.
- **Data quality:** `data_quality.audit()` returns per-timeframe issues (`missing_candles`, `insufficient_candles`, `stale_candles`, `missing_live_price`, `live_price_gap`) while preserving the old `check()` API.
- **News assets/time:** Free news is filtered by time (24h in `news_engine`, 48h in `intelligence`), linked to assets (`XAUUSD`, `EURUSD`, `GBPUSD`, `USDJPY`, `USD`, `EUR`, `GBP`, `JPY`), scored per horizon (`1h`, `4h`, `1d`), and exposed with `mode: ai|fallback` and `fallback_reason` when AI is unavailable.
- **Unified signal log:** `db.create_signal` writes a `created` event; transitions write TP1/TP2/SL/expired/cancelled events. `store.cancel_signal` / `tracker.cancel_signal` support cancellation with idempotent notifications. `signal_events` has a unique `(signal_id, event_type)` index.
- **Recovery:** `tracker.recover_open_signals` re-tracks open signals after restart using live prices; `monitor.run_once` calls it at startup. The outbox prevents duplicate messages and retries failed sends.
- **Database/security:** `supabase_schema.sql` + `migrations/001..003` add `audit_log`, an audit trigger, dedupe of existing open signals, unique open-slot and event indexes, RLS with no public policies, and `job_locks` / `try_job_lock`. Secrets remain only in GitHub Secrets / Streamlit Secrets / ENV (`.env.example` provided).
- **Health/UI:** `health.py` aggregates Supabase, Telegram (`getMe`), heartbeat, last gate, engines, and real update time. Streamlit shows a health panel and gate warnings; maintenance adds schema/Telegram checks, structured JSON logs, and a maintenance job lock.
- **Reliability:** All workflows use concurrency groups (`cancel-in-progress: false`) and read-only permissions; maintenance/backtest cannot overlap unexpectedly. Free-tier notes are below.

### Arabic summary

أصبح `gate.py` هو المصدر الوحيد للقرار، وكل الفروع (المراقب، بوت تيليغرام، لوحة Streamlit) تمر عبر فحوصات السوق وجودة البيانات. الأخبار المجانية مرتبطة بالأصول ومرشّحة زمنياً، مع وضع احتياطي بدون AI. سجل الإشارات موحّد يشمل الإنشاء/TP1/TP2/SL/الإلغاء وينعكس تلقائياً بعد إعادة التشغيل. أُضيف سجل تدقيق وفهارس منع تكرار وRLS محصّن، وترحيلات آمنة. لوحة Streamlit تعرض صحة Supabase/Telegram/النبضة وآخر تحديث حقيقي، والبوت يتوقف عن الإشعارات والتحليل عند انتهاء التجربة/الاشتراك مع إبقاء `/subscribe` و`/support` متاحين.

## Free-Tier Compatibility

| Service | Free-plan note |
|---|---|
| GitHub Actions | Public repos get free standard runner minutes. For private repos, the 2,000-minute/month quota is small for 24/7 loops: reduce cron frequency/loop duration or run on a always-on host. Scheduled jobs may be delayed/queued. |
| Streamlit Community Cloud | Free apps sleep after inactivity and have resource limits; keep `app.py` lightweight and cache data/health with `ttl`. Secrets belong in Streamlit Secrets, not the repo. |
| Supabase Free | 2 projects, limited database/storage/MAU. Keep `system_meta`/outbox compact, use indexes, and avoid large backfills in scheduled jobs. Migrations are idempotent. |
| Telegram | Bot API is free; respect rate limits. Notifications fan out to active paid/trial users only; expired/new users receive no analytical broadcasts. |

## Migrations

Fresh install: run `supabase_schema.sql` in Supabase SQL Editor. Existing installs: run `migrations/001_audit_log.sql`, `002_signal_integrity.sql`, `003_job_locks.sql` in order (all idempotent). The migration cancels duplicate open signals (keeping the oldest), de-duplicates events, then creates the unique indexes. Back up before applying the dedupe step.

## Additional Bot Command

- `/cancel_signal <id>` — owner/staff only; cancels an open/tp1_hit signal, logs `cancelled`, and sends one notification.

## New Tests

The suite now covers Gate rejection before consensus, monitor acceptance/rejection routing, tracker cancel/duplicate/recovery, news time filtering/asset linking/fallback, expired-user notification exclusion, health aggregation, and schema/index invariants. Run:

```bash
python -m pytest -q
```
