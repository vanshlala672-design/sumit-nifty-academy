import base64
import hashlib
import random
import sqlite3
import urllib.parse
from datetime import datetime, timedelta

import plotly.graph_objects as go
import requests
import streamlit as st

# ==========================================
# 0. SECRETS & APPROVAL CONFIG
# ==========================================
APP_BASE_URL = "https://sumit-nifty.streamlit.app"
ADMIN_WHATSAPP = st.secrets.get("OWNER_PHONE", "919454590377")
ADMIN_SECRET_KEY = st.secrets.get("ADMIN_SECRET", "SUMIT_PRO_99")
TEXTMEBOT_API_KEY = st.secrets.get("TEXTMEBOT_API_KEY", "")

DB_FILE = "nifty_academy.db"

NAV_ITEMS = [
    "📊 Market Terminal & Speedometer",
    "🎬 Video Lessons & Knowledge Hub",
    "🎮 Paper Trading Simulator",
    "💎 Upgrade to Pro (QR Scan)",
    "🛠️ Owner Studio & Login Logs",
]


def get_db():
    return sqlite3.connect(DB_FILE, check_same_thread=False)


def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT,
            password_hash TEXT,
            role TEXT DEFAULT 'student',
            is_pro INTEGER DEFAULT 0,
            virtual_balance REAL DEFAULT 1000000.0,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS login_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            login_time TEXT,
            status TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            category TEXT,
            description TEXT,
            video_url TEXT,
            tier TEXT,
            likes INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lesson_id INTEGER,
            username TEXT,
            comment_text TEXT,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS paper_trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            symbol TEXT,
            side TEXT,
            qty INTEGER,
            entry_price REAL,
            status TEXT,
            pnl REAL DEFAULT 0.0,
            timestamp TEXT
        )
    """)

    c.execute(
        """
        INSERT OR IGNORE INTO users (username, email, password_hash, role, is_pro, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "admin",
            "owner@niftyalpha.in",
            hash_pw("admin123"),
            "admin",
            1,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )

    c.execute("SELECT COUNT(*) FROM lessons")
    if c.fetchone()[0] == 0:
        starter_lessons = [
            (
                "Nifty 50 Basics: How Index Movement Works",
                "Beginner Basics",
                "Understand lot sizes, tick values, and how top 50 stocks drive Nifty.",
                "https://youtube.com",
                "FREE",
                42,
            ),
            (
                "Support & Resistance Masterclass on 15-Min TF",
                "Price Action",
                "Identify institutional order blocks and avoid retail fakeouts.",
                "https://youtube.com",
                "FREE",
                89,
            ),
            (
                "PRO: 9:20 AM Nifty Option Buying Gamma Scalping",
                "Pro Options",
                "Exact entry, stop-loss, and trailing rules for expiry day momentum.",
                "https://youtube.com",
                "PAID",
                156,
            ),
            (
                "PRO: Institutional OI Data & PCR Decoding",
                "Option Chain",
                "How to read Open Interest traps and operator positioning live.",
                "https://youtube.com",
                "PAID",
                210,
            ),
        ]
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        for title, cat, desc, url, tier, likes in starter_lessons:
            c.execute(
                """
                INSERT INTO lessons (title, category, description, video_url, tier, likes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (title, cat, desc, url, tier, likes, now_str),
            )

    conn.commit()
    conn.close()


def log_login_attempt(username: str, status: str):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO login_logs (username, login_time, status) VALUES (?, ?, ?)",
        (username, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), status),
    )
    conn.commit()
    conn.close()


def build_approval_links(username: str):
    q_user = urllib.parse.quote(username)
    q_key = urllib.parse.quote(str(ADMIN_SECRET_KEY))
    approve_link = f"{APP_BASE_URL}/?action=approve&user={q_user}&key={q_key}"
    deny_link = f"{APP_BASE_URL}/?action=deny&user={q_user}&key={q_key}"
    return approve_link, deny_link


def notify_owner_on_verify(username, u_email, user_phone, pay_status, utr_ref) -> bool:
    approve_link, deny_link = build_approval_links(username)
    message = (
        "🔔 *Pro Verification Alert - Sumit Nifty*\n"
        f"User: {username}\n"
        f"Email: {u_email}\n"
        f"Phone: {user_phone}\n"
        f"Status: {pay_status}\n"
        f"UTR: {utr_ref}\n\n"
        f"✅ *Approve:*\n{approve_link}\n\n"
        f"❌ *Deny:*\n{deny_link}"
    )

    if not TEXTMEBOT_API_KEY:
        return False

    encoded_msg = urllib.parse.quote(message)
    url = (
        f"https://api.textmebot.com/send.php"
        f"?recipient={urllib.parse.quote(str(ADMIN_WHATSAPP))}"
        f"&apikey={urllib.parse.quote(str(TEXTMEBOT_API_KEY))}"
        f"&text={encoded_msg}"
    )
    try:
        resp = requests.get(url, timeout=10)
        return resp.ok
    except Exception:
        return False


def build_whatsapp_approval_link(username, email, phone, payment_status, utr_ref) -> str:
    approve_link, deny_link = build_approval_links(username)
    wa_message = (
        "🔔 *PRO ACCESS REQUEST*\n"
        f"👤 *User:* {username}\n"
        f"📧 *Email:* {email}\n"
        f"📱 *Phone:* {phone}\n"
        f"💰 *Status:* {payment_status}\n"
        f"🧾 *UTR/Ref:* {utr_ref}\n\n"
        f"✅ *APPROVE:*\n{approve_link}\n\n"
        f"❌ *DENY:*\n{deny_link}"
    )
    return f"https://wa.me/{ADMIN_WHATSAPP}?text={urllib.parse.quote(wa_message)}"


# ==========================================
# 1. PAGE CONFIG & CREATIVE DARK UI
# ==========================================
st.set_page_config(
    page_title="NIFTY ALPHA ACADEMY | Trading Hub",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .stApp {
            background: #060913;
            color: #e2e8f0;
            font-family: 'Inter', sans-serif;
        }
        [data-testid="stSidebar"] {
            background-color: #0b1120;
            border-right: 1px solid #1e293b;
        }
        section[data-testid="stSidebar"] .stRadio > div[role="radiogroup"] {
            gap: 8px;
        }
        section[data-testid="stSidebar"] .stRadio label {
            background: rgba(15, 23, 42, 0.72);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 12px;
            padding: 11px 14px;
            margin: 0;
            cursor: pointer;
            transition: all 0.18s ease;
            width: 100%;
        }
        section[data-testid="stSidebar"] .stRadio label > div:first-child {
            display: none;
        }
        section[data-testid="stSidebar"] .stRadio label:hover {
            border-color: rgba(56, 189, 248, 0.55);
            background: rgba(30, 41, 59, 0.85);
            transform: translateX(3px);
        }
        section[data-testid="stSidebar"] .stRadio label[data-checked="true"],
        section[data-testid="stSidebar"] .stRadio label:has(input:checked) {
            background: linear-gradient(90deg, rgba(56, 189, 248, 0.20), rgba(15, 23, 42, 0.95));
            border-color: #38bdf8;
            box-shadow: inset 3px 0 0 #38bdf8, 0 6px 18px rgba(2, 132, 199, 0.18);
        }
        .sidebar-brand {
            background: linear-gradient(135deg, rgba(56, 189, 248, 0.14), rgba(245, 158, 11, 0.08));
            border: 1px solid rgba(56, 189, 248, 0.28);
            border-radius: 14px;
            padding: 14px;
            margin-bottom: 14px;
        }
        .sidebar-user {
            font-size: 15px;
            font-weight: 700;
            color: #f8fafc;
            margin-bottom: 6px;
        }
        .pill-owner {
            display: inline-block;
            background: linear-gradient(90deg, #f59e0b, #fbbf24);
            color: #090d16;
            font-size: 11px;
            font-weight: 800;
            padding: 3px 9px;
            border-radius: 999px;
        }
        .pill-pro {
            display: inline-block;
            background: linear-gradient(90deg, #38bdf8, #0284c7);
            color: #041019;
            font-size: 11px;
            font-weight: 800;
            padding: 3px 9px;
            border-radius: 999px;
        }
        .pill-free {
            display: inline-block;
            background: rgba(16, 185, 129, 0.18);
            border: 1px solid rgba(16, 185, 129, 0.45);
            color: #6ee7b7;
            font-size: 11px;
            font-weight: 700;
            padding: 3px 9px;
            border-radius: 999px;
        }
        .nav-section-label {
            font-size: 11px;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: #64748b;
            font-weight: 700;
            margin: 10px 0 8px 2px;
        }
        .pro-card {
            background: rgba(15, 23, 42, 0.85);
            border: 1px solid rgba(56, 189, 248, 0.25);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 16px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
        }
        .pro-badge {
            background: linear-gradient(90deg, #f59e0b, #d97706);
            color: #000000;
            font-weight: 800;
            padding: 3px 10px;
            border-radius: 20px;
            font-size: 11px;
        }
        .free-badge {
            background: linear-gradient(90deg, #10b981, #059669);
            color: #ffffff;
            font-weight: 700;
            padding: 3px 10px;
            border-radius: 20px;
            font-size: 11px;
        }
        div[data-testid="stMetric"] {
            background-color: #0f172a;
            border: 1px solid #1e293b;
            padding: 15px;
            border-radius: 10px;
        }
        header[data-testid="stHeader"] { background: transparent !important; }
        #MainMenu, footer, .stDeployButton, [data-testid="stDecoration"],
        .viewerBadge_container__1QSob, [data-testid="manage-app-button"] {
            display: none !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

init_db()

# ==========================================
# 2. ONE-TAP QUERY APPROVAL HANDLER
# ==========================================
params = st.query_params
if "action" in params and "user" in params and params.get("key") == ADMIN_SECRET_KEY:
    target_user = params["user"]
    act = params["action"]
    conn = get_db()
    c = conn.cursor()
    if act in ("approve", "allow"):
        c.execute("UPDATE users SET is_pro = 1 WHERE username = ?", (target_user,))
        conn.commit()
        conn.close()
        st.success(f"✅ APPROVED: Pro Access GRANTED to @{target_user}!")
        st.stop()
    elif act == "deny":
        c.execute("UPDATE users SET is_pro = -1 WHERE username = ?", (target_user,))
        conn.commit()
        conn.close()
        st.error(f"❌ DENIED: Pro Access BLOCKED for @{target_user}.")
        st.stop()

# ==========================================
# 3. SESSION STATE & LIVE APPROVAL WATCHER
# ==========================================
st.session_state.setdefault("logged_in", False)
st.session_state.setdefault("username", None)
st.session_state.setdefault("role", "student")
st.session_state.setdefault("is_pro", 0)
st.session_state.setdefault("waiting_approval", False)
st.session_state.setdefault("nifty_price", 24350.50)
st.session_state.setdefault("nav_page", NAV_ITEMS[0])


def sync_nav_from_bar():
    st.session_state.nav_page = st.session_state.top_nav_bar
    st.session_state.sidebar_nav_radio = st.session_state.top_nav_bar


def sync_nav_from_sidebar():
    st.session_state.nav_page = st.session_state.sidebar_nav_radio
    st.session_state.top_nav_bar = st.session_state.sidebar_nav_radio


@st.fragment(run_every=3)
def watch_approval_status():
    if not st.session_state.get("waiting_approval") or not st.session_state.get("username"):
        return

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT is_pro FROM users WHERE username = ?", (st.session_state.username,))
    row = c.fetchone()
    conn.close()

    status_val = row[0] if row else 0
    if status_val == 1:
        st.session_state.waiting_approval = False
        st.session_state.is_pro = 1
        st.balloons()
        st.toast("🎉 Admin Approved! Pro Unlocked!", icon="✅")
        st.rerun()
    elif status_val == -1:
        st.session_state.waiting_approval = False
        st.session_state.is_pro = -1
        st.toast("❌ Verification Request Denied by Admin", icon="🚫")
        st.error("❌ Your verification request was denied by the Admin.")
    else:
        st.info("⏳ Waiting for Admin verification... This box checks automatically.")


# ==========================================
# 4. AUTH PORTAL
# ==========================================
def render_auth_portal():
    _, col2, _ = st.columns([1, 1.4, 1])
    with col2:
        st.markdown(
            """
            <div style='text-align:center; padding: 20px 0;'>
                <h1 style='color:#38bdf8; margin-bottom:0;'>⚡ NIFTY ALPHA ACADEMY</h1>
                <p style='color:#94a3b8;'>Institutional Price Action • Live Simulator • Structured Mentorship</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        tab_login, tab_signup = st.tabs(["🔐 Member Login", "📝 Create Free Account"])

        with tab_login:
            with st.form("login_form"):
                u_name = st.text_input("Username")
                p_word = st.text_input("Password", type="password")
                if st.form_submit_button("Enter Trading Terminal", use_container_width=True, type="primary"):
                    conn = get_db()
                    c = conn.cursor()
                    c.execute(
                        "SELECT username, role, is_pro FROM users WHERE username=? AND password_hash=?",
                        (u_name.strip(), hash_pw(p_word)),
                    )
                    user = c.fetchone()
                    conn.close()
                    if user:
                        log_login_attempt(user[0], "SUCCESS")
                        st.session_state.logged_in = True
                        st.session_state.username = user[0]
                        st.session_state.role = user[1]
                        st.session_state.is_pro = user[2]
                        st.rerun()
                    else:
                        log_login_attempt(u_name.strip() or "UNKNOWN", "FAILED")
                        st.error("Invalid credentials. Try again or create an account.")
            st.caption("Owner Demo Login: `admin` / `admin123`")

        with tab_signup:
            with st.form("signup_form"):
                new_user = st.text_input("Choose Username")
                new_email = st.text_input("Email Address")
                new_pass = st.text_input("Create Password", type="password")
                conf_pass = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Register & Get ₹10,00,000 Paper Capital", use_container_width=True):
                    if len(new_user.strip()) < 3 or len(new_pass) < 4:
                        st.warning("Username must be 3+ chars and password 4+ chars.")
                    elif new_pass != conf_pass:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            conn = get_db()
                            c = conn.cursor()
                            c.execute(
                                """
                                INSERT INTO users (username, email, password_hash, role, is_pro, created_at)
                                VALUES (?, ?, ?, 'student', 0, ?)
                                """,
                                (
                                    new_user.strip(),
                                    new_email.strip(),
                                    hash_pw(new_pass),
                                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                ),
                            )
                            conn.commit()
                            conn.close()
                            st.success("Account created! Switch to the Login tab to enter.")
                        except sqlite3.IntegrityError:
                            st.error("Username already taken. Please pick another.")


if not st.session_state.logged_in:
    render_auth_portal()
    st.stop()


# ==========================================
# 5. CHART & SPEEDOMETER HELPERS
# ==========================================
def generate_nifty_ohlc(base_price):
    rng = random.Random(42)
    times = [datetime.now() - timedelta(minutes=15 * i) for i in range(40)][::-1]
    closes = [base_price - 120.0]
    for _ in range(39):
        closes.append(round(closes[-1] + rng.uniform(-22.0, 26.0), 2))
    closes[-1] = base_price

    opens, highs, lows, ema20 = [], [], [], []
    alpha = 2 / (10 + 1)
    for i, close_val in enumerate(closes):
        open_val = closes[i - 1] if i > 0 else round(close_val - 8.0, 2)
        high_val = round(max(open_val, close_val) + rng.uniform(5.0, 20.0), 2)
        low_val = round(min(open_val, close_val) - rng.uniform(5.0, 20.0), 2)
        opens.append(open_val)
        highs.append(high_val)
        lows.append(low_val)
        ema20.append(close_val if i == 0 else round(close_val * alpha + ema20[-1] * (1 - alpha), 2))
    return times, opens, highs, lows, closes, ema20


def render_speedometer(sentiment_score):
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=sentiment_score,
            domain={"x": [0, 1], "y": [0, 1]},
            title={"text": "NIFTY PROFIT / LOSS MOMENTUM METER", "font": {"size": 15, "color": "#e2e8f0"}},
            delta={"reference": 50, "increasing": {"color": "#10b981"}, "decreasing": {"color": "#ef4444"}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#94a3b8"},
                "bar": {"color": "#38bdf8"},
                "bgcolor": "#0f172a",
                "borderwidth": 2,
                "bordercolor": "#334155",
                "steps": [
                    {"range": [0, 35], "color": "rgba(239, 68, 68, 0.45)"},
                    {"range": [35, 65], "color": "rgba(245, 158, 11, 0.35)"},
                    {"range": [65, 100], "color": "rgba(16, 185, 129, 0.45)"},
                ],
                "threshold": {"line": {"color": "white", "width": 4}, "thickness": 0.75, "value": sentiment_score},
            },
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e2e8f0"},
        height=290,
        margin=dict(l=20, r=20, t=50, b=10),
    )
    return fig


# ==========================================
# 6. CREATIVE SIDEBAR & TOP PILL SWITCHER
# ==========================================
if "sidebar_nav_radio" not in st.session_state:
    st.session_state.sidebar_nav_radio = st.session_state.nav_page
if "top_nav_bar" not in st.session_state:
    st.session_state.top_nav_bar = st.session_state.nav_page

with st.sidebar:
    if st.session_state.role == "admin":
        badge_html = '<span class="pill-owner">👑 OWNER / ADMIN</span>'
    elif st.session_state.is_pro == 1:
        badge_html = '<span class="pill-pro">⭐ PRO MEMBER</span>'
    else:
        badge_html = '<span class="pill-free">🌱 FREE LEARNER</span>'

    st.markdown(
        f"""
        <div class="sidebar-brand">
            <div class="sidebar-user">👤 {st.session_state.username}</div>
            {badge_html}
        </div>
        <div class="nav-section-label">Command Deck</div>
        """,
        unsafe_allow_html=True,
    )

    st.radio(
        "Command Deck",
        NAV_ITEMS,
        key="sidebar_nav_radio",
        on_change=sync_nav_from_sidebar,
        label_visibility="collapsed",
    )

    st.markdown('<div class="nav-section-label">Mentor Channels</div>', unsafe_allow_html=True)
    c_yt, c_ig = st.columns(2)
    with c_yt:
        st.link_button("📺 YouTube", "https://youtube.com", use_container_width=True)
    with c_ig:
        st.link_button("📸 Reels", "https://instagram.com", use_container_width=True)
    st.link_button("✈️ Telegram Community", "https://telegram.org", use_container_width=True)

    st.divider()
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.logged_in = False
        st.session_state.waiting_approval = False
        st.rerun()

st.segmented_control(
    "Workspace Views",
    NAV_ITEMS,
    key="top_nav_bar",
    on_change=sync_nav_from_bar,
    label_visibility="collapsed",
)
nav = st.session_state.nav_page

# ==========================================
# 7. PAGES
# ==========================================
if nav == "📊 Market Terminal & Speedometer":
    st.markdown("## 📈 Live Nifty 50 Command Center")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("NIFTY 50 SPOT", f"₹{st.session_state.nifty_price:,.2f}", "+142.80 (+0.59%)")
    c2.metric("INDIA VIX", "13.45", "-4.12% (Low Volatility)")
    c3.metric("PCR (PUT-CALL RATIO)", "1.18", "Bullish Support")
    c4.metric("MARKET BIAS", "PROFIT ZONE", "Buy on Dips")

    col_chart, col_meter = st.columns([1.6, 1])
    with col_chart:
        timeframe = st.selectbox("Chart Timeframe", ["15 Min Intraday", "5 Min Scalping", "1 Hour Swing"])
        times, opens, highs, lows, closes, ema20 = generate_nifty_ohlc(st.session_state.nifty_price)
        fig_candle = go.Figure()
        fig_candle.add_trace(
            go.Candlestick(
                x=times,
                open=opens,
                high=highs,
                low=lows,
                close=closes,
                name="NIFTY 50",
                increasing_line_color="#10b981",
                decreasing_line_color="#ef4444",
            )
        )
        fig_candle.add_trace(go.Scatter(x=times, y=ema20, mode="lines", name="20 EMA", line=dict(color="#38bdf8", width=2)))
        fig_candle.update_layout(
            title=f"NIFTY 50 Live Price Action ({timeframe})",
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.5)",
            xaxis_rangeslider_visible=False,
            height=420,
            margin=dict(l=10, r=10, t=40, b=10),
        )
        st.plotly_chart(fig_candle, use_container_width=True)

    with col_meter:
        sentiment = st.slider("Simulate Market Momentum Score", 0, 100, 74)
        st.plotly_chart(render_speedometer(sentiment), use_container_width=True)
        if sentiment >= 65:
            st.success("🟢 **PROFIT ZONE:** Buyers in control. Look for bullish breakouts above VWAP.")
        elif sentiment >= 35:
            st.warning("🟡 **NEUTRAL ZONE:** Sideways consolidation. Avoid overtrading.")
        else:
            st.error("🔴 **LOSS / DANGER ZONE:** Heavy selling pressure. Protect capital.")

elif nav == "🎬 Video Lessons & Knowledge Hub":
    st.markdown("## 🎓 Nifty Trading Video Library & Lessons")
    s_col1, s_col2 = st.columns([2, 1])
    search_q = s_col1.text_input("🔍 Search lessons, strategies, or keywords...")
    tier_filter = s_col2.selectbox("Filter Access Level", ["All Lessons", "FREE Only", "PRO (Paid) Only"])

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, title, category, description, video_url, tier, likes, created_at FROM lessons ORDER BY id DESC")
    rows = c.fetchall()
    conn.close()

    for l_id, l_title, l_cat, l_desc, l_url, l_tier, l_likes, l_created in rows:
        if search_q and search_q.lower() not in f"{l_title} {l_desc}".lower():
            continue
        if tier_filter == "FREE Only" and l_tier != "FREE":
            continue
        if tier_filter == "PRO (Paid) Only" and l_tier != "PAID":
            continue

        st.markdown('<div class="pro-card">', unsafe_allow_html=True)
        badge_html = '<span class="free-badge">FREE LESSON</span>' if l_tier == "FREE" else '<span class="pro-badge">🔒 PRO EXCLUSIVE</span>'
        st.markdown(f"### {l_title} &nbsp; {badge_html}", unsafe_allow_html=True)
        st.caption(f"Category: **{l_cat}** • Published: {l_created}")
        st.write(l_desc)

        has_access = (l_tier == "FREE") or (st.session_state.is_pro == 1) or (st.session_state.role == "admin")
        if has_access:
            st.video(l_url)
        else:
            st.warning("🔒 **Advanced Strategy Locked:** Reserved for Pro Members.")

        b1, b2, _ = st.columns([1, 1, 4])
        if b1.button(f"👍 Like ({l_likes})", key=f"like_{l_id}"):
            conn = get_db()
            c = conn.cursor()
            c.execute("UPDATE lessons SET likes = likes + 1 WHERE id = ?", (l_id,))
            conn.commit()
            conn.close()
            st.rerun()

        with b2.popover("🔗 Share"):
            st.code(l_url, language="text")

        with st.expander("💬 Student Discussions & Comments"):
            conn = get_db()
            c = conn.cursor()
            c.execute("SELECT username, comment_text, created_at FROM comments WHERE lesson_id = ? ORDER BY id DESC", (l_id,))
            comments = c.fetchall()
            conn.close()
            for c_user, c_text, c_time in comments:
                st.markdown(f"**@{c_user}** *({c_time})*: {c_text}")
            new_comment = st.text_input("Add a comment or question...", key=f"c_in_{l_id}")
            if st.button("Post Comment", key=f"c_btn_{l_id}") and new_comment.strip():
                conn = get_db()
                c = conn.cursor()
                c.execute(
                    "INSERT INTO comments (lesson_id, username, comment_text, created_at) VALUES (?, ?, ?, ?)",
                    (l_id, st.session_state.username, new_comment.strip(), datetime.now().strftime("%Y-%m-%d %H:%M")),
                )
                conn.commit()
                conn.close()
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

elif nav == "🎮 Paper Trading Simulator":
    st.markdown("## 🎮 Risk-Free Nifty 50 Paper Trading Desk")
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT virtual_balance FROM users WHERE username = ?", (st.session_state.username,))
    res = c.fetchone()
    balance = res[0] if res else 1000000.0
    conn.close()

    tick_col1, tick_col2, tick_col3 = st.columns(3)
    tick_col1.metric("Virtual Margin Available", f"₹{balance:,.2f}")
    tick_col2.metric("Live Nifty 50 Price", f"₹{st.session_state.nifty_price:,.2f}")
    if tick_col3.button("🔄 Simulate Next Market Tick", use_container_width=True):
        st.session_state.nifty_price = round(st.session_state.nifty_price + random.uniform(-35.0, 40.0), 2)
        st.rerun()

    st.markdown('<div class="pro-card">', unsafe_allow_html=True)
    st.subheader("⚡ Place Simulated Nifty Order (1 Lot = 25 Qty)")
    o1, o2, o3, o4 = st.columns(4)
    instrument = o1.selectbox("Contract", ["NIFTY 24400 CE", "NIFTY 24300 PE", "NIFTY FUTURES"])
    side = o2.selectbox("Order Type", ["BUY (Long)", "SELL (Short)"])
    lots = o3.number_input("Lots", min_value=1, max_value=50, value=1)
    qty = lots * 25
    if o4.button("🚀 Execute Paper Trade", type="primary", use_container_width=True):
        conn = get_db()
        c = conn.cursor()
        c.execute(
            """
            INSERT INTO paper_trades (username, symbol, side, qty, entry_price, status, timestamp)
            VALUES (?, ?, ?, ?, ?, 'OPEN', ?)
            """,
            (st.session_state.username, instrument, side, qty, st.session_state.nifty_price, datetime.now().strftime("%H:%M:%S")),
        )
        conn.commit()
        conn.close()
        st.success(f"Executed {side} {qty} Qty of {instrument} @ ₹{st.session_state.nifty_price:,.2f}")
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    st.subheader("📋 Active Paper Positions")
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, symbol, side, qty, entry_price FROM paper_trades WHERE username = ? AND status = 'OPEN'", (st.session_state.username,))
    open_trades = c.fetchall()
    conn.close()

    if not open_trades:
        st.info("No open positions. Place a paper trade above to practice!")
    else:
        for t_id, t_sym, t_side, t_qty, t_entry in open_trades:
            diff = st.session_state.nifty_price - t_entry
            if "SELL" in t_side:
                diff = -diff
            live_pnl = round(diff * t_qty, 2)
            p1, p2, p3, p4 = st.columns([2, 2, 2, 1])
            p1.write(f"**{t_sym}** ({t_side})")
            p2.write(f"Qty: {t_qty} | Entry: ₹{t_entry:,.2f}")
            pnl_color = "green" if live_pnl >= 0 else "red"
            p3.markdown(f"Live P&L: :{pnl_color}[**₹{live_pnl:,.2f}**]")
            if p4.button("Square Off", key=f"close_{t_id}"):
                conn = get_db()
                c = conn.cursor()
                c.execute("UPDATE paper_trades SET status = 'CLOSED', pnl = ? WHERE id = ?", (live_pnl, t_id))
                c.execute("UPDATE users SET virtual_balance = virtual_balance + ? WHERE username = ?", (live_pnl, st.session_state.username))
                conn.commit()
                conn.close()
                st.rerun()

elif nav == "💎 Upgrade to Pro (QR Scan)":
    st.markdown("## 💎 Unlock Advanced Nifty Pro Mentorship")
    col_qr, col_info = st.columns([1, 1.4])

    with col_qr:
        st.markdown('<div class="pro-card" style="text-align:center;">', unsafe_allow_html=True)
        st.subheader("📲 Scan UPI / Payment QR")
        try:
            with open("sumit_qr.png", "rb") as f:
                b64_qr = base64.b64encode(f.read()).decode()
            st.markdown(
                f'<img src="data:image/png;base64,{b64_qr}" width="240" style="border-radius:12px; border:2px solid #38bdf8;">'
                '<p style="color:#94a3b8; font-size:13px; margin-top:8px;">UPI: sumitsaxena1450@okicici</p>',
                unsafe_allow_html=True,
            )
        except FileNotFoundError:
            st.warning("QR image (`sumit_qr.png`) not found. Pay via UPI: `sumitsaxena1450@okicici`.")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_info:
        st.markdown('<div class="pro-card">', unsafe_allow_html=True)
        st.subheader("Verify & Unlock Pro Membership")
        st.markdown(
            """
            * ✅ **9:20 AM Gamma Scalping & Expiry Strategies**
            * ✅ **Live Option Chain & Open Interest Trap Decoding**
            * ✅ **Institutional Demand & Supply Zone Templates**
            """
        )
        st.divider()

        if st.session_state.is_pro == 1:
            st.success("🎉 **Approved!** Your Pro Membership is active.")
        else:
            user_phone = st.text_input("Your WhatsApp / Mobile Number", placeholder="e.g. 9876543210")
            pay_status = st.radio(
                "Payment Status",
                ["PAID (Completed UPI Scan)", "NOT PAID (Requesting Free/Demo Access)"],
                horizontal=True,
            )
            utr_ref = st.text_input("UPI Reference / UTR Number (if paid)", placeholder="e.g. 436512890123")

            if st.button("🔓 Verify & Unlock Pro", type="primary", use_container_width=True):
                if len(user_phone.strip()) >= 10:
                    conn = get_db()
                    c = conn.cursor()
                    c.execute("SELECT email FROM users WHERE username = ?", (st.session_state.username,))
                    row = c.fetchone()
                    u_email = row[0] if row else "N/A"
                    conn.close()

                    sent_api = notify_owner_on_verify(
                        st.session_state.username,
                        u_email,
                        user_phone.strip(),
                        pay_status,
                        utr_ref.strip() or "None",
                    )
                    wa_url = build_whatsapp_approval_link(
                        st.session_state.username,
                        u_email,
                        user_phone.strip(),
                        pay_status,
                        utr_ref.strip() or "None",
                    )
                    st.session_state.waiting_approval = True
                    if sent_api:
                        st.success("✅ Verification request sent via API! Waiting for Admin approval.")
                    else:
                        st.info("API key not configured—use the WhatsApp fallback link below to notify Admin.")
                    st.link_button("📲 Open WhatsApp Approval Link", wa_url, use_container_width=True)
                else:
                    st.error("Please enter a valid 10-digit mobile number.")

            watch_approval_status()
        st.markdown("</div>", unsafe_allow_html=True)

elif nav == "🛠️ Owner Studio & Login Logs":
    st.markdown("## 🛠️ Owner Command Studio & Database Analytics")
    if st.session_state.role != "admin":
        st.error("⛔ **Access Denied:** Only the Website Owner (`admin`) can upload lessons and view user login databases.")
        st.stop()

    tab_upload, tab_logs = st.tabs(["📤 Upload New Video Lesson", "📊 User Login Entry Database"])

    with tab_upload:
        with st.form("upload_lesson_form"):
            l_title = st.text_input("Lesson Title")
            l_cat = st.selectbox("Category", ["Beginner Basics", "Price Action", "Pro Options", "Option Chain", "Risk Management"])
            l_tier = st.radio("Access Partition", ["FREE", "PAID"], horizontal=True)
            l_url = st.text_input("Video URL (YouTube / Vimeo / Hosted MP4 Link)")
            l_desc = st.text_area("Lesson Summary & Key Takeaways")
            if st.form_submit_button("🚀 Publish Lesson Live", type="primary"):
                if l_title.strip() and l_url.strip():
                    conn = get_db()
                    c = conn.cursor()
                    c.execute(
                        """
                        INSERT INTO lessons (title, category, description, video_url, tier, likes, created_at)
                        VALUES (?, ?, ?, ?, ?, 0, ?)
                        """,
                        (l_title.strip(), l_cat, l_desc.strip(), l_url.strip(), l_tier, datetime.now().strftime("%Y-%m-%d %H:%M")),
                    )
                    conn.commit()
                    conn.close()
                    st.success(f"Published '{l_title}' under {l_tier} tier!")
                else:
                    st.warning("Please fill in at least the Title and Video URL.")

    with tab_logs:
        conn = get_db()
        c = conn.cursor()
        total_users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_logins = c.execute("SELECT COUNT(*) FROM login_logs WHERE status='SUCCESS'").fetchone()[0]
        pro_count = c.execute("SELECT COUNT(*) FROM users WHERE is_pro=1").fetchone()[0]
        logs_data = c.execute("SELECT id, username, login_time, status FROM login_logs ORDER BY id DESC").fetchall()
        users_data = c.execute("SELECT id, username, email, role, is_pro, created_at FROM users").fetchall()
        conn.close()

        m1, m2, m3 = st.columns(3)
        m1.metric("Total Registered Students", total_users)
        m2.metric("Total Successful Login Entries", total_logins)
        m3.metric("Pro Members", pro_count)

        st.subheader("📜 Live Login Entry Audit Trail")
        if logs_data:
            md_logs = "| Entry ID | Username | Login Timestamp | Status |\n| :--- | :--- | :--- | :--- |\n"
            for r in logs_data:
                md_logs += f"| {r[0]} | `{r[1]}` | {r[2]} | **{r[3]}** |\n"
            st.markdown(md_logs)
        else:
            st.info("No login logs recorded yet.")

        st.subheader("👥 Registered Users Database")
        if users_data:
            md_users = "| ID | Username | Email | Role | Pro Member | Joined |\n| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            for r in users_data:
                pro_txt = "⭐ Yes" if r[4] == 1 else ("❌ Denied" if r[4] == -1 else "No")
                md_users += f"| {r[0]} | `{r[1]}` | {r[2]} | {r[3]} | {pro_txt} | {r[5]} |\n"
            st.markdown(md_users)
        else:
            st.info("No registered users found.")

st.divider()
st.caption("⚠️ **SEBI Educational Disclaimer:** Educational purposes only; not SEBI-registered investment advice.")
