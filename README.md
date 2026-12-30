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

1. **Engines:** Multi-timeframe trend (1d, 4h, 1h, 15m), momentum, Smart Money (OB, FVG, BOS, Sweep), and news. A macro engine is added for Gold.
2. **Pair News:** AI evaluates the impact of each news item on USD, EUR, GBP, and JPY. Its weight in Forex is 15% only when available.
3. **Consensus:** A score of at least 25 (for Buy) or -25 (for Sell), with 55% weight agreement.
4. **Strict Validation:** No signal below 70 out of 100.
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

Some commands require an active subscription. The free trial is 7 days, and plans are: 15 USDT monthly, 40 for three months, and 130 annually. Payments are reviewed manually.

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
