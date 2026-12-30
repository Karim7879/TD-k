TD-K — Gold & Forex Analysis System

An automated system that analyzes XAUUSD, EURUSD, GBPUSD, and USDJPY, sends signals to Telegram, tracks virtual trades until closure, and displays results on a Streamlit dashboard.
⚠️ Disclaimer: This is an educational tool for automated analysis and does not constitute financial advice. Profits are not guaranteed, and validation scores do not represent win probability. The user is solely responsible for their trading decisions.

Components


Component	Technology	Role
Monitor
	GitHub Actions	Analyzes every 5 minutes and tracks every 1 minute
Bot
	GitHub Actions	Handles Telegram commands and subscriptions
Dashboard
	Streamlit	Displays market data, signals, and accuracy
Database
	Supabase	Stores users, signals, and payments
Android App
	WebView	Accesses the dashboard and bot from mobile


How Signals Are Generated

1. Engines: Multi-timeframe trend (1d, 4h, 1h, 15m), momentum, Smart Money Concepts (OB, FVG, BOS, Sweep), and news sentiment. A macro engine is also included for Gold.
2. Pair News: AI evaluates the impact of each news item on USD, EUR, GBP, and JPY. Its weight in Forex is 15%, applied only when relevant news is available.
3. Consensus: A minimum score of 25 (for Buy) or -25 (for Sell), with at least 55% weight agreement across engines.
4. Strict Validation: No signal is issued below a score of 70/100.
5. Blackout Filter: Pauses signal generation near high-impact US economic news events.

Trade Management


Parameter	Value
Stop Loss
	1.5 × ATR
Take Profit 1
	2× Stop Loss distance
Take Profit 2
	3× Stop Loss distance
Signal Expiry
	48 hours
Max Open Signals
	5 total (1 per symbol)
Daily Loss Limit
	3 losses (UTC time)

Signal states: open, tp1_hit, tp2_hit, sl_hit, expired, and cancelled.

Installation


1. Supabase

Run supabase_schema.sql in the SQL Editor, then execute the following to store Forex prices with full decimal precision:
sql
alter table signals
  alter column entry type numeric(18,6),
  alter column stop_loss type numeric(18,6),
  alter column take_profit_1 type numeric(18,6),
  alter column take_profit_2 type numeric(18,6);
alter table signal_events
  alter column price type numeric(18,6);
Use code with caution.

2. Environment Variables

Add these in GitHub → Settings → Secrets and variables → Actions, and in Streamlit → Settings → Secrets.

Variable	Description
TELEGRAM_BOT_TOKEN
	Bot token from BotFather
TELEGRAM_CHAT_ID
	Chat ID that receives signals
ADMIN_ID
	Admin user ID (defaults to TELEGRAM_CHAT_ID)
SUPABASE_URL
	Supabase project URL
SUPABASE_KEY
	Public anon key
SUPABASE_SERVICE_KEY
	Service role key (Secret)
OPENROUTER_API_KEY
	API key for AI news analysis
OPENROUTER_MODEL
	Optional custom model name
USDT_TRC20 & BTC_ADDRESS
	Crypto wallet addresses for receiving subscriptions

Never hardcode any API keys or secrets inside the code or this file.

3. Streamlit

Deploy a new app from the repository and set app.py as the main file.

4. GitHub Actions


File	Function	Trigger
monitor.yml
	Monitor and bot listener	Scheduled & Manual
tests.yml
	Automated unit tests	On every push
maintenance.yml
	Code & system health check	Every 6 hours, on push, or manual
backtest.yml
	Historical backtest for Gold	Manual
build-apk.yml
	Build Android APK	Manual


Bot Commands


Public Commands	Admin Commands
/start /status /subscribe
	/users /pending
/price /markets /scan
	/approve /reject
/news /signals /stats
	/broadcast
/paid /support /cancel
	
Some commands require an active subscription. The free trial lasts 7 days, and subscription plans are: 15 USDT monthly, 40 USDT quarterly (3 months), and 130 USDT annually. Payments are reviewed manually.

Project Structure


File	Role
app.py & pages/
	Main dashboard, Market Intelligence, and Accuracy pages
monitor.py
	Main monitoring loop
tracker.py
	Signal tracking and state recovery
store.py
	Sensitive database operations
db.py
	Users, subscriptions, and statistics
bot_listener.py
	Telegram bot command handlers
notifier.py
	Telegram message formatting and delivery
data_engine.py
	Live prices and historical candles
consensus_engine.py & scoring_engine.py
	Decision consensus and 100-point validation
technical_engine.py & smc_engine.py
	Technical indicators and Smart Money analysis
news_engine.py & pair_news.py
	Gold and currency pair news sentiment
intelligence.py, reasoning.py, & regime.py
	Economic calendar and market regime analysis
accuracy.py
	Signal accuracy calculations
ml_engine.py & evaluation.py
	ML experiments and evaluation (unused in live decisions)
maintenance.py & backtest.py
	System diagnostics and historical backtesting
config.py
	Global settings and symbol configurations


Testing

bash
pip install -r requirements.txt pytest
python -m pytest -q
Use code with caution.
Tests cover the full signal lifecycle, state recovery, simulated Telegram/database outages, pair news sentiment, and accuracy calculations.

Troubleshooting


Issue	Solution
ConnectError in Streamlit
	Verify SUPABASE_URL and reboot the app
Telegram messages not arriving
	Check bot token, chat ID, and ensure you sent /start
Monitor stopped
	Check the Actions tab and trigger Run workflow manually
Check monitor heartbeat
	select value from system_meta where key='heartbeat';


Known Limitations

• Gold tracking relies on live spot prices and may miss brief price touches during outages.
• GitHub Actions schedules may experience slight delays as it is not a dedicated 24/7 VPS.
• Free price and news data providers may occasionally experience downtime or latency.
• Historical backtesting is currently implemented for Gold only and does not guarantee future performance.
• Engine weights have not yet been validated with extensive live trading data.
