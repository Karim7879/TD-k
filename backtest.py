# backtest.py — Backtest على بيانات تاريخية (نسخة مستقلة عن data_engine)
import pandas as pd
import yfinance as yf
from technical_engine import analyze_timeframe, add_indicators
from db import save_backtest

SYMBOL = "GC=F"

def _load(period, interval):
    df = yf.download(SYMBOL, period=period, interval=interval, progress=False,
                     auto_adjust=False, threads=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna().sort_index()

def _simulate_trade(df, start, direction, entry, sl, tp1, tp2, max_bars=50):
    side = 1 if direction == "buy" else -1
    end = min(start + max_bars, len(df) - 1)
    tp1_hit = False
    for i in range(start + 1, end + 1):
        high, low = float(df["High"].iloc[i]), float(df["Low"].iloc[i])
        worst, best = (low, high) if side == 1 else (high, low)
        if side * (worst - sl) <= 0:
            return "sl_hit", i, -abs(entry - sl) / entry * 100
        if side * (best - tp2) >= 0:
            return "tp2_hit", i, abs(tp2 - entry) / entry * 100
        if side * (best - tp1) >= 0:
            tp1_hit = True
    if tp1_hit:
        return "tp1_only", end, abs(tp1 - entry) / entry * 100
    # منتهية: تُحسب بسعر الإغلاق الفعلي
    return "expired", end, side * (float(df["Close"].iloc[end]) - entry) / entry * 100

def run_backtest(period="6mo", interval="60m", step_bars=4):
    print(f"[Backtest] Fetching {period} {interval}...")
    df = _load(period, interval)
    if len(df) < 200:
        print("❌ بيانات غير كافية")
        return None
    print(f"[Backtest] Loaded {len(df)} candles")
    df = add_indicators(df.copy())

    results, busy_until, errors = [], 0, 0
    for i in range(100, len(df) - 50, step_bars):
        if i <= busy_until:  # صفقة واحدة مفتوحة في كل مرة
            continue
        try:
            res = analyze_timeframe(df.iloc[:i + 1].copy())
        except Exception as e:
            if not errors:
                print("analyze error:", repr(e))
            errors += 1
            continue
        if not res or abs(res["score"]) < 25:
            continue
        direction = "buy" if res["score"] > 0 else "sell"
        side = 1 if direction == "buy" else -1
        entry, atr = float(df["Close"].iloc[i]), float(df["ATR"].iloc[i])
        if not atr > 0:
            continue
        dist = 1.5 * atr
        sl, tp1, tp2 = entry - side * dist, entry + side * 2 * dist, entry + side * 3 * dist
        result, busy_until, pnl = _simulate_trade(df, i, direction, entry, sl, tp1, tp2)
        results.append({"date": str(df.index[i])[:16], "direction": direction,
                        "entry": entry, "result": result, "pnl_pct": pnl})

    if not results:
        print(f"❌ لا توجد نتائج (أخطاء: {errors})")
        return None

    count = lambda name: sum(1 for r in results if r["result"] == name)
    wins, losses = count("tp2_hit"), count("sl_hit")
    tp1_only, expired = count("tp1_only"), count("expired")
    pnls = [r["pnl_pct"] for r in results]
    total = len(pnls)
    win_rate = sum(1 for p in pnls if p > 0) / total * 100
    avg_pnl = sum(pnls) / total
    cumulative = peak = max_dd = 0.0
    for p in pnls:
        cumulative += p
        peak = max(peak, cumulative)
        max_dd = max(max_dd, peak - cumulative)
    gain = sum(p for p in pnls if p > 0)
    loss = -sum(p for p in pnls if p < 0)
    profit_factor = gain / loss if loss else 999.9

    print("\n=== نتائج Backtest ===")
    print(f"الإشارات: {total} | TP2: {wins} | وقف: {losses} | TP1 فقط: {tp1_only} | منتهية: {expired}")
    print(f"نسبة الصفقات الرابحة: {win_rate:.1f}%")
    print(f"متوسط الحركة: {avg_pnl:+.2f}%")
    print(f"أقصى تراجع: -{max_dd:.2f}%")
    print(f"Profit Factor: {profit_factor:.2f}")

    summary = {"total": total, "wins": wins, "losses": losses, "tp1_only": tp1_only,
               "expired": expired, "win_rate": round(win_rate, 1), "avg_pnl": round(avg_pnl, 2),
               "max_dd": round(max_dd, 2), "profit_factor": round(profit_factor, 2)}
    try:
        save_backtest(
            period_start=str(df.index[100])[:10], period_end=str(df.index[-1])[:10],
            total=total, wins=wins, losses=losses, expired=expired + tp1_only,
            win_rate=win_rate, avg_pnl=avg_pnl, max_dd=max_dd,
            profit_factor=profit_factor, details={"summary": summary, "sample": results[:20]},
        )
    except Exception as e:
        print("save_backtest:", e)
    return summary

if __name__ == "__main__":
    run_backtest()
