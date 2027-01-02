# app.py — TD-K Premium | Live Dashboard
import streamlit as st
import pandas as pd
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_engine import get_all_timeframes
from gate import evaluate
from technical_engine import add_indicators
from db import get_recent_closed_signals, get_stats, client
from store import get_open_signals
from config import DEFAULT_BALANCE, DEFAULT_RISK_PCT, SYMBOLS
from health import collect_health

st.set_page_config(page_title="TD-K Premium | Live", layout="wide", page_icon="🥇")

DISCLAIMER = """
## ⚠️ سياسة الاستخدام
أداة تحليل آلية تعليمية. النتائج تقديرية ولا تضمن الربح.
الأسواق عالية المخاطر — المستخدم وحده يتحمل كامل المسؤولية.
"""
if "accepted" not in st.session_state:
    st.session_state.accepted = False
if not st.session_state.accepted:
    st.title("🥇 TD-K Premium | محلل الذهب")
    st.markdown(DISCLAIMER)
    agree = st.checkbox("أقر بقراءة سياسة الاستخدام والموافقة عليها")
    if st.button("✅ موافق", disabled=not agree, type="primary"):
        st.session_state.accepted = True
        st.rerun()
    st.stop()

st.sidebar.header("⚙️ التحكم")
auto = st.sidebar.checkbox("🔄 تحديث تلقائي حي", value=True)
interval = st.sidebar.selectbox("كل كم ثانية؟", [15, 30, 60, 120], index=1)
tf_view = st.sidebar.selectbox("الإطار الزمني", ["15m", "1h", "4h", "1d"], index=1)
balance = st.sidebar.number_input("رصيد الحساب ($)", 100, 1000000, DEFAULT_BALANCE, 500)
risk_pct = st.sidebar.slider("نسبة المخاطرة (%)", 0.1, 5.0, DEFAULT_RISK_PCT, 0.1)
if auto:
    st_autorefresh(interval=interval * 1000, key="live")

@st.cache_data(ttl=30, show_spinner=False)
def load_market():
    return get_all_timeframes()

st.title("🥇 TD-K Premium | لوحة المراقبة الحية")
with st.spinner("جلب بيانات السوق الحية..."):
    data, meta = load_market()

# ===== Live Price Ticker =====
if meta.get("live_price"):
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    c1.markdown(f"### 💵 XAU/USD: `{meta['live_price']:.2f}`")
    c2.caption(f"🕐 {meta['live_time']}")
    c3.caption(f"📡 {meta['source']}")
    c4.caption(f"😨/🤑 F&G: {meta['fear_greed']} | DXY: {meta['dxy_change_5d']:+.2f}% | 🌐 {meta['session']}")

with st.spinner("تقييم البيانات والقرار عبر Gate..."):
    res = evaluate(data, meta, balance, risk_pct)

if res.get("ok"):
    gate_status = res.get("gate", {})
    if not gate_status.get("accepted", False):
        for reason in gate_status.get("reasons", []):
            st.warning(reason["message"])
    d = res["decision"]
    if d == "buy":
        st.success(f"## 🟢 قرار حي: شراء — الثقة {res['confidence']:.0f}%")
    elif d == "sell":
        st.error(f"## 🔴 قرار حي: بيع — الثقة {res['confidence']:.0f}%")
    else:
        st.info("## ⚪ انتظار — لا يوجد إجماع كافٍ")
    st.progress(float(min(1.0, max(0.0, (res["total"] + 100) / 200))))
    st.caption(f"النتيجة: {res['total']:+.0f}/100 | اتفاق شراء {res['bull_weight']*100:.0f}% — بيع {res['bear_weight']*100:.0f}%")

@st.cache_data(ttl=60, show_spinner=False)
def cached_health(res, meta):
    return collect_health(res, meta)

health = cached_health(res, meta)
with st.expander("🩺 صحة النظام — Supabase / Telegram / النبضة", expanded=False):
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("Supabase", "✅ متصل" if health["supabase"] else "❌ غير متصل")
    h2.metric("Telegram", "✅ متصل" if health["telegram"]["ok"] else f"❌ {health['telegram']['detail']}")
    hb = health["heartbeat"]
    h3.metric("نبضة المراقبة", f"{hb['age_minutes']:.0f} دقيقة" if hb["age_minutes"] is not None else "—")
    h4.metric("آخر تحديث بيانات", str(health["last_update"] or "—")[:19])
    if health["problems"]:
        st.error("⚠️ " + "\n".join(health["problems"]))
    else:
        st.success("✅ جميع الخدمات سليمة")
    st.caption(f"Gate: `{health['last_gate'].get('reason_code')}` | مقبول: {health['last_gate'].get('accepted')}")
    if health["engines"]:
        st.dataframe(pd.DataFrame(health["engines"]), hide_index=True, use_container_width=True)
    st.caption(f"آخر تحديث حقيقي: {health['last_update'] or 'غير متاح'}")

# ===== Live Candlestick Chart =====
st.subheader(f"📈 الشارت الحي — {tf_view}")
df_chart = data.get(tf_view)
if df_chart is not None and len(df_chart) > 20:
    df_ind = add_indicators(df_chart.tail(150).copy())
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.75, 0.25], vertical_spacing=0.04)
    fig.add_trace(go.Candlestick(
        x=df_ind.index, open=df_ind["Open"], high=df_ind["High"],
        low=df_ind["Low"], close=df_ind["Close"], name="XAU",
        increasing_line_color="#00E676", decreasing_line_color="#FF5252",
    ), row=1, col=1)
    if "EMA_20" in df_ind:
        fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["EMA_20"],
                                 line=dict(color="#FFD700", width=1), name="EMA20"), row=1, col=1)
    if "BB_Upper" in df_ind:
        fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["BB_Upper"],
                                 line=dict(color="#38BDF8", width=1, dash="dot"),
                                 showlegend=False), row=1, col=1)
        fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["BB_Lower"],
                                 line=dict(color="#38BDF8", width=1, dash="dot"),
                                 showlegend=False), row=1, col=1)
    if "RSI" in df_ind:
        fig.add_trace(go.Scatter(x=df_ind.index, y=df_ind["RSI"],
                                 line=dict(color="#A78BFA", width=1), name="RSI"), row=2, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color="#FF5252", row=2, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color="#00E676", row=2, col=1)
    fig.update_layout(template="plotly_dark", height=600, margin=dict(l=0, r=0, t=10, b=0),
                      xaxis_rangeslider_visible=False, paper_bgcolor="#0B0E14",
                      plot_bgcolor="#0B0E14", showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

# ===== Active Signals =====
st.subheader("🎯 الإشارات النشطة (المتتبعة)")

@st.cache_data(ttl=30, show_spinner=False)
def live_price(symbol):
    return get_all_timeframes(symbol)[1].get("live_price")

connected = client() is not None
if not connected:
    st.error("قاعدة البيانات غير متصلة: أضف SUPABASE_URL و SUPABASE_SERVICE_KEY في Secrets.")
try:
    open_sigs = get_open_signals()
except Exception as e:
    open_sigs, connected = [], False
    st.error(f"تعذر قراءة الإشارات: {type(e).__name__}")
if not connected:
    pass
elif not open_sigs:
    st.info("لا توجد إشارات نشطة حالياً.")
else:
    for s in open_sigs:
        d = s["direction"]
        side = 1 if d == "buy" else -1
        sym = s.get("symbol", "XAUUSD")
        dec = int(SYMBOLS.get(sym, {}).get("decimals", 2))
        entry = float(s["entry"]); sl = float(s["stop_loss"])
        tp1 = float(s["take_profit_1"]); tp2 = float(s["take_profit_2"])
        lp = live_price(sym)  # سعر رمز الصفقة نفسها
        pnl_pct = side * (lp - entry) / entry * 100 if lp else None
        header = f"{'🟢' if d == 'buy' else '🔴'} #{s['id']} {sym} — {d.upper()} | تقييم {float(s.get('confidence') or 0):.0f} | {s['state']}"
        with st.expander(header, expanded=True):
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("الدخول", f"{entry:.{dec}f}")
            c2.metric("الحالي", f"{lp:.{dec}f}" if lp else "غير متوفر",
                      delta=f"{pnl_pct:+.2f}%" if lp else None)
            c3.metric("وقف", f"{sl:.{dec}f}")
            c4.metric("هدف 1", f"{tp1:.{dec}f}")
            c5.metric("هدف 2", f"{tp2:.{dec}f}")
            if lp and tp2 != entry:
                st.progress(float(min(1.0, max(0.0, (lp - entry) / (tp2 - entry)))))

# ===== Stats =====
st.subheader("📊 الأداء والإحصائيات")
stats = get_stats()
c1, c2, c3, c4 = st.columns(4)
c1.metric("إجمالي مغلقة", stats["total"])
c2.metric("نسبة النجاح", f"{stats['win_rate']}%")
c3.metric("رابحة / خاسرة", f"{stats['wins']} / {stats['losses']}")
c4.metric("متوسط الحركة", f"{stats['avg_pnl']:+.2f}%")

closed = get_recent_closed_signals(limit=20)
if closed:
    rows = []
    for s in closed:
        emoji = "🏆" if s["state"] == "tp2_hit" else "🛑" if s["state"] == "sl_hit" else "⏳"
        rows.append({"ID": s["id"], "الرمز": s.get("symbol", "XAUUSD"), "الاتجاه": s["direction"].upper(),
                     "الدخول": f"{float(s['entry']):.{int(SYMBOLS.get(s.get('symbol'), {}).get('decimals', 2))}f}", "النتيجة": emoji,
                     "حركة%": f"{float(s.get('final_pnl_pct') or 0):+.2f}%",
                     "الثقة": f"{float(s.get('confidence') or 0):.0f}%",
                     "أُغلقت": str(s.get("closed_at", ""))[:16]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

# ===== Engines =====
if res.get("ok"):
    with st.expander("🤖 تفاصيل المحركات"):
        for e in res["engines"]:
            st.write(f"**{e['name']}** — {e['score']:+.0f} ({e['stance']})")
        if res.get("smc") and res["smc"].get("reasons"):
            st.write("**Smart Money:**")
            for r in res["smc"]["reasons"]:
                st.write(f"• {r}")

# ===== News =====
if res.get("ok"):
    st.subheader("📰 آخر الأخبار")
    sent = res["news"]
    st.write(f"**المشاعر: {sent['avg']:+.2f}** — {sent.get('reason', '-')}")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**🟢 إيجابية**")
        for h in sent.get("bullish", [])[:5]:
            st.write(f"- [{h['source']}] {h['title']}")
    with c2:
        st.markdown("**🔴 سلبية**")
        for h in sent.get("bearish", [])[:5]:
            st.write(f"- [{h['source']}] {h['title']}")

st.caption(f"⚠️ تحليل آلي — ليست نصيحة مالية | آخر تحديث بيانات: {health['last_update'] or 'غير متاح'} | {datetime.now().strftime('%H:%M:%S')}")
