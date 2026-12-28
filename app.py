
# app.py — TD-K | Gold Analysis System (Final)
import streamlit as st
from datetime import datetime
from data_engine import get_all_timeframes
from technical_engine import analyze_timeframe
from sentiment_engine import get_sentiment
from ml_engine import train_and_predict
from risk_engine import build_trade_plan
from config import DEFAULT_BALANCE, DEFAULT_RISK_PCT, SIGNAL_THRESHOLD
from notifier import send_telegram_message, build_signal_message, can_send_signal, mark_sent

st.set_page_config(page_title="TD-K | محلل الذهب", layout="wide", page_icon="🥇")

DISCLAIMER = """
## ⚠️ سياسة الاستخدام وإخلاء المسؤولية
قبل استخدام تطبيق **TD-K**، يجب قراءة الشروط التالية والموافقة عليها:

**1. طبيعة التطبيق**: أداة تحليلية تعليمية/مساعدة تعتمد على المؤشرات الفنية ومشاعر الأخبار ونماذج التعلم الآلي وإدارة المخاطر.

**2. لا يوجد ضمان للنجاح**: جميع النتائج والإشارات وخطط الصفقات تقديرية آلية، **ولا تضمن النجاح أو الربح مطلقًا**. الأسواق عالية المخاطر وقد تخسر رأس مالك بالكامل.

**3. إخلاء المسؤولية**: مطورو TD-K **لا يتحملون أي مسؤولية قانونية أو مالية** عن أي خسائر مباشرة أو غير مباشرة ناتجة عن استخدام التطبيق.

**4. ليست نصيحة مالية**: محتوى التطبيق ليس نصيحة استثمارية، ولا يعد بديلاً عن مستشار مالي مرخص.

**5. الموافقة**: باستخدامك TD-K فإنك تقر أنك قرأت هذه السياسة وفهمتها وقبلتها بالكامل.
"""

if "accepted" not in st.session_state:
    st.session_state.accepted = False

if not st.session_state.accepted:
    st.title("🥇 TD-K | محلل الذهب")
    st.markdown(DISCLAIMER)
    st.divider()
    agree = st.checkbox("أقر بأنني قرأت سياسة الاستخدام وأوافق عليها بالكامل.")
    if st.button("✅ موافق — ابدأ التحليل", disabled=not agree, type="primary"):
        st.session_state.accepted = True
        st.rerun()
    st.caption("© TD-K — جميع الحقوق محفوظة.")
    st.stop()

st.sidebar.header("⚙️ إعدادات الحساب")
balance = st.sidebar.number_input("رصيد الحساب ($)", min_value=100, max_value=1_000_000, value=DEFAULT_BALANCE, step=500)
risk_pct = st.sidebar.slider("نسبة المخاطرة لكل صفقة (%)", min_value=0.1, max_value=5.0, value=DEFAULT_RISK_PCT, step=0.1)
auto_alert = st.sidebar.checkbox("🤖 إرسال الإشعارات تلقائيًا عند ظهور إشارة", value=True)

st.sidebar.divider()
st.sidebar.caption("⚠️ أداة تحليل آلية — ليست نصيحة مالية")
if st.sidebar.button("🔄 تحديث الآن"):
    st.cache_data.clear()
    st.rerun()

st.title("🥇 TD-K | منظومة تحليل الذهب المتكاملة")

with st.spinner("جلب البيانات متعددة الأطر..."):
    data, fear_greed = get_all_timeframes()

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
        r = tf_results[tf]["regime"]
        st.write(f"**{tf}**: {s:+.0f} | {r['trend']} | {r['volatility']} | ADX {r['adx']:.1f}")
mtf_score = max(-100, min(100, mtf_score))

st.subheader("2️⃣ محرك المشاعر الإخبارية ومؤشر الخوف/الطمع")
sent = get_sentiment()
sent_score = sent["score"] * 100
fg_score = (fear_greed - 50) * 2
combined_sentiment = 0.6 * sent_score + 0.4 * fg_score
st.write(f"درجة مشاعر الأخبار: **{sent_score:+.0f}** | مؤشر الخوف والطمع: **{fear_greed}** | المشاعر المركبة: **{combined_sentiment:+.0f}**")
st.caption(sent["reason"])
with st.expander("عرض العناوين المحللة"):
    for h in sent["headlines"][:10]:
        st.write(f"- {h}")

st.subheader("3️⃣ محرك التعلم الآلي المتقدم (Ensemble)")
ml_score = 0
if "1d" in data and not data["1d"].empty:
    with st.spinner("تدريب النموذج..."):
        ml = train_and_predict(data["1d"])
    if ml:
        ml_score = (ml["prob_up"] - 0.5) * 200
        st.write(f"احتمالية الصعود: **{ml['prob_up']*100:.1f}%** | الدقة: {ml['accuracy']*100:.1f}% | الميزات: {ml['n_features']}")
    else:
        st.info("بيانات غير كافية لتدريب النموذج.")

st.subheader("🎯 القرار النهائي (Confluence)")
final_score = 0.4 * mtf_score + 0.3 * combined_sentiment + 0.3 * ml_score
progress_value = float(min(1.0, max(0.0, (final_score + 100) / 200)))
st.progress(progress_value)
st.write(f"**النتيجة المركبة: {final_score:+.0f} / 100**")

direction = None
confidence = 0
if final_score >= SIGNAL_THRESHOLD:
    direction = "buy"
    confidence = min(100, 50 + final_score * 0.5)
    st.success(f"**إشارة: شراء** — الثقة: {confidence:.0f}%")
elif final_score <= -SIGNAL_THRESHOLD:
    direction = "sell"
    confidence = min(100, 50 + abs(final_score) * 0.5)
    st.error(f"**إشارة: بيع** — الثقة: {confidence:.0f}%")
else:
    st.info("لا توجد إشارة واضحة. يُفضل الانتظار.")

if direction:
    latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
    entry, atr = float(latest["Close"]), float(latest["ATR"])
    plan = build_trade_plan(entry, atr, direction, confidence, account_balance=balance, risk_pct=risk_pct)

    st.subheader("📋 خطة الصفقة المقترحة")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("الدخول", f"{plan['entry']:.2f}")
    c2.metric("وقف الخسارة", f"{plan['stop_loss']:.2f}")
    c3.metric("الهدف 1 (1:2)", f"{plan['take_profit_1']:.2f}")
    c4.metric("الهدف 2 (1:3)", f"{plan['take_profit_2']:.2f}")
    c5.metric("الرافعة", plan["leverage"])
    st.caption(f"حجم المركز: {plan['position_units']:.2f} أونصة | المخاطرة: ${plan['risk_amount']:.0f} ({plan['effective_risk_pct']:.1f}%) | كيلي: {plan['kelly_fraction']*100:.1f}%")

    reasons = tf_results.get("1h", tf_results.get("1d"))["reasons"]

    if auto_alert and can_send_signal(direction):
        msg = build_signal_message(
            direction, plan["entry"], plan["stop_loss"],
            plan["take_profit_1"], plan["take_profit_2"],
            confidence, plan["leverage"], final_score, reasons
        )
        ok, status = send_telegram_message(msg)
        if ok:
            mark_sent(direction)
            st.success("📤 تم إرسال الإشعار تلقائيًا إلى Telegram")
        else:
            st.warning(f"⚠️ فشل إرسال الإشعار: {status}")

    if st.button("📤 إرسال الإشعار إلى Telegram الآن"):
        msg = build_signal_message(
            direction, plan["entry"], plan["stop_loss"],
            plan["take_profit_1"], plan["take_profit_2"],
            confidence, plan["leverage"], final_score, reasons
        )
        ok, status = send_telegram_message(msg)
        if ok:
            st.success("✅ تم إرسال الإشعار!")
        else:
            st.warning(f"فشل: {status}")

st.caption("⚠️ أداة تحليل آلية — ليست نصيحة مالية. إدارة المخاطر مسؤوليتك.")
st.caption(f"آخر تحديث: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
