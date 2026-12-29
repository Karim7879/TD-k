# scoring_engine.py — Strict Signal Validation Engine (100-point system)
"""
NOT a "confidence score" — transparent 100-point validation across 10 dimensions.
Signals only pass at 70+.

Points:
1. Trend (15)         - multi-timeframe directional agreement
2. Structure (15)     - BOS/CHoCH/support-resistance alignment
3. Smart Money (10)   - Order Blocks, FVG, Sweeps
4. Indicators (10)    - RSI/MACD/Stoch/ADX votes
5. MTF (10)           - coherence across 1d/4h/1h/15m
6. Fundamental (10)   - DXY, yields, F&G (gold only)
7. News (10)          - sentiment + high-impact detection
8. AI/ML (10)         - ensemble agreement
9. Data Quality (5)   - live price + fresh candles
10. Risk (5)          - R:R, risk_pct
"""

def classify(score):
    if score >= 90:
        return "توافق مرتفع جداً", "🟢🟢"
    if score >= 80:
        return "توافق مرتفع", "🟢"
    if score >= 70:
        return "توافق متوسط", "🟡"
    return "لا توجد إشارة معتمدة", "⚪"

def _f(x, d=0.0):
    try:
        v = float(x)
        return v if v == v else d
    except Exception:
        return d

# ---------- 1. Trend (15) ----------
def _trend(tf_results, direction):
    weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
    sign = 1 if direction == "buy" else -1
    total_w = 0.0
    agree = 0.0
    details = []
    for tf, w in weights.items():
        r = tf_results.get(tf)
        if not r:
            continue
        total_w += w
        s = _f(r.get("score", 0))
        if s * sign > 0:
            agree += w * min(1.0, abs(s) / 50.0)
            details.append(f"✅ {tf}: {s:+.0f}")
        else:
            details.append(f"❌ {tf}: {s:+.0f} (ضد)")
    if total_w == 0:
        return 0.0, ["لا أطر متاحة"]
    return round(15.0 * (agree / total_w), 1), details[:4]

# ---------- 2. Structure (15) ----------
def _structure(smc, direction):
    if not smc:
        return 0.0, ["لا تحليل بنية"]
    score = 0.0
    details = []
    if smc.get("bos") == direction:
        score += 6
        details.append(f"✅ BOS {direction}")
    elif smc.get("bos"):
        details.append(f"❌ BOS معاكس ({smc['bos']})")
    if smc.get("choch") == direction:
        score += 6
        details.append(f"✅ CHoCH {direction}")
    elif smc.get("choch"):
        details.append(f"❌ CHoCH معاكس ({smc['choch']})")
    reasons = smc.get("reasons") or []
    sign = 1 if direction == "buy" else -1
    aligned = 0
    for r in reasons:
        if sign > 0 and "🟢" in r:
            aligned += 1
        elif sign < 0 and "🔴" in r:
            aligned += 1
    if aligned >= 1:
        pts = min(3, aligned * 1.5)
        score += pts
        details.append(f"✅ {aligned} إشارة بنية متوافقة")
    return round(min(15.0, score), 1), details[:4]

# ---------- 3. SMC (10) ----------
def _smc_score(smc, direction):
    if not smc:
        return 0.0, ["لا SMC"]
    sign = 1 if direction == "buy" else -1
    s = _f(smc.get("score", 0))
    if s * sign >= 20:
        pts = min(10.0, abs(s) / 10.0)
        return round(pts, 1), [f"✅ SMC إجمالي {s:+.0f}"]
    if s * sign > 0:
        pts = min(5.0, abs(s) / 10.0)
        return round(pts, 1), [f"⚠️ SMC ضعيف {s:+.0f}"]
    return 0.0, [f"❌ SMC معاكس {s:+.0f}"]

# ---------- 4. Indicators (10) ----------
def _indicators(tf_results, direction):
    votes = (tf_results.get("4h", {}).get("votes") or []) + (tf_results.get("1h", {}).get("votes") or [])
    if not votes:
        return 0.0, ["لا تصويت مؤشرات"]
    sign = 1 if direction == "buy" else -1
    aligned = sum(1 for v in votes if _f(v.get("vote", 0)) * sign > 0)
    opposed = sum(1 for v in votes if _f(v.get("vote", 0)) * sign < 0)
    total = len(votes)
    score = round(10.0 * aligned / total, 1)
    details = [f"✅ {aligned}/{total} مؤشر متوافق"]
    if opposed:
        details.append(f"⚠️ {opposed} معارض")
    return score, details

# ---------- 5. MTF (10) ----------
def _mtf(tf_results, direction):
    tfs = ["1d", "4h", "1h", "15m"]
    available = [t for t in tfs if tf_results.get(t)]
    if not available:
        return 0.0, ["لا أطر"]
    sign = 1 if direction == "buy" else -1
    aligned = sum(1 for t in available if _f(tf_results[t].get("score", 0)) * sign > 20)
    opposed = sum(1 for t in available if _f(tf_results[t].get("score", 0)) * sign < -20)
    base = (aligned / len(available)) * 10.0
    penalty = opposed * 2.0
    score = round(max(0.0, base - penalty), 1)
    details = [f"✅ {aligned}/{len(available)} إطار متوافق"]
    if opposed:
        details.append(f"❌ {opposed} ضد الاتجاه")
    return score, details

# ---------- 6. Fundamental (10) ----------
def _fundamental(meta, direction):
    if meta.get("kind", "gold") != "gold":
        return 5.0, ["ℹ️ تحليل أساسي محدود للفوركس"]
    sign = 1 if direction == "buy" else -1
    dxy = _f(meta.get("dxy_change_5d", 0))
    yld = _f(meta.get("yield_change_5d", 0))
    fg = int(_f(meta.get("fear_greed", 50)))
    score = 0.0
    details = []
    dxy_s = -dxy * 25.0
    if dxy_s * sign > 0:
        score += min(4.0, abs(dxy_s) / 10.0)
        details.append(f"✅ DXY {dxy:+.2f}% يدعم")
    else:
        details.append(f"⚠️ DXY {dxy:+.2f}% يعاكس")
    yld_s = -yld * 20.0
    if yld_s * sign > 0:
        score += min(3.0, abs(yld_s) / 10.0)
        details.append(f"✅ عوائد {yld:+.2f}% تدعم")
    else:
        details.append(f"⚠️ عوائد {yld:+.2f}% تعاكس")
    fg_s = (50 - fg) * 1.2
    if fg_s * sign > 0:
        score += min(3.0, abs(fg_s) / 20.0)
        details.append(f"✅ خوف/طمع {fg} يدعم")
    else:
        details.append(f"⚠️ خوف/طمع {fg} يعاكس")
    return round(min(10.0, score), 1), details

# ---------- 7. News (10) ----------
def _news(news, direction):
    if not news:
        return 0.0, ["لا تحليل أخبار"]
    avg = _f(news.get("avg", 0.0))
    sign = 1 if direction == "buy" else -1
    # فحص الأخبار عالية التأثير أولاً
    all_items = (news.get("bullish") or []) + (news.get("bearish") or [])
    critical = sum(1 for n in all_items if "🔥" in (n.get("importance") or ""))
    high = sum(1 for n in all_items if "⚠️" in (n.get("importance") or ""))
    if critical >= 1:
        return 0.0, [f"❌ {critical} خبر حرج — لا إشارة معتمدة"]
    if high >= 2:
        return 0.0, [f"❌ {high} أخبار مهمة — لا إشارة معتمدة"]
    if avg * sign <= 0:
        return 0.0, [f"⚠️ مشاعر {avg:+.2f} تعاكس الاتجاه"]
    score = min(10.0, abs(avg) * 100.0 / 10.0)
    details = [f"✅ مشاعر {avg:+.2f} متوافقة"]
    if high == 1:
        score *= 0.7
        details.append(f"⚠️ خبر مهم واحد — تخفيض 30%")
    return round(score, 1), details

# ---------- 8. AI/ML (10) ----------
def _ml(ml_result, direction):
    if not ml_result:
        return 0.0, ["لا نتيجة ML"]
    sign = 1 if direction == "buy" else -1
    prob_up = _f(ml_result.get("prob_up", 0.5), 0.5)
    bias = (prob_up - 0.5) * 200.0
    if bias * sign > 0:
        score = min(10.0, abs(bias) / 10.0)
        return round(score, 1), [f"✅ ML {bias:+.0f} (احتمال {prob_up*100:.0f}%)"]
    return 0.0, [f"❌ ML {bias:+.0f} ضد (احتمال {prob_up*100:.0f}%)"]

# ---------- 9. Data Quality (5) ----------
def _data_quality(data, meta):
    score = 0.0
    details = []
    if meta.get("live_price"):
        score += 2.0
        details.append("✅ سعر لحظي متاح")
    else:
        details.append("❌ لا سعر لحظي")
    df_1h = data.get("1h")
    if df_1h is not None and len(df_1h) >= 200:
        score += 1.5
        details.append(f"✅ 1h: {len(df_1h)} شمعة")
    elif df_1h is not None and len(df_1h) >= 50:
        score += 0.75
        details.append(f"⚠️ 1h: {len(df_1h)} شمعة")
    else:
        details.append("❌ 1h: بيانات قليلة")
    try:
        from datetime import datetime
        last_idx = df_1h.index[-1]
        if hasattr(last_idx, "to_pydatetime"):
            last_idx = last_idx.to_pydatetime()
        age_min = (datetime.now() - last_idx.replace(tzinfo=None)).total_seconds() / 60.0
        if age_min < 180:
            score += 1.5
            details.append(f"✅ حداثة {age_min:.0f}د")
        elif age_min < 720:
            score += 0.75
            details.append(f"⚠️ حداثة {age_min:.0f}د")
        else:
            details.append(f"❌ قديمة {age_min:.0f}د")
    except Exception:
        details.append("⚠️ تعذر فحص الحداثة")
    return round(min(5.0, score), 1), details

# ---------- 10. Risk (5) ----------
def _risk(plan, risk_pct):
    if not plan:
        return 0.0, ["لا خطة صفقة"]
    score = 5.0
    details = []
    if risk_pct <= 1.0:
        details.append(f"✅ مخاطرة {risk_pct:.1f}%")
    elif risk_pct <= 2.0:
        details.append(f"⚠️ مخاطرة {risk_pct:.1f}%")
        score -= 2.0
    else:
        details.append(f"❌ مخاطرة {risk_pct:.1f}%")
        score -= 4.0
    try:
        entry = _f(plan.get("entry"))
        sl = _f(plan.get("stop_loss"))
        tp2 = _f(plan.get("take_profit_2"))
        risk = abs(entry - sl)
        reward = abs(tp2 - entry)
        if risk > 0:
            rr = reward / risk
            if rr >= 2.0:
                details.append(f"✅ R:R {rr:.1f}")
            else:
                details.append(f"⚠️ R:R {rr:.1f}")
                score -= 1.0
    except Exception:
        pass
    return round(max(0.0, min(5.0, score)), 1), details

# ---------- التقييم الكامل ----------
def evaluate_signal(data, meta, tf_results, smc, ml_result, news, plan, direction, risk_pct=1.0):
    """
    Returns: (total_score, label, components_list)
    components_list: list of {component, score, max, details}
    """
    if direction not in ("buy", "sell"):
        return 0.0, "لا توجد إشارة معتمدة ⚪", [{
            "component": "القرار", "score": 0, "max": 100,
            "details": ["انتظار — لا اتجاه محدد"],
        }]

    # فحص جودة البيانات أولاً (رفض قاطع)
    dq_score, dq_details = _data_quality(data, meta)
    if dq_score < 3.0:
        return 0.0, "لا توجد إشارة معتمدة ⚪", [{
            "component": "جودة البيانات", "score": dq_score, "max": 5,
            "details": dq_details + ["❌ جودة < 3/5 — رفض الإشارة"],
        }]

    # فحص الأخبار الحرجة (رفض قاطع)
    news_score, news_details = _news(news, direction)
    if any("لا إشارة معتمدة" in d for d in news_details):
        return 0.0, "لا توجد إشارة معتمدة ⚪", [{
            "component": "الأخبار عالية التأثير", "score": 0, "max": 10,
            "details": news_details,
        }]

    # باقي المكونات
    tr_s, tr_d = _trend(tf_results, direction)
    st_s, st_d = _structure(smc, direction)
    smc_s, smc_d = _smc_score(smc, direction)
    ind_s, ind_d = _indicators(tf_results, direction)
    mtf_s, mtf_d = _mtf(tf_results, direction)
    fund_s, fund_d = _fundamental(meta, direction)
    ml_s, ml_d = _ml(ml_result, direction)
    risk_s, risk_d = _risk(plan, risk_pct)

    components = [
        {"component": "الاتجاه الفني", "score": tr_s, "max": 15, "details": tr_d},
        {"component": "البنية السوقية", "score": st_s, "max": 15, "details": st_d},
        {"component": "Smart Money", "score": smc_s, "max": 10, "details": smc_d},
        {"component": "المؤشرات", "score": ind_s, "max": 10, "details": ind_d},
        {"component": "توافق الأطر الزمنية", "score": mtf_s, "max": 10, "details": mtf_d},
        {"component": "التحليل الأساسي", "score": fund_s, "max": 10, "details": fund_d},
        {"component": "الأخبار", "score": news_score, "max": 10, "details": news_details},
        {"component": "الذكاء الاصطناعي", "score": ml_s, "max": 10, "details": ml_d},
        {"component": "جودة البيانات", "score": dq_score, "max": 5, "details": dq_details},
        {"component": "إدارة المخاطر", "score": risk_s, "max": 5, "details": risk_d},
    ]

    total = round(sum(c["score"] for c in components), 1)
    label, emoji = classify(total)
    return total, f"{label} {emoji}", components

def format_breakdown(components, total, label):
    lines = [f"📊 *التقييم الصارم: {total:.0f}/100 — {label}*", "━━━━━━━━━━━━━━━━"]
    for c in components:
        lines.append(f"• *{c['component']}*: {c['score']:.1f}/{c['max']}")
        for d in c["details"][:2]:
            lines.append(f"   {d}")
    lines.append("━━━━━━━━━━━━━━━━")
    lines.append("ℹ️ هذا تقييم جودة تحليل — ليس احتمال ربح")
    return "\n".join(lines)
