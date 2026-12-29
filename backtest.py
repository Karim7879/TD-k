# backtest.py — Backtest حقيقي على بيانات تاريخية
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from data_engine import _fetch_yf
from technical_engine import analyze_timeframe, add_indicators
from smc_engine import analyze_smc
from ml_engine import train_and_predict
from db import save_backtest

def _simulate_trade(df, entry_idx, direction, entry, sl, tp1, tp2, max_bars=50):
    """محاكاة صفقة على الشموع اللاحقة."""
    end_idx = min(entry_idx + max_bars, len(df) - 1)
    tp1_hit = False
    for i in range(entry_idx + 1, end_idx + 1):
        h = float(df["High"].iloc[i])
        l = float(df["Low"].iloc[i])
        if direction == "buy":
            if l <= sl:
                return {"result": "sl_hit", "bars": i - entry_idx, "pnl_pct": -1.5 * abs(entry - sl) / entry * 100}
            if h >= tp2:
                return {"result": "tp2_hit", "bars": i - entry_idx, "pnl_pct": 3.0 * abs(tp2 - entry) / entry * 100}
            if h >= tp1 and not tp1_hit:
                tp1_hit = True
        else:
            if h >= sl:
                return {"result": "sl_hit", "bars": i - entry_idx, "pnl_pct": -1.5 * abs(sl - entry) / entry * 100}
            if l <= tp2:
                return {"result": "tp2_hit", "bars": i - entry_idx, "pnl_pct": 3.0 * abs(entry - tp2) / entry * 100}
            if l <= tp1 and not tp1_hit:
                tp1_hit = True
    if tp1_hit:
        return {"result": "tp1_only", "bars": end_idx - entry_idx, "pnl_pct": 1.5 * abs(tp1 - entry) / entry * 100}
    return {"result": "expired", "bars": end_idx - entry_idx, "pnl_pct": 0.0}

def run_backtest(period="6mo", interval="60m", step_bars=4):
    """backtest شامل - يشتغل على بيانات 6 أشهر بشموع 1h."""
    print(f"[Backtest] Fetching {period} {interval}...")
    df = _fetch_yf(period, interval)
    if df is None or len(df) < 200:
        print("❌ بيانات غير كافية")
        return None
    print(f"[Backtest] Loaded {len(df)} candles")
    df = add_indicators(df.copy())

    results = []
    closed_signals = 0
    open_positions = []

    for i in range(100, len(df) - 50, step_bars):
        sub = df.iloc[:i + 1].copy()
        try:
            res = analyze_timeframe(sub)
            if not res:
                continue
            # مبسّط: نستخدم مؤشرات 1h فقط
            if res["score"] >= 25:
                direction = "buy"
                confidence = min(100, 50 + res["score"] * 0.5)
            elif res["score"] <= -25:
                direction = "sell"
                confidence = min(100, 50 + abs(res["score"]) * 0.5)
            else:
                continue

            # تحقق من عدم وجود صفقة مفتوحة
            if open_positions:
                continue

            entry = float(df["Close"].iloc[i])
            atr = float(df["ATR"].iloc[i])
            if atr <= 0:
                continue
            sl_dist = 1.5 * atr
            if direction == "buy":
                sl = entry - sl_dist
                tp1 = entry + 2 * sl_dist
                tp2 = entry + 3 * sl_dist
            else:
                sl = entry + sl_dist
                tp1 = entry - 2 * sl_dist
                tp2 = entry - 3 * sl_dist

            sim = _simulate_trade(df, i, direction, entry, sl, tp1, tp2)
            results.append({
                "idx": i, "date": str(df.index[i])[:16],
                "direction": direction, "entry": entry,
                "sl": sl, "tp1": tp1, "tp2": tp2,
                "confidence": confidence,
                **sim
            })
        except Exception as e:
            continue

    if not results:
        print("❌ لا توجد نتائج")
        return None

    wins = sum(1 for r in results if r["result"] == "tp2_hit")
    losses = sum(1 for r in results if r["result"] == "sl_hit")
    tp1_only = sum(1 for r in results if r["result"] == "tp1_only")
    expired = sum(1 for r in results if r["result"] == "expired")
    total = len(results)

    # معالجة tp1_only كـ win جزئي
    effective_wins = wins + tp1_only * 0.5
    decided = wins + losses + tp1_only
    win_rate = (effective_wins / decided * 100.0) if decided > 0 else 0.0

    pnls = [r["pnl_pct"] for r in results]
    avg_pnl = sum(pnls) / len(pnls) if pnls else 0.0

    # Max drawdown
    cumulative = 0
    peak = 0
    max_dd = 0
    for p in pnls:
        cumulative += p
        if cumulative > peak:
            peak = cumulative
        dd = peak - cumulative
        if dd > max_dd:
            max_dd = dd

    # Profit factor
    gross_profit = sum(p for p in pnls if p > 0)
    gross_loss = abs(sum(p for p in pnls if p < 0))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.9

    summary = {
        "total": total, "wins": wins, "losses": losses,
        "tp1_only": tp1_only, "expired": expired,
        "win_rate": round(win_rate, 1),
        "avg_pnl": round(avg_pnl, 2),
        "max_dd": round(max_dd, 2),
        "profit_factor": round(profit_factor, 2),
    }
    print(f"\n=== نتائج Backtest ===")
    print(f"الإشارات: {total} | رابحة: {wins} | خاسرة: {losses} | TP1 فقط: {tp1_only} | منتهية: {expired}")
    print(f"نسبة النجاح: {win_rate:.1f}%")
    print(f"متوسط الحركة: {avg_pnl:+.2f}%")
    print(f"أقصى تراجع: -{max_dd:.2f}%")
    print(f"Profit Factor: {profit_factor:.2f}")

    # حفظ في DB
    try:
        save_backtest(
            period_start=str(df.index[100])[:10],
            period_end=str(df.index[-50])[:10],
            total=total, wins=wins, losses=losses, expired=expired + tp1_only,
            win_rate=win_rate, avg_pnl=avg_pnl,
            max_dd=max_dd, profit_factor=profit_factor,
            details={"summary": summary, "sample": results[:20]},
        )
    except Exception as e:
        print("save_backtest:", e)

    return summary

if __name__ == "__main__":
    run_backtest(period="6mo", interval="60m", step_bars=4)
