"""
app.py  --  SAM: Student Attention Monitor
──────────────────────────────────────────
Run:  python -m streamlit run app.py

Flow:
  Teacher → Login → Create Session → Share code → See live student engagement
  Student → Login → Enter code → Webcam auto-starts → Teacher sees their score
"""

import sys, os, subprocess, time, json
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
LOGO_PATH = os.path.join(ROOT, "assets", "sam-removebg-preview.png")

from config import SESSION_JSON, DATA_DIR
from auth.auth_helpers import (
    sign_up, sign_in, sign_out,
    create_session, get_active_session, end_session,
    join_session, leave_session,
    get_session_students, get_session_engagement,
)

FRAME_PATH = os.path.join(DATA_DIR, "frame.jpg")

# ─── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="SAM - Student Attention Monitor",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ─── Brand colours ────────────────────────────────────────────────────────────
TEAL        = "#1A8A8A"
TEAL_DARK   = "#136868"
TEAL_BG     = "#0D3B3B"
GREEN       = "#8CC63F"
GREEN_DARK  = "#5A8A20"
GREEN_BG    = "#1A3A10"
CREAM       = "#F5F7F2"
DARK_BG     = "#0E1117"
CARD_BG     = "#141B22"
BORDER      = "#1E3030"
MUTED       = "#7A9A8A"
ORANGE      = "#E89B3F"
ORANGE_BG   = "#3A2A10"
RED         = "#E06050"
RED_BG      = "#3A1510"
PURPLE      = "#9070D0"
PURPLE_BG   = "#201838"

# ─── CSS ──────────────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
    #MainMenu {{visibility: hidden;}}
    footer {{visibility: hidden;}}
    header {{visibility: hidden;}}
    .stApp {{ background: {DARK_BG}; }}
    .block-container {{ padding-top: 1rem !important; }}

    .logo-row {{ text-align: center; margin-bottom: 18px; }}
    .logo-row img {{ height: 90px; }}
    .brand-title {{
        text-align: center; font-size: 1.6rem; font-weight: 800;
        color: {CREAM}; margin-bottom: 2px;
    }}
    .brand-sub {{
        text-align: center; color: {MUTED}; font-size: 0.92rem; margin-bottom: 28px;
    }}

    .role-student {{
        background: {GREEN_BG}; color: {GREEN};
        padding: 5px 14px; border-radius: 16px;
        font-weight: 700; font-size: 0.82rem; display: inline-block;
    }}
    .role-teacher {{
        background: {TEAL_BG}; color: {TEAL};
        padding: 5px 14px; border-radius: 16px;
        font-weight: 700; font-size: 0.82rem; display: inline-block;
    }}

    .score-box {{
        font-size: 2.4rem; font-weight: 800;
        border-radius: 14px; padding: 14px 20px;
        text-align: center; width: 100%; display: block;
    }}
    .sc-green  {{ background: {GREEN_BG}; color: {GREEN}; border: 1px solid {GREEN_DARK}; }}
    .sc-orange {{ background: {ORANGE_BG}; color: {ORANGE}; border: 1px solid #5A4020; }}
    .sc-red    {{ background: {RED_BG}; color: {RED}; border: 1px solid #5A2520; }}
    .sc-fake   {{ background: {PURPLE_BG}; color: {PURPLE}; border: 2px solid #6040B0; }}
    .sc-off    {{ background: #1A1A20; color: #555; border: 1px solid #2A2A30; }}

    .stu-card {{
        background: {CARD_BG}; border-radius: 14px;
        padding: 16px 18px; margin-bottom: 12px;
        border: 1px solid {BORDER}; transition: border-color 0.2s;
    }}
    .stu-card:hover {{ border-color: {TEAL}; }}
    .stu-name {{ font-weight: 700; font-size: 1.05rem; color: {CREAM}; margin-bottom: 6px; }}

    .sec-title {{
        font-size: 0.92rem; font-weight: 700; color: {MUTED};
        text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 10px;
    }}
    .alert-chip {{
        background: {RED_BG}; border-left: 3px solid {RED};
        border-radius: 8px; padding: 8px 14px; margin-bottom: 6px;
        font-size: 0.86rem; color: #F0A0A0;
    }}
    .reason-chip {{
        background: {ORANGE_BG}; border-left: 3px solid {ORANGE};
        border-radius: 8px; padding: 8px 14px; margin-bottom: 6px;
        font-size: 0.88rem; color: #F0D090;
    }}

    .topbar {{
        display: flex; align-items: center; justify-content: space-between;
        padding: 10px 0; margin-bottom: 8px; border-bottom: 1px solid {BORDER};
    }}
    .topbar-left {{ display: flex; align-items: center; gap: 12px; }}
    .topbar-left img {{ height: 44px; }}
    .topbar-brand {{ font-weight: 800; font-size: 1.3rem; color: {CREAM}; }}

    .privacy-ribbon {{
        background: {TEAL_BG}; border: 1px solid {TEAL_DARK};
        border-radius: 10px; padding: 10px 18px;
        font-size: 0.84rem; color: {TEAL}; margin-bottom: 16px; text-align: center;
    }}

    .session-code {{
        font-size: 3.2rem; font-weight: 900; letter-spacing: 0.3em;
        color: {GREEN}; text-align: center; padding: 24px;
        background: {GREEN_BG}; border: 2px solid {GREEN_DARK};
        border-radius: 16px; font-family: monospace;
    }}

    .stTabs [data-baseweb="tab"] {{
        background: transparent; color: {MUTED};
        border-bottom: 2px solid transparent; padding: 8px 24px; font-weight: 600;
    }}
    .stTabs [aria-selected="true"] {{
        color: {TEAL} !important; border-bottom: 2px solid {TEAL} !important;
    }}
    div.stButton > button[kind="primary"] {{
        background: {TEAL}; border: none; color: white;
        font-weight: 700; border-radius: 10px;
    }}
    div.stButton > button[kind="primary"]:hover {{ background: {TEAL_DARK}; }}
    div.stButton > button[kind="secondary"] {{
        background: transparent; border: 1px solid {TEAL};
        color: {TEAL}; font-weight: 600; border-radius: 10px;
    }}
    .stMetric label {{ color: {MUTED} !important; }}
    .stMetric [data-testid="stMetricValue"] {{ color: {CREAM} !important; }}
</style>
""", unsafe_allow_html=True)


# ─── Session state ────────────────────────────────────────────────────────────
DEFAULTS = {
    "logged_in": False, "user_id": None, "email": None,
    "full_name": None, "role": None, "monitor_process": None,
    "current_session_id": None, "current_session_name": None,
    "current_session_code": None, "current_teacher_name": None,
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ─── Helpers ──────────────────────────────────────────────────────────────────

def render_logo():
    if os.path.exists(LOGO_PATH):
        import base64
        with open(LOGO_PATH, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        return f'<img src="data:image/png;base64,{b64}" style="height:220px;">'
    return f'<span style="font-size:2rem;font-weight:800;color:{TEAL};">SAM</span>'


def render_topbar():
    logo = render_logo()
    name = st.session_state.full_name or ""
    role = st.session_state.role or ""
    cls = "role-student" if role == "student" else "role-teacher"
    st.markdown(f"""
    <div class="topbar">
        <div class="topbar-left">
            {logo.replace('height: 90px', 'height: 44px').replace('height:90px', 'height:44px')}
            <span class="topbar-brand">Student Attention Monitor</span>
        </div>
        <div style="color:{MUTED};font-size:0.88rem;">
            <span class="{cls}">{role.upper()}</span>&nbsp;&nbsp;
            <span style="color:{CREAM};font-weight:600;">{name}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)


def score_badge_html(score, size="2.4rem"):
    if score is None:
        return f'<div class="score-box sc-off" style="font-size:{size};">--</div>'
    if score > 70:
        return f'<div class="score-box sc-green" style="font-size:{size};">{score}%</div>'
    elif score > 40:
        return f'<div class="score-box sc-orange" style="font-size:{size};">{score}%</div>'
    else:
        return f'<div class="score-box sc-red" style="font-size:{size};">{score}%</div>'


def do_logout():
    proc = st.session_state.get("monitor_process")
    if proc and proc.poll() is None:
        proc.terminate()
    sign_out()
    for k in DEFAULTS:
        st.session_state[k] = DEFAULTS[k]
    st.rerun()


# ─── LOGIN PAGE ───────────────────────────────────────────────────────────────

def show_login_page():
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(f'<div class="logo-row">{render_logo()}</div>', unsafe_allow_html=True)
    st.markdown('<div class="brand-title">Student Attention Monitor</div>', unsafe_allow_html=True)
    st.markdown('<div class="brand-sub">We are the Fitbit for student attention in online classes.</div>', unsafe_allow_html=True)

    tab_login, tab_register = st.tabs(["Sign In", "Create Account"])

    with tab_login:
        with st.form("login_form"):
            email    = st.text_input("Email", placeholder="you@example.com")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            submit   = st.form_submit_button("Sign In", use_container_width=True, type="primary")
        if submit:
            if not email or not password:
                st.error("Please fill in both fields.")
                return
            with st.spinner("Signing in..."):
                r = sign_in(email, password)
            if r["success"]:
                st.session_state.update(logged_in=True, user_id=r["user_id"],
                    email=r["email"], full_name=r["full_name"], role=r["role"])
                st.rerun()
            else:
                st.error(r["error"])

    with tab_register:
        with st.form("register_form"):
            rn = st.text_input("Full Name", placeholder="Your full name")
            re_ = st.text_input("Email", placeholder="you@example.com")
            rp = st.text_input("Password", type="password", placeholder="Min 6 characters")
            rr = st.selectbox("I am a", ["student", "teacher"])
            rs = st.form_submit_button("Create Account", use_container_width=True, type="primary")
        if rs:
            if not rn or not re_ or not rp:
                st.error("Please fill in all fields.")
                return
            if len(rp) < 6:
                st.error("Password must be at least 6 characters.")
                return
            with st.spinner("Creating account..."):
                r = sign_up(re_, rp, rn, rr)
            if r["success"]:
                st.success("Account created! Switch to Sign In to log in.")
            else:
                st.error(r["error"])


# ─── TEACHER VIEW ─────────────────────────────────────────────────────────────

def make_gauge(score: float) -> go.Figure:
    color = GREEN if score > 70 else ORANGE if score > 40 else RED
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score,
        number={"suffix": "%", "font": {"size": 38, "color": color}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#334", "tickfont": {"color": MUTED}},
            "bar": {"color": color, "thickness": 0.3},
            "bgcolor": CARD_BG, "bordercolor": BORDER,
            "steps": [
                {"range": [0, 40], "color": RED_BG},
                {"range": [40, 70], "color": ORANGE_BG},
                {"range": [70, 100], "color": GREEN_BG},
            ],
        },
    ))
    fig.update_layout(paper_bgcolor=DARK_BG, plot_bgcolor=DARK_BG,
        font_color=CREAM, height=240, margin=dict(t=20, b=10, l=20, r=20))
    return fig


def show_teacher_view():
    with st.sidebar:
        st.markdown(f'<div style="text-align:center;margin-bottom:12px;">{render_logo()}</div>', unsafe_allow_html=True)
        st.divider()
        st.markdown(f'<span class="role-teacher">TEACHER</span>', unsafe_allow_html=True)
        st.markdown(f"**{st.session_state.full_name}**")
        st.caption(st.session_state.email)
        st.divider()
        refresh_rate = st.slider("Refresh (sec)", 2, 15, 4)
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            do_logout()

    render_topbar()

    session = get_active_session(st.session_state.user_id)

    if session is None and st.session_state.current_session_id is None:
        # ── No active session — show create form ──
        st.markdown(f"""
        <div class="privacy-ribbon">
            Create a class session and share the code with your students. You'll see their engagement in real time.
        </div>
        """, unsafe_allow_html=True)

        st.markdown(f'<div class="sec-title">Start a New Class Session</div>', unsafe_allow_html=True)
        with st.form("create_session"):
            session_name = st.text_input("Class Name", placeholder="e.g. Biology 101 - Period 2")
            create = st.form_submit_button("Create Session", use_container_width=True, type="primary")
        if create and session_name:
            with st.spinner("Creating session..."):
                r = create_session(st.session_state.user_id, session_name)
            if r["success"]:
                st.session_state.current_session_id = r["session_id"]
                st.session_state.current_session_code = r["session_code"]
                st.session_state.current_session_name = session_name
                st.rerun()
            else:
                st.error(r["error"])
        return

    # ── Active session exists ──
    if session and not st.session_state.current_session_id:
        st.session_state.current_session_id = session["id"]
        st.session_state.current_session_code = session["session_code"]
        st.session_state.current_session_name = session["name"]

    sid = st.session_state.current_session_id
    code = st.session_state.current_session_code
    sname = st.session_state.current_session_name

    # Session header with code
    c1, c2 = st.columns([2, 1])
    with c1:
        st.markdown(f"""
        <div style="margin-bottom:12px;">
            <span style="color:{MUTED};font-size:0.85rem;text-transform:uppercase;letter-spacing:0.08em;">
                Active Session
            </span><br>
            <span style="color:{CREAM};font-size:1.4rem;font-weight:800;">{sname}</span>
        </div>
        """, unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="session-code">{code}</div>', unsafe_allow_html=True)
        st.caption("Share this code with your students")

    st.divider()

    # End session button
    col_end, _ = st.columns([1, 3])
    with col_end:
        if st.button("End Session", type="secondary", use_container_width=True):
            end_session(sid)
            st.session_state.current_session_id = None
            st.session_state.current_session_code = None
            st.session_state.current_session_name = None
            st.rerun()

    # Fetch students in this session
    students = get_session_students(sid)

    if not students:
        st.markdown(f"""
        <div style="background:{CARD_BG};border-radius:14px;padding:40px;border:1px solid {BORDER};
                    text-align:center;margin-top:20px;">
            <p style="color:{MUTED};font-size:1.1rem;">
                Waiting for students to join with code <b style="color:{GREEN};">{code}</b>
            </p>
        </div>
        """, unsafe_allow_html=True)
        time.sleep(refresh_rate)
        st.rerun()
        return

    # ── Student cards grid ──
    st.markdown(f'<div class="sec-title">Students in Class ({len(students)})</div>', unsafe_allow_html=True)

    num_cols = min(len(students), 3)
    cols = st.columns(num_cols)

    for i, stu in enumerate(students):
        name = stu["full_name"]
        score = stu["score"]
        reasons = stu.get("reasons", [])
        fake = stu.get("fake_video", False)

        # Check freshness
        is_live = False
        if stu.get("last_update"):
            try:
                ts = stu["last_update"].replace("Z", "").split("+")[0]
                age = (datetime.utcnow() - datetime.fromisoformat(ts)).total_seconds()
                is_live = age < 30
            except Exception:
                pass

        with cols[i % num_cols]:
            if fake and is_live:
                badge = f'<div class="score-box sc-fake" style="font-size:1.5rem;padding:10px;">FAKE {score}%</div>'
                status_label = f'<span style="color:{PURPLE};font-weight:700;">Spoofing Detected</span>'
            elif is_live and score is not None:
                badge = score_badge_html(score, "1.5rem")
                if score > 70:
                    status_label = f'<span style="color:{GREEN};font-weight:600;">Attentive</span>'
                elif score > 40:
                    status_label = f'<span style="color:{ORANGE};font-weight:600;">Distracted</span>'
                else:
                    status_label = f'<span style="color:{RED};font-weight:600;">Not Engaged</span>'
            else:
                badge = '<div class="score-box sc-off" style="font-size:1.3rem;padding:10px;">Waiting...</div>'
                status_label = f'<span style="color:#555;">Not yet active</span>'

            dot_color = GREEN if is_live else "#555"
            reasons_html = ""
            if reasons and is_live:
                for r in reasons[:2]:
                    reasons_html += f'<div class="reason-chip" style="font-size:0.78rem;padding:5px 10px;margin-top:4px;">{r}</div>'

            st.markdown(f"""
            <div class="stu-card">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                    <div class="stu-name">{name}</div>
                    <span style="color:{dot_color};font-size:0.7rem;">&#9679;
                        <span style="font-size:0.75rem;color:{MUTED};">{"Live" if is_live else "Offline"}</span>
                    </span>
                </div>
                {badge}
                <div style="margin-top:6px;font-size:0.82rem;">{status_label}</div>
                {reasons_html}
            </div>
            """, unsafe_allow_html=True)

    st.divider()

    # ── Detailed view for selected student ──
    st.markdown(f'<div class="sec-title">Detailed View</div>', unsafe_allow_html=True)
    stu_map = {s["student_id"]: s["full_name"] for s in students}
    selected = st.selectbox("Select student", list(stu_map.keys()), format_func=lambda x: stu_map[x])

    if selected:
        logs = get_session_engagement(sid, selected, limit=150)
        if logs:
            latest = logs[0]
            c_g, c_r = st.columns([1.5, 1])
            with c_g:
                st.plotly_chart(make_gauge(latest["score"]), use_container_width=True)
            with c_r:
                st.markdown(f'<div class="sec-title">Status</div>', unsafe_allow_html=True)
                for r in latest.get("reasons", []):
                    st.markdown(f'<div class="reason-chip">{r}</div>', unsafe_allow_html=True)
                if not latest.get("reasons"):
                    st.markdown(f'<div style="background:{GREEN_BG};border:1px solid {GREEN_DARK};border-radius:10px;padding:12px;color:{GREEN};font-weight:600;">Attentive</div>', unsafe_allow_html=True)
                if latest.get("fake_video"):
                    st.markdown(f'<div style="background:{PURPLE_BG};border:2px solid #6040B0;border-radius:10px;padding:12px;margin-top:8px;color:{PURPLE};font-weight:700;">Spoofing Alert: Fake video detected</div>', unsafe_allow_html=True)

            if len(logs) > 1:
                df = pd.DataFrame(logs)
                df["time"] = pd.to_datetime(df["created_at"])
                df = df.sort_values("time")
                fig = px.area(df, x="time", y="score",
                    title=f"Engagement History - {stu_map[selected]}",
                    color_discrete_sequence=[TEAL])
                fig.update_yaxes(range=[0, 100])
                fig.update_layout(paper_bgcolor=DARK_BG, plot_bgcolor=DARK_BG,
                    font_color=MUTED, height=280, margin=dict(t=40, b=10, l=10, r=10),
                    xaxis=dict(gridcolor="#1E2A2A"), yaxis=dict(gridcolor="#1E2A2A"))
                fig.update_traces(fillcolor="rgba(26,138,138,0.15)", line=dict(width=2.5))
                st.plotly_chart(fig, use_container_width=True)

            scores = [l["score"] for l in logs]
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Current", f"{latest['score']}%")
            s2.metric("Average", f"{sum(scores)//len(scores)}%")
            s3.metric("Lowest", f"{min(scores)}%")
            s4.metric("Data Points", len(scores))
        else:
            st.info(f"No engagement data yet for {stu_map[selected]}.")

    time.sleep(refresh_rate)
    st.rerun()


# ─── STUDENT VIEW ─────────────────────────────────────────────────────────────

def show_student_view():
    with st.sidebar:
        st.markdown(f'<div style="text-align:center;margin-bottom:12px;">{render_logo()}</div>', unsafe_allow_html=True)
        st.divider()
        st.markdown(f'<span class="role-student">STUDENT</span>', unsafe_allow_html=True)
        st.markdown(f"**{st.session_state.full_name}**")
        st.caption(st.session_state.email)
        st.divider()
        if st.button("Sign Out", use_container_width=True):
            if st.session_state.current_session_id:
                leave_session(st.session_state.current_session_id, st.session_state.user_id)
            do_logout()

    render_topbar()

    # Check if already in a session
    if st.session_state.current_session_id is None:
        # ── Join session page ──
        st.markdown(f"""
        <div class="privacy-ribbon">
            All processing happens locally on your device. No video or images are ever transmitted.
        </div>
        """, unsafe_allow_html=True)

        st.markdown(f"""
        <div style="background:{CARD_BG};border-radius:14px;padding:36px 28px;border:1px solid {BORDER};
                    text-align:center;max-width:500px;margin:30px auto;">
            <div style="font-size:2.4rem;margin-bottom:12px;">🎓</div>
            <p style="color:{CREAM};font-size:1.2rem;font-weight:700;margin-bottom:4px;">
                Join a Class Session
            </p>
            <p style="color:{MUTED};font-size:0.9rem;margin-bottom:20px;">
                Enter the session code provided by your teacher.<br>
                Your webcam will start automatically.
            </p>
        </div>
        """, unsafe_allow_html=True)

        c1, c2, c3 = st.columns([1, 1.2, 1])
        with c2:
            with st.form("join_session"):
                code_input = st.text_input("Session Code", placeholder="e.g. A7K3M2",
                    max_chars=6, help="6-character code from your teacher")
                join_btn = st.form_submit_button("Join Session", use_container_width=True, type="primary")

            if join_btn and code_input:
                with st.spinner("Joining session..."):
                    r = join_session(code_input, st.session_state.user_id)
                if r["success"]:
                    st.session_state.current_session_id = r["session_id"]
                    st.session_state.current_session_name = r["session_name"]
                    st.session_state.current_teacher_name = r["teacher_name"]

                    # Auto-start monitoring (headless — no OpenCV GUI window)
                    cmd = [
                        sys.executable, "-u",
                        os.path.join(ROOT, "student_client", "main.py"),
                        "--name", st.session_state.full_name,
                        "--student-id", st.session_state.user_id,
                        "--session-id", r["session_id"],
                        "--headless",
                    ]
                    os.makedirs(DATA_DIR, exist_ok=True)
                    st.session_state.monitor_process = subprocess.Popen(
                        cmd,
                        stderr=open(os.path.join(DATA_DIR, "monitor_stderr.log"), "w"),
                        stdout=open(os.path.join(DATA_DIR, "monitor_stdout.log"), "w"),
                    )
                    st.rerun()
                else:
                    st.error(r["error"])
        return

    # ── In a session — show live feed + score ──
    # Auto-restart monitoring subprocess if it died
    proc = st.session_state.get("monitor_process")
    if proc is None or proc.poll() is not None:
        # Log error from previous crash if any
        if proc is not None and proc.poll() is not None:
            try:
                err = proc.stderr.read() if proc.stderr else ""
                if err:
                    st.warning(f"Monitor process exited (code {proc.returncode}): {err[:300]}")
            except Exception:
                pass

        log_file = os.path.join(DATA_DIR, "monitor_stderr.log")
        cmd = [
            sys.executable, "-u",
            os.path.join(ROOT, "student_client", "main.py"),
            "--name", st.session_state.full_name,
            "--student-id", st.session_state.user_id,
            "--session-id", st.session_state.current_session_id,
            "--headless",
        ]
        st.session_state.monitor_process = subprocess.Popen(
            cmd,
            stderr=open(log_file, "w"),
            stdout=open(os.path.join(DATA_DIR, "monitor_stdout.log"), "w"),
        )

    sname = st.session_state.current_session_name
    tname = st.session_state.current_teacher_name or "Teacher"

    st.markdown(f"""
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
        <div>
            <span style="color:{MUTED};font-size:0.82rem;text-transform:uppercase;">In Session</span><br>
            <span style="color:{CREAM};font-size:1.3rem;font-weight:800;">{sname}</span>
            <span style="color:{MUTED};font-size:0.88rem;margin-left:12px;">by {tname}</span>
        </div>
        <div style="background:{GREEN_BG};border:1px solid {GREEN_DARK};border-radius:10px;padding:6px 16px;">
            <span style="color:{GREEN};font-weight:700;font-size:0.88rem;">Monitoring Active</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown(f"""
    <div class="privacy-ribbon">
        Your webcam is being analysed locally. Only engagement scores are shared with your teacher.
    </div>
    """, unsafe_allow_html=True)

    # ── Leave Session button — always visible at top ──
    if st.button("🛑 Leave Session", type="primary", use_container_width=True):
        proc = st.session_state.get("monitor_process")
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
        leave_session(st.session_state.current_session_id, st.session_state.user_id)
        st.session_state.current_session_id = None
        st.session_state.current_session_name = None
        st.session_state.current_teacher_name = None
        st.session_state.monitor_process = None
        try:
            os.remove(FRAME_PATH)
        except Exception:
            pass
        try:
            os.remove(SESSION_JSON)
        except Exception:
            pass
        st.rerun()

    # ── Show any subprocess errors ──
    stderr_log = os.path.join(DATA_DIR, "monitor_stderr.log")
    if os.path.exists(stderr_log):
        try:
            with open(stderr_log, "r") as f:
                err_text = f.read().strip()
            if err_text and len(err_text) > 5:
                with st.expander("⚠️ Monitor process log (click to expand)"):
                    st.code(err_text[-500:], language="text")
        except Exception:
            pass

    col_feed, col_stats = st.columns([1.6, 1])

    with col_feed:
        st.markdown(f'<div class="sec-title">Live Camera Feed</div>', unsafe_allow_html=True)
        frame_placeholder = st.empty()
        if os.path.exists(FRAME_PATH):
            try:
                age = time.time() - os.path.getmtime(FRAME_PATH)
                if age < 30:
                    frame_placeholder.image(FRAME_PATH, use_container_width=True)
                else:
                    frame_placeholder.info("Camera feed is stale. Restarting monitor...")
            except Exception:
                frame_placeholder.info("Waiting for camera feed...")
        else:
            frame_placeholder.info("Starting webcam... feed will appear in a moment.")

    with col_stats:
        st.markdown(f'<div class="sec-title">Your Engagement</div>', unsafe_allow_html=True)
        try:
            with open(SESSION_JSON, "r") as f:
                data = json.load(f)
            score = data.get("current_score", 0)
            st.markdown(score_badge_html(score), unsafe_allow_html=True)

            if score > 70:
                lbl, lc = "Attentive", GREEN
            elif score > 40:
                lbl, lc = "Distracted", ORANGE
            else:
                lbl, lc = "Not Engaged", RED
            st.markdown(f'<div style="text-align:center;margin-top:8px;font-weight:700;color:{lc};">{lbl}</div>', unsafe_allow_html=True)

            reasons = data.get("reasons", [])
            if reasons:
                st.markdown(f'<br><div class="sec-title">Feedback</div>', unsafe_allow_html=True)
                for r in reasons:
                    st.markdown(f'<div class="reason-chip">{r}</div>', unsafe_allow_html=True)

            alerts = data.get("alerts", [])
            if alerts:
                st.markdown(f'<br><div class="sec-title">Alerts</div>', unsafe_allow_html=True)
                for a in alerts[-3:]:
                    st.markdown(f'<div class="alert-chip">{a}</div>', unsafe_allow_html=True)

            hist = data.get("history", [])
            if len(hist) > 2:
                df = pd.DataFrame(hist[-60:])
                df["time"] = pd.to_datetime(df["time"], unit="s")
                fig = px.area(df, x="time", y="score", color_discrete_sequence=[TEAL])
                fig.update_yaxes(range=[0, 100])
                fig.update_layout(
                    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                    font_color=MUTED, height=160,
                    margin=dict(t=8, b=8, l=8, r=8),
                    xaxis=dict(showticklabels=False, showgrid=False, title=""),
                    yaxis=dict(showgrid=False, title=""), showlegend=False)
                fig.update_traces(fillcolor="rgba(26,138,138,0.2)", line=dict(width=2))
                st.plotly_chart(fig, use_container_width=True)

        except (FileNotFoundError, json.JSONDecodeError):
            st.info("Starting up... data will appear in a moment.")

    # Auto-refresh every 2 seconds to update camera feed and engagement data
    time.sleep(2)
    st.rerun()


# ─── Router ───────────────────────────────────────────────────────────────────
if not st.session_state.logged_in:
    show_login_page()
elif st.session_state.role == "student":
    show_student_view()
elif st.session_state.role == "teacher":
    show_teacher_view()
else:
    st.error("Unknown role. Please sign out and register again.")
