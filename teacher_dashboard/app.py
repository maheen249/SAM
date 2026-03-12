"""
teacher_dashboard/app.py
────────────────────────
Live teacher dashboard powered by Streamlit.

Run:
    streamlit run teacher_dashboard/app.py

Reads  data/session_data.json  every 2 seconds and renders:
  • Live engagement gauge (colour-coded)
  • Attention status badge
  • Distraction reasons panel
  • Recent alerts panel  (including fake-video spoofing warnings)
  • Historical line chart
  • Session stats summary
"""

import sys
import os
import json
import time
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
import streamlit as st

# ─── Path fix ─────────────────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import SESSION_JSON, HISTORY_LENGTH

# ─── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Student Attention Monitor — Teacher View",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ─── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
    body { font-family: 'Segoe UI', sans-serif; }
    .main { background: #0f1117; }
    .stMetric { background: #1e2130; border-radius: 12px; padding: 16px; }
    .score-badge {
        font-size: 3.5rem; font-weight: 800;
        border-radius: 16px; padding: 18px 32px;
        display: inline-block; text-align: center;
        width: 100%;
    }
    .badge-green  { background: #14532d; color: #4ade80; }
    .badge-orange { background: #431407; color: #fb923c; }
    .badge-red    { background: #450a0a; color: #f87171; }
    .badge-fake   { background: #1e1b4b; color: #a78bfa; border: 2px solid #7c3aed; }
    .section-title { font-size: 1.1rem; font-weight: 700;
                     color: #94a3b8; text-transform: uppercase;
                     letter-spacing: 0.08em; margin-bottom: 8px; }
    .alert-item { background: #1c1917; border-left: 4px solid #ef4444;
                  border-radius: 6px; padding: 8px 14px; margin-bottom: 6px;
                  font-size: 0.88rem; color: #fca5a5; }
    .alert-item.spoof { border-left-color: #a78bfa; color: #c4b5fd; }
    .reason-item { background: #1c1917; border-left: 4px solid #f59e0b;
                   border-radius: 6px; padding: 8px 14px; margin-bottom: 6px;
                   font-size: 0.9rem; color: #fcd34d; }
    .footer { color: #475569; font-size: 0.78rem; margin-top: 8px; }
</style>
""", unsafe_allow_html=True)

# ─── Header ───────────────────────────────────────────────────────────────────
st.markdown("## 📊 Student Attention Monitor — Live Teacher Dashboard")
st.markdown("**Privacy-first · All processing runs locally on the student's device**")
st.divider()

# ─── Sidebar: session controls ────────────────────────────────────────────────
with st.sidebar:
    st.header("Session Controls")
    refresh_rate = st.slider("Refresh every (sec)", 1, 10, 2)
    st.divider()
    st.markdown("**Thresholds**")
    st.info("Green > 70% | Orange 40–70% | Red < 40%")
    st.divider()
    st.markdown("**Legend — Alerts**")
    st.error("Prolonged distraction")
    st.warning("Momentary distraction")
    st.markdown('<div style="color:#a78bfa">🔮 Spoofing / fake video</div>', unsafe_allow_html=True)

# ─── Main placeholder (rerenders each cycle) ──────────────────────────────────
placeholder = st.empty()

# ─── Gauge helper ─────────────────────────────────────────────────────────────

def make_gauge(score: float) -> go.Figure:
    color = "#4ade80" if score > 70 else "#fb923c" if score > 40 else "#f87171"
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number={"suffix": "%", "font": {"size": 42, "color": color}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#475569",
                     "tickfont": {"color": "#94a3b8"}},
            "bar":  {"color": color, "thickness": 0.28},
            "bgcolor": "#1e2130",
            "bordercolor": "#334155",
            "steps": [
                {"range": [0,  40], "color": "#1a0a0a"},
                {"range": [40, 70], "color": "#1c1007"},
                {"range": [70, 100], "color": "#061a10"},
            ],
            "threshold": {
                "line":  {"color": color, "width": 4},
                "thickness": 0.75, "value": score,
            },
        },
        title={"text": "Engagement Score", "font": {"color": "#94a3b8", "size": 16}},
    ))
    fig.update_layout(
        paper_bgcolor="#0f1117", plot_bgcolor="#0f1117",
        font_color="#e2e8f0", height=280, margin=dict(t=30, b=10, l=20, r=20),
    )
    return fig


# ─── Chart helper ─────────────────────────────────────────────────────────────

def make_history_chart(df: pd.DataFrame) -> go.Figure:
    fig = px.area(
        df, x="time", y="score",
        title="Engagement over time",
        labels={"score": "Engagement %", "time": "Time"},
        color_discrete_sequence=["#38bdf8"],
    )
    # Colour zones
    fig.add_hrect(y0=0,  y1=40,  fillcolor="#450a0a", opacity=0.15, line_width=0)
    fig.add_hrect(y0=40, y1=70,  fillcolor="#431407", opacity=0.15, line_width=0)
    fig.add_hrect(y0=70, y1=100, fillcolor="#14532d", opacity=0.15, line_width=0)

    fig.update_yaxes(range=[0, 100], gridcolor="#1e2130", tickcolor="#475569")
    fig.update_xaxes(gridcolor="#1e2130", tickcolor="#475569")
    fig.update_layout(
        paper_bgcolor="#0f1117", plot_bgcolor="#0f1117",
        font_color="#94a3b8", height=310,
        title_font_color="#e2e8f0",
        margin=dict(t=40, b=10, l=10, r=10),
    )
    return fig


# ─── Main render loop ─────────────────────────────────────────────────────────
while True:
    try:
        with open(SESSION_JSON, "r") as f:
            data = json.load(f)

        score        = data.get("current_score", 0)
        reasons      = data.get("reasons", [])
        alerts_list  = data.get("alerts", [])
        history_raw  = data.get("history", [])
        student_name = data.get("student_name", "Unknown")
        fake_video   = data.get("fake_video", False)
        ts           = data.get("timestamp", time.time())

        # Stale data guard (> 10 sec old)
        data_age = time.time() - ts
        stale = data_age > 10

        with placeholder.container():

            # ── Top KPI row ───────────────────────────────────────────────────
            kpi1, kpi2, kpi3, kpi4 = st.columns(4)
            with kpi1:
                st.metric("Student", student_name)
            with kpi2:
                avg = (sum(h["score"] for h in history_raw) / len(history_raw)
                       if history_raw else 0)
                st.metric("Session Avg", f"{avg:.0f}%")
            with kpi3:
                low_count = sum(1 for h in history_raw if h["score"] < 50)
                st.metric("Low-attention events", low_count)
            with kpi4:
                status = "LIVE" if not stale else "STALE"
                st.metric("Feed status", status,
                          delta="Connected" if not stale else f"{data_age:.0f}s old")

            st.divider()

            # ── Fake-video banner ─────────────────────────────────────────────
            if fake_video:
                st.markdown("""
                <div style="background:#1e1b4b;border:2px solid #7c3aed;border-radius:10px;
                            padding:14px 20px;margin-bottom:16px;">
                  <span style="font-size:1.3rem;font-weight:700;color:#a78bfa;">
                    🔮 SPOOFING ALERT: Static or pre-recorded video feed detected!
                  </span><br>
                  <span style="color:#c4b5fd;font-size:0.9rem;">
                    The student may be using a photo or video loop instead of a live webcam.
                  </span>
                </div>
                """, unsafe_allow_html=True)

            # ── Gauge + Reasons + Alerts ──────────────────────────────────────
            col_gauge, col_reasons, col_alerts = st.columns([2, 1.4, 1.4])

            with col_gauge:
                st.plotly_chart(make_gauge(score), use_container_width=True)

                # Status badge
                if fake_video:
                    badge_cls, badge_txt = "badge-fake", f"FAKE VIDEO  •  {score}%"
                elif score > 70:
                    badge_cls, badge_txt = "badge-green",  f"ATTENTIVE  •  {score}%"
                elif score > 40:
                    badge_cls, badge_txt = "badge-orange", f"DISTRACTED  •  {score}%"
                else:
                    badge_cls, badge_txt = "badge-red",    f"NOT ENGAGED  •  {score}%"

                st.markdown(
                    f'<div class="score-badge {badge_cls}">{badge_txt}</div>',
                    unsafe_allow_html=True,
                )

            with col_reasons:
                st.markdown('<div class="section-title">Distraction reasons</div>',
                            unsafe_allow_html=True)
                if reasons:
                    for r in reasons:
                        st.markdown(f'<div class="reason-item">⚠ {r}</div>',
                                    unsafe_allow_html=True)
                else:
                    st.success("No issues detected")

            with col_alerts:
                st.markdown('<div class="section-title">Recent alerts</div>',
                            unsafe_allow_html=True)
                if alerts_list:
                    for a in reversed(alerts_list[-8:]):
                        cls = "alert-item spoof" if "SPOOFING" in a else "alert-item"
                        st.markdown(f'<div class="{cls}">{a}</div>',
                                    unsafe_allow_html=True)
                else:
                    st.info("No alerts yet")

            st.divider()

            # ── Historical chart ──────────────────────────────────────────────
            if history_raw:
                df = pd.DataFrame(history_raw)
                df["time"] = pd.to_datetime(df["time"], unit="s")
                st.plotly_chart(make_history_chart(df), use_container_width=True)

            # ── Session summary stats ─────────────────────────────────────────
            if len(history_raw) > 5:
                scores = [h["score"] for h in history_raw]
                s1, s2, s3, s4 = st.columns(4)
                s1.metric("Min score",  f"{min(scores):.0f}%")
                s2.metric("Max score",  f"{max(scores):.0f}%")
                s3.metric("Avg score",  f"{sum(scores)/len(scores):.0f}%")
                s4.metric("Data points", len(scores))

            # ── Footer ────────────────────────────────────────────────────────
            st.markdown(
                f'<div class="footer">Last updated: '
                f'{datetime.now().strftime("%H:%M:%S")}  •  '
                f'Data age: {data_age:.0f}s  •  '
                f'Privacy: no video transmitted</div>',
                unsafe_allow_html=True,
            )

    except FileNotFoundError:
        with placeholder.container():
            st.info("⏳ Waiting for student client to start…")
            st.markdown("Run: `python student_client/main.py --name YourName`")
    except json.JSONDecodeError:
        with placeholder.container():
            st.warning("JSON write in progress — will retry…")
    except Exception as e:
        with placeholder.container():
            st.error(f"Dashboard error: {e}")

    time.sleep(refresh_rate)
    st.rerun()
