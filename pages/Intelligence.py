import pandas as pd
import streamlit as st
from data_engine import get_all_timeframes
from consensus_engine import evaluate
from intelligence import fetch_news, analyze_news, central_bank_stance, fetch_calendar, blackout
from regime import multi_timeframe
from reasoning import fuse, explain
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
tech = [eng[k] for k in ("trend", "momentum", "smc") if k in eng]
fed = banks["Federal Reserve"]
parts = [eng.get("macro")]
if fed["hawkish"] + fed["dovish"]:
    parts.append(-fed["score"])  # تشدد الفيدرالي سلبي للذهب
parts = [p for p in parts if p is not None]
fusion = fuse({"technical": sum(tech) / len(tech) if tech else None,
               "news": news["score"] if news["scored"] else None,
               "fundamental": sum(parts) / len(parts) if parts else None},
              mtf["conflict"], blackout(events))

a, b, c = st.columns(3)
a.metric("القرار المدمج", {"buy": "شراء", "sell": "بيع", "wait": "انتظار"}[fusion["decision"]])
b.metric("النتيجة", f"{fusion['score']:+.0f} / 100")
c.metric("مشاعر الأخبار", f"{news['score']:+.0f}", f"{news['scored']} خبر مصنف", delta_color="off")
for w in fusion["warnings"]:
    st.warning(w)

t1, t2, t3, t4, t5 = st.tabs(["التحليل", "الأطر والنظام", "الأخبار والبنوك", "التقويم", "تقييم النموذج"])
with t1:
    if st.button("اشرح القرار"):
        st.write(explain(fusion))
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
