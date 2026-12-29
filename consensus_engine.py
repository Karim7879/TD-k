# consensus_engine.py — إجماع + نظام تقييم صارم 100 نقطة
from technical_engine import analyze_timeframe
from smc_engine import analyze_smc
from ml_engine import train_and_predict
from news_engine import get_news_summary
from scoring_engine import evaluate_signal

WEIGHTS_GOLD = {"trend": 0.18, "momentum": 0.15, "smc": 0.27, "ml": 0.15, "news": 0.10, "macro": 0.15}
WEIGHTS_FOREX = {"trend": 0.30, "momentum": 0.20, "smc": 0.30, "ml": 0.20}
THRESHOLD = 25
MIN_VALIDATION_SCORE = 70.0

def _stance(score):
    if score >= 20:
        return "buy"
    if score <= -20:
        return "sell"
    return "wait"

def _group_from_votes(votes, names):
    if not votes:
        return 0.0
    sub = [v for v in votes if v["name"] in names]
    if not sub:
        return 0.0
    bull = sum(1 for v in sub if v["vote"] > 0)
    bear = sum(1 for v in sub if v["vote"] < 0)
    total = len(sub)
    return max(-100.0, min(100.0, (bull - bear) / total * 100))

def evaluate(data, meta, balance=10000, risk_pct=1.0, symbol="XAUUSD"):
    kind = meta.get("kind", "gold")
    weights = WEIGHTS_GOLD if kind == "gold" else WEIGHTS_FOREX
    decimals = int(meta.get("decimals", 2))

    tf_res = {}
    for tf, df in data.items():
        if df is not None and not df.empty and len(df) >= 50:
            r = analyze_timeframe(df)
            if r:
                tf_res[tf] = r
    if not tf_res:
        return {"ok": False, "error": "بيانات غير كافية للتحليل"}

    # --- MTF score ---
    tf_w = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
    mtf_raw = 0.0
    for tf, w in tf_w.items():
        if tf in tf_res:
            mtf_raw += tf_res[tf]["score"] * w
    mtf_raw = max(-100.0, min(100.0, mtf_raw))

    # --- Momentum ---
    votes_4h = tf_res.get("4h", {}).get("votes") or []
    votes_1h = tf_res.get("1h", {}).get("votes") or []
    all_votes = votes_4h + votes_1h
    momentum_names = {"RSI(14)", "MACD", "Stochastic", "الزخم (20 شمعة)", "تباعد RSI"}
    momentum_score = _group_from_votes(all_votes, momentum_names)

    # --- SMC ---
    smc = analyze_smc(data.get("1h"), meta.get("live_price"))
    smc_score = smc["score"]

    # --- ML ---
    ml_result = None
    ml_score = 0.0
    ml_reason = "غير متاح"
    if "1d" in data and not data["1d"].empty:
        ml_result = train_and_predict(data["1d"])
        if ml_result:
            ml_score = max(-100.0, min(100.0, (ml_result["prob_up"] - 0.5) * 200))
            ml_reason = f"احتمالية الصعود {ml_result['prob_up']*100:.1f}% | دقة {ml_result['accuracy']*100:.1f}%"

    # --- News ---
    sent = get_news_summary()
    news_score = max(-100.0, min(100.0, sent["avg"] * 100))

    # --- Engines list ---
    engines = [
        {"key": "trend", "name": "الاتجاه متعدد الأطر", "score": round(mtf_raw, 1),
         "weight": weights["trend"], "stance": _stance(mtf_raw),
         "reasons": [f"{tf}: {tf_res[tf]['score']:+.0f}" for tf in tf_w if tf in tf_res]},
        {"key": "momentum", "name": "فئة الزخم", "score": round(momentum_score, 1),
         "weight": weights["momentum"], "stance": _stance(momentum_score),
         "reasons": [f"{v['name']}: {v['reason']}" for v in all_votes if v["name"] in momentum_names][:4]},
        {"key": "smc", "name": "Smart Money (OB/FVG/BOS/Sweep)", "score": round(smc_score, 1),
         "weight": weights["smc"], "stance": _stance(smc_score),
         "reasons": smc["reasons"][:4] if smc["reasons"] else ["لا مناطق SMC نشطة"]},
        {"key": "ml", "name": "التعلم الآلي Ensemble", "score": round(ml_score, 1),
         "weight": weights["ml"], "stance": _stance(ml_score), "reasons": [ml_reason]},
    ]

    if kind == "gold":
        fg = int(meta.get("fear_greed", 50) or 50)
        dxy = float(meta.get("dxy_change_5d", 0.0) or 0.0)
        silver = float(meta.get("silver_change_5d", 0.0) or 0.0)
        yld = float(meta.get("yield_change_5d", 0.0) or 0.0)
        fg_score = max(-60.0, min(60.0, (50 - fg) * 1.2))
        dxy_score = max(-60.0, min(60.0, -dxy * 25))
        silver_score = max(-40.0, min(40.0, silver * 15))
        yield_score = max(-40.0, min(40.0, -yld * 20))
        macro_score = max(-100.0, min(100.0,
            0.35 * fg_score + 0.45 * dxy_score + 0.1 * silver_score + 0.1 * yield_score))
        engines.append({
            "key": "news", "name": "الأخبار + الذكاء الاصطناعي",
            "score": round(news_score, 1), "weight": weights["news"],
            "stance": _stance(news_score), "reasons": [sent.get("reason", "-")],
        })
        engines.append({
            "key": "macro", "name": f"الماكرو (F&G {fg} | DXY {dxy:+.2f}%)",
            "score": round(macro_score, 1), "weight": weights["macro"],
            "stance": _stance(macro_score),
            "reasons": [f"F&G {fg} | DXY {dxy:+.2f}% | فضة {silver:+.2f}% | عوائد {yld:+.2f}%"],
        })

    total = max(-100.0, min(100.0, sum(e["score"] * e["weight"] for e in engines)))
    bull_w = sum(e["weight"] for e in engines if e["score"] >= 20)
    bear_w = sum(e["weight"] for e in engines if e["score"] <= -20)
    min_s = min(e["score"] for e in engines)
    max_s = max(e["score"] for e in engines)

    live_price = meta.get("live_price")
    session_q = float(meta.get("session_quality", 1.0))
    decision = "wait"
    reject = ""

    if not live_price:
        reject = "لا يوجد سعر لحظي موثوق"
    elif total >= THRESHOLD and bull_w >= 0.55 and min_s > -60:
        decision = "buy"
    elif total <= -THRESHOLD and bear_w >= 0.55 and max_s < 60:
        decision = "sell"
    else:
        reject = "لم يتحقق إجماع أولي (العتبة 25 + اتفاق 55%)"

    # --- Plan (needed for scoring) ---
    plan = None
    if decision != "wait" and live_price:
        ref = tf_res.get("1h") or tf_res.get("4h") or tf_res.get("1d")
        atr = 0.0
        try:
            atr = float(ref["latest"].get("ATR", 0) or 0)
        except Exception:
            atr = 0.0
        if atr <= 0:
            atr = float(live_price) * 0.003
        entry = float(live_price)
        sl_dist = 1.5 * atr
        if decision == "buy":
            sl = entry - sl_dist
            tp1 = entry + 2 * sl_dist
            tp2 = entry + 3 * sl_dist
        else:
            sl = entry + sl_dist
            tp1 = entry - 2 * sl_dist
            tp2 = entry - 3 * sl_dist
        eff_risk = risk_pct * (1.5 if 65 <= 100 else 1.0)
        risk_amount = balance * eff_risk / 100
        leverage = "1:50" if risk_pct <= 1.5 else "1:20"
        plan = {
            "entry": round(entry, decimals), "stop_loss": round(sl, decimals),
            "take_profit_1": round(tp1, decimals), "take_profit_2": round(tp2, decimals),
            "atr": round(atr, decimals), "risk_amount": round(risk_amount, 2),
            "effective_risk_pct": round(eff_risk, 2), "leverage": leverage,
        }

    # --- Strict 100-point validation ---
    validation_score = 0.0
    validation_label = "لا توجد إشارة معتمدة ⚪"
    validation_breakdown = []
    validation_reject = ""

    if decision != "wait" and plan:
        validation_score, validation_label, validation_breakdown = evaluate_signal(
            data, meta, tf_res, smc, ml_result, sent, plan, decision, risk_pct
        )
        if validation_score < MIN_VALIDATION_SCORE:
            validation_reject = f"تقييم صارم {validation_score:.0f}/100 < 70 — لا إشارة معتمدة"
            decision = "wait"
            plan = None
    else:
        validation_reject = reject

    # Compute effective confidence = validation_score (honest)
    confidence = validation_score

    return {
        "ok": True, "symbol": symbol, "kind": kind, "decimals": decimals,
        "decision": decision, "confidence": confidence,
        "validation_score": validation_score,
        "validation_label": validation_label,
        "validation_breakdown": validation_breakdown,
        "validation_reject": validation_reject,
        "total": round(total, 1),
        "bull_weight": round(bull_w, 2), "bear_weight": round(bear_w, 2),
        "engines": engines, "tf_results": tf_res, "smc": smc,
        "plan": plan, "reject": validation_reject or reject,
        "live_price": live_price, "meta": meta, "news": sent,
        "ml_result": ml_result,
    }
