
import streamlit as st
import requests
from datetime import datetime
from data_engine import get_all_timeframes
from technical_engine import analyze_timeframe
from sentiment_engine import get_sentiment
from ml_engine import train_and_predict
from risk_engine import build_trade_plan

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

if "accepted" not in st.session_state: st.session_state.accepted = False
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

st.title("🥇 TD-K | منظومة تحليل الذهب المتكاملة")

BOT_TOKEN = "5813894886:AAH7LQZf_inydHBca1H7Yy7ZhCqxO-xgPFA"
CHAT_ID = "5005669088"

def send_telegram_message(text):
    if not CHAT_ID: return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(url, json={"chat_id": CHAT_ID, "text": text, "parse_mode": "Markdown"}, timeout=10)
        return r.status_code == 200
    except: return False

with st.spinner("جلب البيانات متعددة الأطر..."):
    data, fear_greed = get_all_timeframes()

tf_results = {}
for tf, df in data.items():
    if not df.empty and len(df) >= 50: tf_results[tf] = analyze_timeframe(df)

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
    for h in sent["headlines"][:10]: st.write(f"- {h}")

st.subheader("3️⃣ محرك التعلم الآلي المتقدم (Ensemble)")
ml_score = 0
if "1d" in data and not data["1d"].empty:
    with st.spinner("تدريب النموذج..."):
        ml = train_and_predict(data["1d"])
    if ml:
        ml_score = (ml["prob_up"] - 0.5) * 200
        st.write(f"احتمالية الصعود: **{ml['prob_up']*100:.1f}%** | الدقة: {ml['accuracy']*100:.1f}% | الميزات: {ml['n_features']}")
    else: st.info("بيانات غير كافية لتدريب النموذج.")

st.subheader("🎯 القرار النهائي (Confluence)")
final_score = 0.4 * mtf_score + 0.3 * combined_sentiment + 0.3 * ml_score

# ✅ إصلاح شريط التقدم: قيمة float بين 0.0 و 1.0
progress_value = float(min(1.0, max(0.0, (final_score + 100) / 200)))
st.progress(progress_value)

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
    latest = tf_results.get("1h", tf_results.get("1d"))["latest"]
    entry, atr = float(latest["Close"]), float(latest["ATR"])
    plan = build_trade_plan(entry, atr, direction, confidence)
    st.subheader("📋 خطة الصفقة المقترحة")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("الدخول", f"{plan['entry']:.2f}")
    c2.metric("وقف الخسارة", f"{plan['stop_loss']:.2f}")
    c3.metric("الهدف 1 (1:2)", f"{plan['take_profit_1']:.2f}")
    c4.metric("الهدف 2 (1:3)", f"{plan['take_profit_2']:.2f}")
    c5.metric("الرافعة", plan["leverage"])
    st.caption(f"حجم المركز: {plan['position_units']:.2f} أونصة | المخاطرة: ${plan['risk_amount']:.0f} | كيلي: {plan['kelly_fraction']*100:.1f}%")
    
    if st.button("📤 إرسال الإشارة إلى Telegram"):
        msg = f"🥇 *TD-K إشارة {direction.upper()}*\nالسعر: {plan['entry']:.2f}\nوقف: {plan['stop_loss']:.2f}\nهدف1: {plan['take_profit_1']:.2f}\nهدف2: {plan['take_profit_2']:.2f}\nالثقة: {confidence:.0f}%\nالرافعة: {plan['leverage']}"
        if send_telegram_message(msg): st.success("تم إرسال الإشعار!")
        else: st.warning("فشل الإرسال (تأكد من Chat ID).")

st.caption("⚠️ أداة تحليل آلية — ليست نصيحة مالية. إدارة المخاطر مسؤوليتك.")
