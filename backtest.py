# backtest.py — اختبار تاريخي بمحرك القرار الحي (الإجماع + التقييم 70) لكل الرموز
import pandas as pd
import yfinance as yf
import consensus_engine
import scoring_engine
from config import SYMBOLS, SIGNAL_EXPIRY_HOURS
from db import save_backtest
from market_hours import market_hours_open

# لا توجد أخبار تاريخية: تُحسب محايدة، والبيانات تُعتبر حديثة
consensus_engine.get_pair_news = lambda symbol: {"avg": 0.0, "count": 0, "bullish": [], "bearish": []}
consensus_engine.fetch_calendar = lambda: []
consensus_engine.blackout = lambda events: None
scoring_engine._data_quality = lambda data, meta: (5.0, [])

COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

def _load(ticker, period, interval):
    df = yf.download(ticker, period=period, interval=interval, progress=False,
                     auto_adjust=False, threads=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[COLUMNS].dropna()
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_convert("UTC").tz_localize(None)
    return df.sort_index()

def _simulate(path, direction, entry, plan):
    """نفس قواعد التتبع: بعد الهدف الأول يصبح الوقف سعر الدخول."""
    side = 1 if direction == "buy" else -1
    sl, tp1, tp2 = plan["stop_loss"], plan["take_profit_1"], plan["take_profit_2"]
    pnl = lambda price: side * (price - entry) / entry * 100
    reached = False
    for when, row in path.iterrows():
        low, high = float(row["Low"]), float(row["High"])
        worst, best = (low, high) if side == 1 else (high, low)
        if reached and side * (worst - entry) <= 0:
            return "breakeven", when, 0.0
        if not reached and side * (worst - sl) <= 0:
            return "sl_hit", when, pnl(sl)
        if side * (best - tp2) >= 0:
            return "tp2_hit", when, pnl(tp2)
        reached = reached or side * (best - tp1) >= 0
    return "expired", path.index[-1], pnl(float(path["Close"].iloc[-1]))

def backtest_symbol(symbol):
    cfg = SYMBOLS[symbol]
    d1 = _load(cfg["yf"], "2y", "1d")
    h1 = _load(cfg["yf"], "6mo", "60m")
    m15 = _load(cfg["yf"], "60d", "15m")
    if d1.empty or h1.empty or m15.empty:
        print(f"{symbol}: ❌ تعذر تحميل البيانات")
        return []
    trades, busy_until = [], m15.index[0]
    # آخر مدة الصلاحية تُترك حتى تكتمل كل صفقة
    last = m15.index[-1] - pd.Timedelta(hours=SIGNAL_EXPIRY_HOURS)
    for bar in h1.index[(h1.index >= m15.index[0]) & (h1.index <= last)]:
        now = bar + pd.Timedelta(hours=1)  # القرار بعد إغلاق الشمعة
        if now <= busy_until or not market_hours_open(now.tz_localize("UTC").to_pydatetime(), cfg["kind"]):
            continue
        hours = h1[h1.index <= bar].tail(600)
        data = {
            "1d": d1[d1.index < now.normalize()].tail(252),
            "4h": hours.resample("4h").agg({"Open": "first", "High": "max", "Low": "min",
                                            "Close": "last", "Volume": "sum"}).dropna(),
            "1h": hours,
            "15m": m15[m15.index < now].tail(500),
        }
        price = float(hours["Close"].iloc[-1])
        meta = {"kind": cfg["kind"], "decimals": cfg["decimals"], "live_price": price}
        res = consensus_engine.evaluate(data, meta, symbol=symbol)
        if not res.get("ok") or res["decision"] == "wait":
            continue
        path = m15[(m15.index >= now) & (m15.index < now + pd.Timedelta(hours=SIGNAL_EXPIRY_HOURS))]
        if path.empty:
            continue
        result, busy_until, pnl = _simulate(path, res["decision"], price, res["plan"])
        trades.append({"symbol": symbol, "date": str(now)[:16], "direction": res["decision"],
                       "result": result, "pnl_pct": round(pnl, 3)})
    return trades

def summarize(trades):
    pnls = [t["pnl_pct"] for t in trades]
    count = lambda name: sum(t["result"] == name for t in trades)
    wins, losses = count("tp2_hit"), count("sl_hit")
    cumulative = peak = max_dd = 0.0
    for p in pnls:
        cumulative += p
        peak = max(peak, cumulative)
        max_dd = max(max_dd, peak - cumulative)
    gain = sum(p for p in pnls if p > 0)
    loss = -sum(p for p in pnls if p < 0)
    return {
        "total": len(trades), "wins": wins, "losses": losses,
        "breakeven": count("breakeven"), "expired": count("expired"),
        "win_rate": round(wins / (wins + losses) * 100, 1) if wins + losses else 0.0,
        "avg_pnl": round(sum(pnls) / len(pnls), 3) if pnls else 0.0,
        "max_dd": round(max_dd, 2),
        "profit_factor": round(gain / loss, 2) if loss else 0.0,
    }

def run_backtest():
    trades = []
    per_symbol = {}
    for symbol in SYMBOLS:
        found = backtest_symbol(symbol)
        trades += found
        per_symbol[symbol] = summarize(found)
        print(symbol, per_symbol[symbol])
    if not trades:
        print("لا توجد إشارات بلغت 70 في هذه الفترة")
        return None
    trades.sort(key=lambda t: t["date"])
    total = summarize(trades)
    print("=== المجموع (قبل السبريد، دون أخبار) ===", total)
    save_backtest(
        period_start=trades[0]["date"][:10], period_end=trades[-1]["date"][:10],
        total=total["total"], wins=total["wins"], losses=total["losses"],
        expired=total["expired"] + total["breakeven"], win_rate=total["win_rate"],
        avg_pnl=total["avg_pnl"], max_dd=total["max_dd"],
        profit_factor=total["profit_factor"],
        details={"summary": total, "symbols": per_symbol, "sample": trades[-20:]},
    )
    return total

if __name__ == "__main__":
    run_backtest()
