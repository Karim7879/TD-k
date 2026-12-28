# app.py — TD-K
# نظام تحليل الذهب (XAU/USD)
# ⚠️ إخلاء مسؤولية: أداة تحليل آلية، ليست نصيحة مالية، والمستخدم يتحمل كامل المسؤولية.

import streamlit as st
from data_engine import get_all_timeframes
from technical_engine import analyze_timeframe
from sentiment_engine import get_sentiment
from ml_engine import train_and_predict
from risk_engine import build_trade_plan

st.set_page_config(page_title="TD-K | محلل الذهب", layout="wide", page_icon="🥇")

# ============ شاشة الموافقة الإلزامية على سياسة الاستخدام ============
DISCLAIMER_TEXT = """
## ⚠️ سياسة الاستخدام وإخلاء المسؤولية

قبل استخدام تطبيق **TD-K**، يجب قراءة الشروط التالية والموافقة عليها:

**1. طبيعة التطبيق**
TD-K هو أداة تحليلية تعليمية/مساعدة تعتمد على الخوارزميات والمؤشرات الفنية المتقدمة، وتحليل مشاعر الأخبار، ونماذج التعلم الآلي، وإدارة المخاطر (نسبة كيلي الجزئية و ATR).

**2. لا يوجد ضمان للنجاح**
جميع النتائج والإشارات وخطط الصفقات (سعر الدخول، وقف الخسارة، الأهداف، الرافعة المالية، حجم المركز) هي نتائج تقديرية آلية بناءً على التحليل الإحصائي والبيانات المتاحة، **ولا تضمن النجاح أو الربح مطلقًا**. الأسواق المالية متغيرة وعالية المخاطر، وقد تخسر رأس مالك بالكامل.

**3. إخلاء المسؤولية**
مطورو TD-K **لا يتحملون أي مسؤولية قانونية أو مالية** عن أي خسائر مباشرة أو غير مباشرة أو تبعية ناتجة عن استخدام التطبيق أو الاعتماد على نتائجه. المستخدم وحده يتحمل كامل المسؤولية عن قراراته المالية.

**4. ليست نصيحة مالية**
محتوى التطبيق ليس نصيحة استثمارية أو مالية أو توصية بشراء/بيع الذهب أو أي أصل آخر، ولا يعد بديلاً عن استشارة مستشار مالي مرخص.

**5. الموافقة**
باستخدامك TD-K فإنك تقر وتوافق على أنك قرأت هذه السياسة وفهمتها وقبلتها بالكامل، وأنك تستخدم التطبيق على مسؤوليتك الشخصية.

**6. البيانات**
البيانات مصدرها واجهات عامة وقد تتأخر أو تنقطع أو تكون غير دقيقة، ولا نضمن دقتها أو استمراريتها.
"""

if "accepted_policy" not in st.session_state:
    st.session_state.accepted_policy = False

if not st.session_state.accepted_policy:
    st.title("🥇 TD-K | محلل الذهب")
    st.markdown(DISCLAIMER_TEXT)
    st.divider()
    agree = st.checkbox("أقر بأنني قرأت سياسة الاستخدام وإخلاء المسؤولية وأوافق عليها بالكامل.")
    if st.button("✅ موافق — ابدأ التحليل", disabled=not agree, type="primary"):
        st.session_state.accepted_policy = True
        st.rerun()
    st.caption("© TD-K — جميع الحقوق محفوظة.")
    st.stop()

# ============ بداية التطبيق الفعلي ============
st.title("🥇 TD-K | منظومة تحليل الذهب المتكاملة")

with st.spinner("جلب البيانات متعددة الأطر..."):
    data = get_all_timeframes()

tf_results = {}
for tf, df in data.items():
    if not df.empty and len(df) >= 50:
        tf_results[tf] = analyze_timeframe(df)

if not tf_results:
    st.error("لا توجد بيانات كافية. تحقق من الاتصال.")
    st.stop()

st.subheader("1️⃣ محرك الاتجاه متعدد الأطر")
weights = {"1d": 0.4, "4h": 0.3, "1h": 0.2, "15m": 0.1}
mtf_score = 0
for tf, w in weights.items():
    if tf in tf_results:
        s = tf_results[tf]["score"]
        mtf_score += s * w
        regime = tf_results[tf]["regime"]
        st.write(f"**{tf}**: النتيجة {s:+.0f} | {regime['trend']} | {regime['volatility']} | ADX {regime['adx']:.1f}")

mtf_score = max(-100, min(100, mtf_score))

st.subheader("2️⃣ محرك المشاعر الإخبارية")
sent = get_sentiment()
sent_score = sent["score"] * 100
st.write(f"درجة المشاعر: **{sent_score:+.0f}**")
st.caption(sent["reason"])
with st.expander("عرض العناوين المحللة"):
    for h in sent["headlines"][:10]:
        st.write(f"- {h}")

st.subheader("3️⃣ محرك التعلم الآلي (XGBoost)")
ml_score = 0
if "1d" in data and not data["1d"].empty:
    with st.spinner("تدريب النموذج..."):
        ml = train_and_predict(data["1d"])
    if ml:
        ml_score = (ml["prob_up"] - 0.5) * 200
        st.write(f"احتمالية الصعود: **{ml['prob_up']*100:.1f}%** | دقة النموذج: {ml['accuracy']*100:.1f}%")
    else:
        st.info("بيانات غير كافية لتدريب النموذج.")
else:
    st.info("محرك ML غير متاح حاليًا.")

st.subheader("🎯 القرار النهائي (Confluence)")
final_score = 0.4 * mtf_score + 0.3 * sent_score + 0.3 * ml_score
st.progress(min(100, max(0, (final_score + 100) / 2)))
st.write(f"**النتيجة المركبة: {final_score:+.0f} / 100**")

if final_score >= 25:
    direction = "buy"
    confidence = min(100, 50 + final_score * 0.5)
    st.success(f"**إشارة: شراء** — الثقة: {confidence:.0f}%")
elif final_score <= -25:
    direction = "sell"
    confidence = min(100, 50 + abs(final_score) * 0.5)
    st.error(f"**إشارة: بيع** — الثقة: {confidence:.0f}%")
else:
    direction = None
    st.info("لا توجد إشارة واضحة. يُفضل الانتظار.")

if direction:
    latest = tf_results["1h"]["latest"] if "1h" in tf_results else tf_results["1d"]["latest"]
    entry = float(latest["Close"])
    atr = float(latest["ATR"])
    plan = build_trade_plan(entry, atr, direction, confidence)
    st.subheader("📋 خطة الصفقة المقترحة")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("الدخول", f"{plan['entry']:.2f}")
    c2.metric("وقف الخسارة", f"{plan['stop_loss']:.2f}")
    c3.metric("الهدف 1 (1:2)", f"{plan['take_profit_1']:.2f}")
    c4.metric("الهدف 2 (1:3)", f"{plan['take_profit_2']:.2f}")
    c5.metric("الرافعة", plan["leverage"])
    st.caption(
        f"حجم المركز المقترح: {plan['position_units']:.2f} أونصة | "
        f"المخاطرة: ${plan['risk_amount']:.0f} ({plan['effective_risk_pct']:.1f}%) | "
        f"كيلي الجزئي: {plan['kelly_fraction']*100:.1f}%"
    )

st.caption("⚠️ هذه المنظومة أداة تحليل آلية وليست نصيحة مالية. إدارة المخاطر مسؤوليتك.")
