# consensus_engine.py — محرك الإجماع بين 5 محركات
from technical_engine import analyze_timeframe
from ml_engine import train_and_predict
from news_engine import get_news_summary
from risk_engine import build_trade_plan

WEIGHTS = {"mtf": 0.25, "indicators": 0.25, "ml": 0.20, "news": 0.10, "macro": 0.20}
THRESHOLD = 25

def stance(score):
    if score >= 20:
        return "buy"
    if score <= -20:
        return "sell"
    return "wait"

def evaluate(data, meta, balance=10000, risk_pct=1.0):
    tf_res = {}
    for tf, df in data.items():
        if df is not None and not df.empty and len(df) >= 50:
            r = analyze_timeframe(df)
            if r:
                tf_res[tf] = r
    if not tf_res:
        return {"ok": False, "error": "بيانات غير كافية للتحليل"}

    tf_w = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
    mtf = 0.0
    tf_lines = []
    for tf, w in tf_w.items():
        if tf in tf_res:
            s = tf_res[tf]["score"]
            mtf += s * w
            tf_lines.append(f"{tf}: {s:+.0f} | {tf_res[tf]['regime']['trend']} | ADX {tf_res[tf]['regime']['adx']:.1f}")
    mtf = max(-100.0, min(100.0, mtf))

    votes = (tf_res.get("4h", {}).get("votes") or []) + (tf_res.get("1h", {}).get("votes") or [])
    bull = sum(1 for v in votes if v["vote"] > 0)
    bear = sum(1 for v in votes if v["vote"] < 0)
    neutral = len(votes) - bull - bear
    ind_score = 0.0 if not votes else max(-100.0, min(100.0, (bull - bear) / len(votes) * 100))

    ml_score = 0.0
    ml_reason = "غير متاح"
    if "1d" in data and not data["1d"].empty:
        ml = train_and_predict(data["1d"])
        if ml:
            ml_score = max(-100.0, min(100.0, (ml["prob_up"] - 0.5) * 200))
            ml_reason = f"احتمالية الصعود {ml['prob_up']*100:.1f}% | دقة {ml['accuracy']*100:.1f}%"

    sent = get_news_summary()
    news_score = max(-100.0, min(100.0, sent["avg"] * 100))

    fg = int(meta.get("fear_greed", 50) or 50)
    dxy = float(meta.get("dxy_change_5d", 0.0) or 0.0)
    fg_score = max(-60.0, min(60.0, (50 - fg) * 1.2))
    dxy_score = max(-60.0, min(60.0, -dxy * 25))
    macro_score = max(-100.0, min(100.0, 0.4 * fg_score + 0.6 * dxy_score))

    engines = [
        {"key": "mtf", "name": "الاتجاه متعدد الأطر", "score": round(mtf, 1), "weight": WEIGHTS["mtf"],
         "stance": stance(mtf), "reasons": tf_lines},
        {"key": "indicators", "name": f"لوحة المؤشرات ({bull}↑/{bear}↓/{neutral}•)", "score": round(ind_score, 1),
         "weight": WEIGHTS["indicators"], "stance": stance(ind_score),
         "reasons": [f"{v['name']}: {v['reason']}" for v in votes if v["vote"] != 0][:10]},
        {"key": "ml", "name": "التعلم الآلي Ensemble", "score": round(ml_score, 1), "weight": WEIGHTS["ml"],
         "stance": stance(ml_score), "reasons": [ml_reason]},
        {"key": "news", "name": "أخبار + ذكاء اصطناعي", "score": round(news_score, 1), "weight": WEIGHTS["news"],
         "stance": stance(news_score), "reasons": [sent.get("reason", "-")]},
        {"key": "macro", "name": "ماكرو (خوف/طمع + DXY)", "score": round(macro_score, 1), "weight": WEIGHTS["macro"],
         "stance": stance(macro_score),
         "reasons": [f"خوف/طمع {fg} (عكسي للذهب) | DXY 5 أيام {dxy:+.2f}%"]},
    ]

    total = max(-100.0, min(100.0, sum(e["score"] * e["weight"] for e in engines)))
    bull_w = sum(e["weight"] for e in engines if e["score"] >= 20)
    bear_w = sum(e["weight"] for e in engines if e["score"] <= -20)
    min_s = min(e["score"] for e in engines)
    max_s = max(e["score"] for e in engines)

    live_price = meta.get("live_price")
    decision = "wait"
    confidence = 0.0
    reject = ""

    if not live_price:
        reject = "لا يوجد سعر لحظي موثوق"
    elif total >= THRESHOLD and bull_w >= 0.55 and min_s > -60:
        decision = "buy"
    elif total <= -THRESHOLD and bear_w >= 0.55 and max_s < 60:
        decision = "sell"
    else:
        reject = "لم يتحقق إجماع كافٍ بين المحركات"

    if decision != "wait":
        base = min(100.0, 50 + abs(total) * 0.5)
        agreement = bull_w if decision == "buy" else bear_w
        confidence = round(min(100.0, base * (0.75 + 0.25 * agreement)), 0)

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
        plan = build_trade_plan(float(live_price), atr, decision, confidence, balance, risk_pct)

    if decision == "wait":
        reasons = [f"{e['name']}: {e['score']:+.0f}" for e in engines]
    else:
        reasons = [f"{e['name']}: {e['score']:+.0f}" for e in engines
                   if (decision == "buy" and e["score"] >= 20) or (decision == "sell" and e["score"] <= -20)]

    return {
        "ok": True,
        "decision": decision,
        "confidence": confidence,
        "total": round(total, 1),
        "bull_weight": round(bull_w, 2),
        "bear_weight": round(bear_w, 2),
        "engines": engines,
        "indicator_votes": votes,
        "indicator_summary": {"bull": bull, "bear": bear, "neutral": neutral, "total": len(votes)},
        "tf_results": tf_res,
        "mtf_lines": tf_lines,
        "plan": plan,
        "reasons": reasons,
        "reject": reject,
        "live_price": live_price,
        "meta": meta,
        "news": sent,
    }

def format_scan_message(res):
    if not res.get("ok"):
        return f"❌ {res.get('error', 'خطأ')}"
    d = res["decision"]
    title = {"buy": "🟢 إشارة شراء", "sell": "🔴 إشارة بيع", "wait": "⚪ انتظار"}[d]
    m = res["meta"]
    lp = res.get("live_price")
    lp_str = f"{lp:.2f}" if lp else "غير متوفر"
    lines = [
        title,
        "━━━━━━━━━━━━━━━━",
        f"💵 السعر اللحظي: {lp_str} USD/oz",
        f"🕐 {m.get('live_time', '-')} ({m.get('source', '-')})",
        f"📊 النتيجة: {res['total']:+.0f}/100",
        f"🤝 الاتفاق: شراء {res['bull_weight']*100:.0f}% | بيع {res['bear_weight']*100:.0f}%",
    ]
    if d != "wait":
        lines.append(f"📈 الثقة: {res['confidence']:.0f}%")
    lines.append("")
    lines.append("*المحركات:*")
    for e in res["engines"]:
        st_txt = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[e["stance"]]
        lines.append(f"• {e['name']}: {e['score']:+.0f} ({st_txt})")
    s = res["indicator_summary"]
    if s["total"]:
        lines.append(f"• تصويت المؤشرات: {s['bull']} صاعد / {s['bear']} هابط / {s['neutral']} محايد")
    lines.append("")
    lines.append("*الأطر:*")
    for l in res["mtf_lines"]:
        lines.append(f"• {l}")
    if res.get("plan"):
        p = res["plan"]
        lines += [
            "━━━━━━━━━━━━━━━━",
            f"💵 الدخول: {p['entry']:.2f}",
            f"🛑 وقف الخسارة: {p['stop_loss']:.2f}",
            f"🎯 الهدف 1: {p['take_profit_1']:.2f}",
            f"🎯 الهدف 2: {p['take_profit_2']:.2f}",
            f"⚡ الرافعة: {p['leverage']}",
            f"📦 حجم المركز: {p['position_units']:.3f} أونصة",
        ]
    else:
        lines.append("")
        lines.append(f"⏳ السبب: {res.get('reject', 'انتظار')}")
    lines += ["━━━━━━━━━━━━━━━━", "⚠️ تحليل آلي — ليست نصيحة مالية"]
    return "\n".join(lines)
