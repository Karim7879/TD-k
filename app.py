# app.py — TD-K | Live Consensus Dashboard
import streamlit as st
import pandas as pd
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from config import DEFAULT_BALANCE, DEFAULT_RISK_PCT

st.set_page_config(page_title="TD-K | محلل الذهب الحي", layout="wide", page_icon="🥇")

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

st.sidebar.header("⚙️ التحكم")
auto = st.sidebar.checkbox("🔄 تحديث تلقائي حي", value=True)
interval = st.sidebar.selectbox("كل كم ثانية؟", [30, 60, 120, 300], index=1)
balance = st.sidebar.number_input("رصيد الحساب ($)", 100, 1000000, DEFAULT_BALANCE, 500)
risk_pct = st.sidebar.slider("نسبة المخاطرة لكل صفقة (%)", 0.1, 5.0, DEFAULT_RISK_PCT, 0.1)

if auto:
    st_autorefresh(interval=interval * 1000, key="auto_refresh")

@st.cache_data(ttl=45, show_spinner=False)
def load_market():
    return get_all_timeframes()

st.title("🥇 TD-K | منظومة الإجماع الحي")
with st.spinner("جلب بيانات السوق الحية..."):
    data, meta = load_market()

if meta.get("live_price"):
    st.markdown(f"## 💵 XAU/USD: `{meta['live_price']:.2f}`")
    c1, c2, c3 = st.columns(3)
    c1.caption(f"🕐 وقت السعر اللحظي: {meta['live_time']}")
    c2.caption(f"📡 المصدر: {meta['source']}")
    c3.caption(f"🕯️ آخر شمعة 1h: {meta['last_candle_1h']} | خوف/طمع: {meta['fear_greed']} | DXY 5ي: {meta['dxy_change_5d']:+.2f}%")
else:
    st.error("تعذر جلب سعر لحظي موثوق حالياً. سيتم استخدام آخر شمعة متاحة.")

with st.spinner("تشغيل محرك الإجماع..."):
    res = evaluate(data, meta, balance, risk_pct)

if not res.get("ok"):
    st.error(res.get("error", "خطأ في التحليل"))
    st.stop()

d = res["decision"]
if d == "buy":
    st.success(f"## 🟢 قرار: شراء — الثقة {res['confidence']:.0f}%")
elif d == "sell":
    st.error(f"## 🔴 قرار: بيع — الثقة {res['confidence']:.0f}%")
else:
    st.info("## ⚪ قرار: انتظار")

st.progress(float(min(1.0, max(0.0, (res["total"] + 100) / 200))))
st.write(
    f"**النتيجة الإجمالية:** {res['total']:+.0f}/100 | "
    f"**وزن الاتفاق:** شراء {res['bull_weight']*100:.0f}% — بيع {res['bear_weight']*100:.0f}%"
)
if d == "wait":
    st.caption(f"⏳ {res.get('reject', '')}")

st.subheader("🤝 تصويت المحركات")
rows = []
for e in res["engines"]:
    rows.append({
        "المحرك": e["name"],
        "النتيجة": f"{e['score']:+.0f}",
        "الموقف": {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[e["stance"]],
        "الوزن": f"{int(e['weight']*100)}%",
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

with st.expander("📊 تفاصيل تصويت المؤشرات (إجماع فني 4h+1h)"):
    s = res["indicator_summary"]
    st.write(f"صاعد: **{s['bull']}** | هابط: **{s['bear']}** | محايد: **{s['neutral']}** (من أصل {s['total']})")
    if res["indicator_votes"]:
        vrows = [{
            "المؤشر": v["name"],
            "التصويت": "🟢 صاعد" if v["vote"] > 0 else ("🔴 هابط" if v["vote"] < 0 else "⚪ محايد"),
            "السبب": v["reason"],
        } for v in res["indicator_votes"]]
        st.dataframe(pd.DataFrame(vrows), hide_index=True, use_container_width=True)

with st.expander("⏱️ الأطر الزمنية"):
    for l in res["mtf_lines"]:
        st.write("• " + l)

if res.get("plan"):
    p = res["plan"]
    st.subheader("📋 خطة الصفقة")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("الدخول", f"{p['entry']:.2f}")
    c2.metric("وقف الخسارة", f"{p['stop_loss']:.2f}")
    c3.metric("الهدف 1 (1:2)", f"{p['take_profit_1']:.2f}")
    c4.metric("الهدف 2 (1:3)", f"{p['take_profit_2']:.2f}")
    c5.metric("الرافعة", p["leverage"])
    st.caption(
        f"حجم المركز: {p['position_units']:.3f} أونصة | المخاطرة: ${p['risk_amount']:.0f} "
        f"({p['effective_risk_pct']:.1f}%) | كيلي: {p['kelly_fraction']*100:.1f}%"
    )

st.subheader("📰 أخبار وذكاء اصطناعي")
sent = res["news"]
st.write(f"المشاعر: **{sent['avg']:+.2f}** — {sent.get('reason', '-')}")
for h in sent.get("bullish", [])[:5]:
    st.write(f"🟢 {h['title']} [{h['source']}]")
for h in sent.get("bearish", [])[:5]:
    st.write(f"🔴 {h['title']} [{h['source']}]")

st.caption(f"⚠️ تحليل آلي — ليست نصيحة مالية. آخر تحديث للصفحة: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
