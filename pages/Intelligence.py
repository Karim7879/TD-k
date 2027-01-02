import pandas as pd
import streamlit as st
from data_engine import get_all_timeframes
from gate import evaluate
from intelligence import fetch_news, analyze_news, central_bank_stance, fetch_calendar
from regime import multi_timeframe
from reasoning import explain
from evaluation import walk_forward

st.set_page_config(page_title="TD-K | الذكاء السوقي", layout="wide")
if not st.session_state.get("accepted"):
    st.warning("وافق أولًا على سياسة الاستخدام في الصفحة الرئيسية.")
    st.stop()
st.title("الذكاء السوقي — XAU/USD")

@st.cache_data(ttl=60, show_spinner="جلب البيانات...")
def load():
    data, meta = get_all_timeframes()
    return data, meta, evaluate(data, meta)

data, meta, res = load()
raw = fetch_news()
news, banks, events = analyze_news(raw), central_bank_stance(raw), fetch_calendar()
mtf = multi_timeframe(data)

eng = {e["key"]: e["score"] for e in res.get("engines", [])}
gate_status = res.get("gate", {})
decision = res.get("decision", "wait")
decision_label = {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}.get(decision, "انتظار")
engine_scores = {key: eng[key] for key in ("trend", "momentum", "smc", "macro") if key in eng}
gate_warnings = [item["message"] for item in gate_status.get("reasons", [])]

a, b, c = st.columns(3)
a.metric("قرار Gate الوحيد", decision_label)
b.metric("التقييم الصارم", f"{res.get('validation_score', 0):.0f} / 100")
c.metric("مشاعر الأخبار", f"{news['score']:+.0f}", f"{news['scored']} خبر مصنف", delta_color="off")
if not gate_status.get("accepted", False):
    for warning in gate_warnings or [res.get("reject", "لم يجتز التقييم بوابة القرار")]:
        st.warning(warning)
else:
    st.success("اجتازت البيانات وفحوص السوق Gate.")

t1, t2, t3, t4, t5 = st.tabs(["التحليل", "الأطر والنظام", "الأخبار والبنوك", "التقويم", "تقييم النموذج"])
with t1:
    if st.button("اشرح القرار"):
        st.write(explain({
            "decision": decision_label,
            "score": res.get("total", 0),
            "inputs": engine_scores,
            "warnings": gate_warnings,
        }))
    st.caption(f"القرار مصدره Gate: {gate_status.get('reason_code', 'غير متاح')}")
with t2:
    st.dataframe(pd.DataFrame(mtf["frames"]).T, use_container_width=True)
with t3:
    st.dataframe(pd.DataFrame(banks).T, use_container_width=True)
    for n in news["items"][:15]:
        st.write(f"{n['sentiment']:+.1f} | {n['source']}: {n['title']}")
with t4:
    if events is None:
        st.error("تعذر جلب التقويم. لا تفترض عدم وجود أحداث.")
    else:
        st.dataframe(pd.DataFrame([{"الوقت UTC": e["when"].strftime("%m-%d %H:%M"), "العملة": e.get("country"),
                     "الحدث": e.get("title"), "المتوقع": e.get("forecast"), "السابق": e.get("previous")}
                     for e in events if e.get("impact") == "High"]), hide_index=True, use_container_width=True)
with t5:
    if st.button("شغّل تقييم Walk-Forward"):
        r = walk_forward(data["1d"])
        if not r:
            st.info("البيانات اليومية غير كافية.")
        else:
            st.metric("الدقة", f"{r['accuracy']:.1%}", f"{r['edge']:+.1%} عن خط الأساس")
            st.dataframe(pd.DataFrame(r["folds"]), use_container_width=True)
