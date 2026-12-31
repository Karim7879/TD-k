import streamlit as st
from db import load_json
from config import SYMBOLS

st.title("💱 الأسواق")

for symbol in SYMBOLS:
    snap = load_json(f"snapshot_{symbol}")
    st.subheader(symbol)
    if not snap:
        st.info("لا توجد بيانات من المراقب بعد.")
        continue
    st.caption(f"آخر فحص (UTC): {str(snap.get('time', ''))[:16].replace('T', ' ')}")
    if snap.get("error"):
        st.error(f"خطأ: {snap['error']}")
    if snap.get("market_closed"):
        st.info("السوق مغلق")
        continue
    price = snap.get("price")
    decision = {"buy": "🟢 شراء", "sell": "🔴 بيع"}.get(snap.get("decision"), "⚪ انتظار")
    c1, c2, c3 = st.columns(3)
    c1.metric("السعر", f"{price:.{int(snap.get('decimals', 2))}f}" if price else "-")
    c2.metric("القرار", decision)
    c3.metric("التقييم", f"{float(snap.get('score') or 0):.0f}/100")
    if snap.get("reject"):
        st.caption(snap["reject"])
    with st.expander("الأخبار"):
        for n in (snap.get("news") or {}).get("digest", []):
            mark = "🟢" if n.get("score", 0) > 0.1 else "🔴" if n.get("score", 0) < -0.1 else "⚪"
            st.write(f"{mark} {n.get('ar') or n.get('title', '')}")
