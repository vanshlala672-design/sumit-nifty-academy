import base64
import csv
import hashlib
import io
import random
import sqlite3
import urllib.parse
from datetime import datetime, timedelta

import plotly.graph_objects as go
import requests
import streamlit as st

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    qrcode = None
    HAS_QRCODE = False

# ==========================================
# 0. SECRETS & CONFIGURATION
# ==========================================
APP_BASE_URL = "https://sumit-nifty.streamlit.app"
ADMIN_WHATSAPP = st.secrets.get("OWNER_PHONE", "919454590377")
ADMIN_SECRET_KEY = st.secrets.get("ADMIN_SECRET", "SUMIT_PRO_99")
TEXTMEBOT_API_KEY = st.secrets.get("TEXTMEBOT_API_KEY", "")
UPI_ID = "sumitsaxena1450@okicici"
PAYEE_NAME = "Sumit Saxena"

DB_FILE = "nifty_academy.db"

NAV_ITEMS = [
    "📊 Market Terminal",
    "🎬 Video Hub",
    "🎮 Paper Trading",
    "💎 Upgrade to Pro",
    "🛠️ Owner Studio",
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
            views INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS lesson_likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lesson_id INTEGER,
            user_id INTEGER,
            username TEXT,
            liked_at TEXT,
            UNIQUE(lesson_id, username)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS lesson_views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            lesson_id INTEGER,
            user_id INTEGER,
            username TEXT,
            view_count INTEGER DEFAULT 1,
            last_viewed_at TEXT,
            UNIQUE(lesson_id, username)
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

    lesson_cols = {row[1] for row in c.execute("PRAGMA table_info(lessons)").fetchall()}
    if "views" not in lesson_cols:
        c.execute("ALTER TABLE lessons ADD COLUMN views INTEGER DEFAULT 0")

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
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "FREE",
                0,
                0,
            ),
            (
                "Support & Resistance Masterclass on 15-Min TF",
                "Price Action",
                "Identify institutional order blocks and avoid retail fakeouts.",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "FREE",
                0,
                0,
            ),
            (
                "PRO: 9:20 AM Nifty Option Buying Gamma Scalping",
                "Pro Options",
                "Exact entry, stop-loss, and trailing rules for expiry day momentum.",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "PAID",
                0,
                0,
            ),
            (
                "PRO: Institutional OI Data & PCR Decoding",
                "Option Chain",
                "How to read Open Interest traps and operator positioning live.",
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                "PAID",
                0,
                0,
            ),
        ]
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        for title, cat, desc, url, tier, likes, views in starter_lessons:
            c.execute(
                """
                INSERT INTO lessons (title, category, description, video_url, tier, likes, views, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, cat, desc, url, tier, likes, views, now_str),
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


def get_user_record(username: str):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "SELECT id, username, email, role, is_pro, virtual_balance FROM users WHERE username = ?",
        (username,),
    )
    row = c.fetchone()
    conn.close()
    return row


def record_lesson_view(lesson_id: int, username: str):
    user_rec = get_user_record(username)
    user_id = user_rec[0] if user_rec else None
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE lessons SET views = COALESCE(views, 0) + 1 WHERE id = ?", (lesson_id,))
    c.execute(
        """
        INSERT INTO lesson_views (lesson_id, user_id, username, view_count, last_viewed_at)
        VALUES (?, ?, ?, 1, ?)
        ON CONFLICT(lesson_id, username) DO UPDATE SET
            view_count = view_count + 1,
            last_viewed_at = excluded.last_viewed_at,
            user_id = COALESCE(excluded.user_id, lesson_views.user_id)
        """,
        (lesson_id, user_id, username, now_str),
    )
    conn.commit()
    conn.close()


def toggle_lesson_like(lesson_id: int, username: str) -> bool:
    user_rec = get_user_record(username)
    user_id = user_rec[0] if user_rec else None
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "SELECT id FROM lesson_likes WHERE lesson_id = ? AND username = ?",
        (lesson_id, username),
    )
    existing = c.fetchone()
    if existing:
        c.execute(
            "DELETE FROM lesson_likes WHERE lesson_id = ? AND username = ?",
            (lesson_id, username),
        )
        c.execute("UPDATE lessons SET likes = MAX(0, likes - 1) WHERE id = ?", (lesson_id,))
        liked = False
    else:
        c.execute(
            "INSERT INTO lesson_likes (lesson_id, user_id, username, liked_at) VALUES (?, ?, ?, ?)",
            (lesson_id, user_id, username, now_str),
        )
        c.execute("UPDATE lessons SET likes = likes + 1 WHERE id = ?", (lesson_id,))
        liked = True
    conn.commit()
    conn.close()
    return liked


def make_csv(headers, rows) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


def get_upi_qr_base64(upi_id=UPI_ID, payee_name=PAYEE_NAME, amount=None) -> str:
    if not HAS_QRCODE:
        return ""
    upi_url = f"upi://pay?pa={upi_id}&pn={urllib.parse.quote(payee_name)}&cu=INR"
    if amount:
        upi_url += f"&am={amount}"
    qr = qrcode.make(upi_url)
    buf = io.BytesIO()
    qr.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def render_avatar_chips(usernames, bg_style="linear-gradient(135deg,#0ea5e9,#2563eb)", limit=8):
    if not usernames:
        return "<span style='color:#64748b;font-size:12px;'>No activity yet</span>"
    chips = []
    for uname in usernames[:limit]:
        initial = (uname[:1] or "?").upper()
        chips.append(
            f"<span class='user-pill'>"
            f"<span class='avatar-dot' style='background:{bg_style};'>{initial}</span>"
            f"@{uname}</span>"
        )
    extra = len(usernames) - limit
    if extra > 0:
        chips.append(f"<span class='user-pill'>+{extra} more</span>")
    return " ".join(chips)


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
# 1. PAGE CONFIG & ULTRA-MODERN GLASS UI
# ==========================================
st.set_page_config(
    page_title="NIFTY ALPHA ACADEMY | Pro Command Hub",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .stApp {
            background:
                radial-gradient(circle at 10% 5%, rgba(56, 189, 248, 0.16), transparent 34%),
                radial-gradient(circle at 90% 10%, rgba(245, 158, 11, 0.14), transparent 32%),
                radial-gradient(circle at 50% 95%, rgba(16, 185, 129, 0.10), transparent 35%),
                #050811;
            color: #e2e8f0;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #090f1d 0%, #050912 100%);
            border-right: 1px solid rgba(56, 189, 248, 0.18);
        }

        .ticker-wrap {
            width: 100%;
            overflow: hidden;
            background: rgba(15, 23, 42, 0.78);
            border: 1px solid rgba(56, 189, 248, 0.22);
            border-radius: 999px;
            padding: 7px 0;
            margin-bottom: 14px;
            white-space: nowrap;
        }
        .ticker-move {
            display: inline-block;
            padding-left: 100%;
            animation: tickerScroll 26s linear infinite;
            font-size: 12px;
            font-weight: 600;
            letter-spacing: 0.03em;
        }
        @keyframes tickerScroll {
            0% { transform: translateX(0); }
            100% { transform: translateX(-100%); }
        }
        .tk-up { color: #34d399; margin-right: 26px; }
        .tk-dn { color: #f87171; margin-right: 26px; }
        .tk-neu { color: #38bdf8; margin-right: 26px; }

        .hero-banner {
            background: linear-gradient(125deg, rgba(15, 23, 42, 0.94), rgba(14, 116, 144, 0.26) 58%, rgba(217, 119, 6, 0.20));
            border: 1px solid rgba(56, 189, 248, 0.34);
            border-radius: 20px;
            padding: 22px 26px;
            margin-bottom: 16px;
            box-shadow: 0 14px 36px rgba(0, 0, 0, 0.48), inset 0 1px 0 rgba(255,255,255,0.06);
        }
        .hero-title {
            font-size: 28px;
            font-weight: 900;
            letter-spacing: -0.02em;
            background: linear-gradient(90deg, #ffffff 0%, #7dd3fc 50%, #fbbf24 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 0 0 6px 0;
        }
        .hero-sub {
            color: #cbd5e1;
            font-size: 13px;
            margin: 0;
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
            transition: all 0.2s ease;
            width: 100%;
        }
        section[data-testid="stSidebar"] .stRadio label > div:first-child {
            display: none;
        }
        section[data-testid="stSidebar"] .stRadio label:hover {
            border-color: rgba(56, 189, 248, 0.65);
            background: rgba(30, 41, 59, 0.90);
            transform: translateX(4px);
        }
        section[data-testid="stSidebar"] .stRadio label:has(input:checked) {
            background: linear-gradient(90deg, rgba(56, 189, 248, 0.24), rgba(15, 23, 42, 0.98));
            border-color: #38bdf8;
            box-shadow: inset 4px 0 0 #38bdf8, 0 8px 20px rgba(2, 132, 199, 0.22);
        }

        .sidebar-brand {
            background: linear-gradient(135deg, rgba(56, 189, 248, 0.18), rgba(245, 158, 11, 0.12));
            border: 1px solid rgba(56, 189, 248, 0.34);
            border-radius: 16px;
            padding: 16px;
            margin-bottom: 14px;
        }
        .sidebar-user {
            font-size: 16px;
            font-weight: 800;
            color: #f8fafc;
            margin-bottom: 6px;
        }
        .pill-owner {
            display: inline-block;
            background: linear-gradient(90deg, #f59e0b, #fbbf24);
            color: #090d16;
            font-size: 11px;
            font-weight: 800;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .pill-pro {
            display: inline-block;
            background: linear-gradient(90deg, #38bdf8, #0284c7);
            color: #041019;
            font-size: 11px;
            font-weight: 800;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .pill-free {
            display: inline-block;
            background: rgba(16, 185, 129, 0.18);
            border: 1px solid rgba(16, 185, 129, 0.45);
            color: #6ee7b7;
            font-size: 11px;
            font-weight: 700;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .nav-section-label {
            font-size: 11px;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: #64748b;
            font-weight: 700;
            margin: 12px 0 8px 2px;
        }

        .pro-card {
            background: linear-gradient(160deg, rgba(15, 23, 42, 0.90), rgba(9, 14, 26, 0.92));
            border: 1px solid rgba(56, 189, 248, 0.25);
            border-radius: 16px;
            padding: 22px;
            margin-bottom: 18px;
            box-shadow: 0 10px 28px rgba(0, 0, 0, 0.42);
            transition: border-color 0.2s ease, transform 0.2s ease;
        }
        .pro-card:hover {
            border-color: rgba(56, 189, 248, 0.52);
        }
        .pro-badge {
            background: linear-gradient(90deg, #f59e0b, #fbbf24);
            color: #050811;
            font-weight: 800;
            padding: 4px 11px;
            border-radius: 999px;
            font-size: 11px;
        }
        .free-badge {
            background: linear-gradient(90deg, #10b981, #059669);
            color: #ffffff;
            font-weight: 700;
            padding: 4px 11px;
            border-radius: 999px;
            font-size: 11px;
        }
        .stat-chip {
            display: inline-block;
            background: rgba(30, 41, 59, 0.88);
            border: 1px solid rgba(148, 163, 184, 0.24);
            color: #e2e8f0;
            font-size: 12px;
            font-weight: 600;
            padding: 4px 11px;
            border-radius: 999px;
            margin: 4px 6px 4px 0;
        }
        .engagement-box {
            background: rgba(11, 17, 32, 0.78);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 12px;
            padding: 10px 14px;
            margin: 10px 0;
        }
        .eng-title {
            font-size: 11px;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: #94a3b8;
            font-weight: 700;
            margin-bottom: 6px;
        }
        .user-pill {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: rgba(30, 41, 59, 0.9);
            border: 1px solid rgba(56, 189, 248, 0.25);
            border-radius: 999px;
            padding: 3px 10px 3px 4px;
            font-size: 12px;
            color: #f1f5f9;
            margin: 2px 5px 2px 0;
        }
        .avatar-dot {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 20px;
            height: 20px;
            border-radius: 50%;
            font-size: 10px;
            font-weight: 800;
            color: #ffffff;
        }

        div[data-testid="stMetric"] {
            background: linear-gradient(160deg, rgba(15, 23, 42, 0.96), rgba(10, 16, 30, 0.96));
            border: 1px solid rgba(56, 189, 248, 0.24);
            padding: 16px;
            border-radius: 14px;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.3);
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
st.session_state.setdefault("unlocked_videos", set())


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
        st.info("⏳ Waiting for admin verification... This screen will update automatically.")


# ==========================================
# 4. AUTH PORTAL
# ==========================================
def render_auth_portal():
    _, col2, _ = st.columns([1, 1.4, 1])
    with col2:
        st.markdown(
            """
            <div class='hero-banner' style='text-align:center; margin-top:24px;'>
                <h1 class='hero-title'>⚡ NIFTY ALPHA ACADEMY</h1>
                <p class='hero-sub'>Institutional Price Action • Live Simulator • Smart Video Hub</p>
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
                        st.error("Invalid credentials. Please try again or create a new account.")
            st.caption("Owner Demo Login: `admin` / `admin123`")

        with tab_signup:
            with st.form("signup_form"):
                new_user = st.text_input("Choose Username")
                new_email = st.text_input("Email Address")
                new_pass = st.text_input("Create Password", type="password")
                conf_pass = st.text_input("Confirm Password", type="password")
                if st.form_submit_button("Register & Get ₹10,00,000 Paper Capital", use_container_width=True):
                    if len(new_user.strip()) < 3 or len(new_pass) < 4:
                        st.warning("Username must be at least 3 characters and password at least 4 characters.")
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
                            st.success("Account created! Please switch to the Login tab to enter.")
                        except sqlite3.IntegrityError:
                            st.error("That username is already taken. Please choose another.")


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
            title={"text": "NIFTY MOMENTUM METER", "font": {"size": 15, "color": "#e2e8f0"}},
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
# 6. CREATIVE SIDEBAR, TICKER & TOP SWITCHER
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

st.markdown(
    f"""
    <div class="ticker-wrap">
        <div class="ticker-move">
            <span class="tk-up">▲ NIFTY 50: ₹{st.session_state.nifty_price:,.2f} (+0.59%)</span>
            <span class="tk-up">▲ BANKNIFTY: 52,180.40 (+0.74%)</span>
            <span class="tk-up">▲ FINNIFTY: 23,890.15 (+0.42%)</span>
            <span class="tk-dn">▼ INDIA VIX: 13.45 (-4.12%)</span>
            <span class="tk-neu">● PCR: 1.18 (Bullish Bias)</span>
            <span class="tk-up">⚡ NIFTY ALPHA ACADEMY LIVE HUB</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="hero-banner">
        <h1 class="hero-title">⚡ NIFTY ALPHA ACADEMY</h1>
        <p class="hero-sub">Active Workspace: <strong>{st.session_state.nav_page}</strong> • Advanced Trading Hub & Live Engagement Tracker</p>
    </div>
    """,
    unsafe_allow_html=True,
)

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
if nav == "📊 Market Terminal":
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
            st.success("🟢 **PROFIT ZONE:** Buyers are in control. Look for bullish breakouts above VWAP.")
        elif sentiment >= 35:
            st.warning("🟡 **NEUTRAL ZONE:** Sideways market. Avoid overtrading.")
        else:
            st.error("🔴 **LOSS / DANGER ZONE:** Heavy selling pressure. Protect your capital.")

elif nav == "🎬 Video Hub":
    st.markdown("## 🎓 Video Lessons & Live Viewer/Liker Hub")
    s_col1, s_col2 = st.columns([2, 1])
    search_q = s_col1.text_input("🔍 Search lessons, strategies, or keywords...")
    tier_filter = s_col2.selectbox("Filter Access Level", ["All Lessons", "FREE Only", "PRO (Paid) Only"])

    conn = get_db()
    c = conn.cursor()
    lessons_rows = c.execute(
        "SELECT id, title, category, description, video_url, tier, likes, COALESCE(views, 0), created_at FROM lessons ORDER BY id DESC"
    ).fetchall()
    all_likes_rows = c.execute(
        "SELECT lesson_id, user_id, username, liked_at FROM lesson_likes ORDER BY id DESC"
    ).fetchall()
    all_views_rows = c.execute(
        "SELECT lesson_id, user_id, username, view_count, last_viewed_at FROM lesson_views ORDER BY last_viewed_at DESC"
    ).fetchall()
    conn.close()

    likes_by_lesson = {}
    for lid, uid, uname, liked_at in all_likes_rows:
        likes_by_lesson.setdefault(lid, []).append((uid, uname, liked_at))

    views_by_lesson = {}
    for lid, uid, uname, vcnt, last_v in all_views_rows:
        views_by_lesson.setdefault(lid, []).append((uid, uname, vcnt, last_v))

    for l_id, l_title, l_cat, l_desc, l_url, l_tier, l_likes, l_views, l_created in lessons_rows:
        if search_q and search_q.lower() not in f"{l_title} {l_desc}".lower():
            continue
        if tier_filter == "FREE Only" and l_tier != "FREE":
            continue
        if tier_filter == "PRO (Paid) Only" and l_tier != "PAID":
            continue

        lesson_likers = likes_by_lesson.get(l_id, [])
        lesson_viewers = views_by_lesson.get(l_id, [])
        liked_usernames = [u[1] for u in lesson_likers]
        viewer_usernames = [u[1] for u in lesson_viewers]
        is_liked = st.session_state.username in liked_usernames

        st.markdown('<div class="pro-card">', unsafe_allow_html=True)
        badge_html = (
            '<span class="free-badge">FREE LESSON</span>'
            if l_tier == "FREE"
            else '<span class="pro-badge">🔒 PRO EXCLUSIVE</span>'
        )
        st.markdown(f"### {l_title} &nbsp; {badge_html}", unsafe_allow_html=True)
        st.markdown(
            f'<span class="stat-chip">📁 {l_cat}</span>'
            f'<span class="stat-chip">👁️ {len(lesson_viewers)} viewers</span>'
            f'<span class="stat-chip">👍 {len(lesson_likers)} likes</span>'
            f'<span class="stat-chip">🗓️ {l_created}</span>',
            unsafe_allow_html=True,
        )
        st.write(l_desc)

        has_access = (
            (l_tier == "FREE")
            or (st.session_state.is_pro == 1)
            or (st.session_state.role == "admin")
        )
        if has_access:
            if l_id not in st.session_state.unlocked_videos:
                if st.button("▶️ Watch Lesson (Track View)", key=f"watch_{l_id}", type="primary"):
                    record_lesson_view(l_id, st.session_state.username)
                    st.session_state.unlocked_videos.add(l_id)
                    st.rerun()
            else:
                st.video(l_url)
        else:
            st.warning("🔒 **Advanced Strategy Locked:** This video is for Pro members only.")

        b1, b2, _ = st.columns([1.3, 1, 4])
        like_label = f"💙 Liked ({len(lesson_likers)})" if is_liked else f"👍 Like ({len(lesson_likers)})"
        if b1.button(like_label, key=f"like_{l_id}"):
            toggle_lesson_like(l_id, st.session_state.username)
            st.rerun()

        with b2.popover("🔗 Share"):
            st.code(l_url, language="text")

        st.markdown(
            f"""
            <div class="engagement-box">
                <div class="eng-title">💙 Liked By ({len(lesson_likers)})</div>
                {render_avatar_chips(liked_usernames, "linear-gradient(135deg,#0ea5e9,#6366f1)")}
                <div class="eng-title" style="margin-top:10px;">👁️ Viewed By ({len(lesson_viewers)})</div>
                {render_avatar_chips(viewer_usernames, "linear-gradient(135deg,#10b981,#0d9488)")}
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander(f"📋 Full Like & View List ({len(lesson_likers)} Likes • {len(lesson_viewers)} Viewers)"):
            col_lk, col_vw = st.columns(2)
            with col_lk:
                st.markdown("**💙 Liked By:**")
                if lesson_likers:
                    md_lk = "| User ID | Username | Time |\n| :--- | :--- | :--- |\n"
                    for uid, uname, liked_at in lesson_likers:
                        md_lk += f"| `{uid or '-'}` | **@{uname}** | {liked_at} |\n"
                    st.markdown(md_lk)
                else:
                    st.caption("No likes yet.")
            with col_vw:
                st.markdown("**👁️ Viewed By:**")
                if lesson_viewers:
                    md_vw = "| User ID | Username | Views | Last Seen |\n| :--- | :--- | :--- | :--- |\n"
                    for uid, uname, vcnt, last_v in lesson_viewers:
                        md_vw += f"| `{uid or '-'}` | **@{uname}** | {vcnt}x | {last_v} |\n"
                    st.markdown(md_vw)
                else:
                    st.caption("No views recorded yet.")

        with st.expander("💬 Student Discussions & Comments"):
            conn = get_db()
            c = conn.cursor()
            comments = c.execute(
                "SELECT username, comment_text, created_at FROM comments WHERE lesson_id = ? ORDER BY id DESC",
                (l_id,),
            ).fetchall()
            conn.close()
            for c_user, c_text, c_time in comments:
                st.markdown(f"**@{c_user}** *({c_time})*: {c_text}")
            new_comment = st.text_input("Write a comment or question...", key=f"c_in_{l_id}")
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

elif nav == "🎮 Paper Trading":
    st.markdown("## 🎮 Risk-Free Nifty 50 Paper Trading Desk")
    conn = get_db()
    c = conn.cursor()
    res = c.execute("SELECT virtual_balance FROM users WHERE username = ?", (st.session_state.username,)).fetchone()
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
    open_trades = c.execute(
        "SELECT id, symbol, side, qty, entry_price FROM paper_trades WHERE username = ? AND status = 'OPEN'",
        (st.session_state.username,),
    ).fetchall()
    conn.close()

    if not open_trades:
        st.info("No open positions yet. Place a practice trade above.")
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

elif nav == "💎 Upgrade to Pro":
    st.markdown("## 💎 Unlock Advanced Nifty Pro Mentorship")
    col_qr, col_info = st.columns([1, 1.4])

    with col_qr:
        st.markdown('<div class="pro-card" style="text-align:center;">', unsafe_allow_html=True)
        st.subheader("📲 Scan UPI / Payment QR")
        b64_qr = ""
        try:
            with open("sumit_qr.png", "rb") as f:
                b64_qr = base64.b64encode(f.read()).decode()
        except FileNotFoundError:
            b64_qr = get_upi_qr_base64(UPI_ID, PAYEE_NAME)

        if b64_qr:
            st.markdown(
                f'<img src="data:image/png;base64,{b64_qr}" width="240" style="border-radius:12px; border:2px solid #38bdf8;">'
                f'<p style="color:#94a3b8; font-size:13px; margin-top:8px;">UPI: {UPI_ID}</p>',
                unsafe_allow_html=True,
            )
        else:
            st.info(f"UPI ID: **{UPI_ID}** ({PAYEE_NAME})")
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
                    row = c.execute("SELECT email FROM users WHERE username = ?", (st.session_state.username,)).fetchone()
                    conn.close()
                    u_email = row[0] if row else "N/A"
                    clean_utr = utr_ref.strip() or "N/A"

                    auto_sent = notify_owner_on_verify(
                        st.session_state.username,
                        u_email,
                        user_phone.strip(),
                        pay_status,
                        clean_utr,
                    )
                    wa_url = build_whatsapp_approval_link(
                        st.session_state.username,
                        u_email,
                        user_phone.strip(),
                        pay_status,
                        clean_utr,
                    )

                    st.session_state.waiting_approval = True
                    if auto_sent:
                        st.success("📩 Verification alert sent to the owner!")
                    else:
                        st.info("Auto-WhatsApp API key is not configured. Use the button below to message the owner directly.")

                    st.link_button("📲 Send Approval Request on WhatsApp", wa_url, use_container_width=True)
                else:
                    st.warning("Please enter a valid WhatsApp/mobile number (at least 10 digits).")

            watch_approval_status()
        st.markdown("</div>", unsafe_allow_html=True)

elif nav == "🛠️ Owner Studio":
    st.markdown("## 🛠️ Owner Studio & Control Center")
    if st.session_state.role != "admin":
        st.error("🔒 Access Denied: This section is only for the Owner/Admin.")
        st.stop()

    conn = get_db()
    c = conn.cursor()

    users_rows = c.execute(
        "SELECT id, username, email, role, is_pro, virtual_balance, created_at FROM users ORDER BY id DESC"
    ).fetchall()
    logs_rows = c.execute(
        "SELECT id, username, login_time, status FROM login_logs ORDER BY id DESC LIMIT 200"
    ).fetchall()
    lessons_admin = c.execute(
        "SELECT id, title, category, tier, likes, COALESCE(views, 0), created_at FROM lessons ORDER BY id DESC"
    ).fetchall()
    trades_rows = c.execute(
        "SELECT id, username, symbol, side, qty, entry_price, status, pnl, timestamp FROM paper_trades ORDER BY id DESC LIMIT 200"
    ).fetchall()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Users", len(users_rows))
    m2.metric("Active Pro Users", sum(1 for u in users_rows if u[4] == 1))
    m3.metric("Total Lessons", len(lessons_admin))
    m4.metric("Paper Trades", len(trades_rows))

    tab_users, tab_lessons, tab_logs, tab_trades = st.tabs(
        ["👥 Users & Pro Access", "🎬 Publish Lesson", "🔐 Login Logs", "🎮 Paper Trades"]
    )

    with tab_users:
        st.subheader("Manage Pro Approvals")
        for uid, uname, uemail, urole, upro, ubal, ucreated in users_rows:
            status_label = {1: "✅ PRO", -1: "❌ DENIED", 0: "🌱 FREE"}.get(upro, "🌱 FREE")
            r1, r2, r3, r4, r5 = st.columns([2.2, 1.2, 1, 1, 1])
            r1.markdown(f"**@{uname}** ({urole}) • `{status_label}`")
            r2.caption(f"Bal: ₹{ubal:,.0f}")
            if r3.button("Approve", key=f"app_{uid}"):
                c.execute("UPDATE users SET is_pro = 1 WHERE id = ?", (uid,))
                conn.commit()
                conn.close()
                st.rerun()
            if r4.button("Deny", key=f"den_{uid}"):
                c.execute("UPDATE users SET is_pro = -1 WHERE id = ?", (uid,))
                conn.commit()
                conn.close()
                st.rerun()
            if r5.button("Reset", key=f"rst_{uid}"):
                c.execute("UPDATE users SET is_pro = 0 WHERE id = ?", (uid,))
                conn.commit()
                conn.close()
                st.rerun()

        st.download_button(
            "⬇️ Export Users CSV",
            make_csv(["id", "username", "email", "role", "is_pro", "virtual_balance", "created_at"], users_rows),
            file_name="nifty_users.csv",
            mime="text/csv",
        )

    with tab_lessons:
        st.subheader("Add New Video Lesson")
        with st.form("add_lesson_form", clear_on_submit=True):
            title = st.text_input("Lesson Title")
            category = st.selectbox("Category", ["Beginner Basics", "Price Action", "Pro Options", "Option Chain"])
            tier = st.selectbox("Access Tier", ["FREE", "PAID"])
            video_url = st.text_input("YouTube / Video URL", value="https://www.youtube.com/watch?v=dQw4w9WgXcQ")
            description = st.text_area("Description")
            if st.form_submit_button("Publish Lesson", type="primary"):
                if title.strip() and video_url.strip():
                    c.execute(
                        """
                        INSERT INTO lessons (title, category, description, video_url, tier, likes, views, created_at)
                        VALUES (?, ?, ?, ?, ?, 0, 0, ?)
                        """,
                        (
                            title.strip(),
                            category,
                            description.strip(),
                            video_url.strip(),
                            tier,
                            datetime.now().strftime("%Y-%m-%d %H:%M"),
                        ),
                    )
                    conn.commit()
                    conn.close()
                    st.success("Lesson published!")
                    st.rerun()
                else:
                    st.warning("Title and Video URL are required.")

        st.dataframe(
            [
                {
                    "ID": r[0],
                    "Title": r[1],
                    "Category": r[2],
                    "Tier": r[3],
                    "Likes": r[4],
                    "Views": r[5],
                    "Created": r[6],
                }
                for r in lessons_admin
            ],
            use_container_width=True,
        )

    with tab_logs:
        st.dataframe(
            [{"ID": r[0], "Username": r[1], "Time": r[2], "Status": r[3]} for r in logs_rows],
            use_container_width=True,
        )
        st.download_button(
            "⬇️ Export Login Logs CSV",
            make_csv(["id", "username", "login_time", "status"], logs_rows),
            file_name="login_logs.csv",
            mime="text/csv",
        )

    with tab_trades:
        st.dataframe(
            [
                {
                    "ID": r[0],
                    "User": r[1],
                    "Symbol": r[2],
                    "Side": r[3],
                    "Qty": r[4],
                    "Entry": r[5],
                    "Status": r[6],
                    "PnL": r[7],
                    "Time": r[8],
                }
                for r in trades_rows
            ],
            use_container_width=True,
        )

    conn.close()
