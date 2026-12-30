import pandas as pd
import streamlit as st
from accuracy import summarize, group
from store import get_recent_closed_signals

st.title("🎯 دقة الإشارات")
try:
    signals = get_recent_closed_signals(limit=1000)
except Exception as e:
    st.error(f"تعذر قراءة قاعدة البيانات: {type(e).__name__}")
    st.stop()

total = summarize(signals)
if not total["الصفقات"]:
    st.info("لا توجد صفقات مغلقة بعد.")
    st.stop()
if total["الصفقات"] < 30:
    st.warning("أقل من 30 صفقة: النتائج لا يعتمد عليها بعد.")
st.dataframe(pd.DataFrame([total]), hide_index=True)
st.subheader("حسب الزوج")
st.dataframe(pd.DataFrame(group(signals, "symbol")), hide_index=True)
st.subheader("حسب التقييم")
st.dataframe(pd.DataFrame(group(signals, "score")), hide_index=True)
