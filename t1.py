import base64
import hashlib
import hmac
import html
import io
import json
import os
import random
import secrets
import sqlite3
import urllib.parse
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import qrcode
import streamlit as st

# ── Page Config ──────────────────────────────────────────────────────
st.set_page_config(
    page_title="NiftyDesk — Nifty 50 Trading Terminal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def get_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default)).strip()
    except Exception:
        return default


def img_to_base64(path: str) -> str:
    try:
        if os.path.exists(path):
            with open(path, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
    except Exception:
        pass
    return ""


OWNER_NAME = "Sumit Saxena"
OWNER_UPI_ID = "sumitsaxena1450@okicici"
OWNER_WHATSAPP_DISPLAY = "+91 94545 90377"
OWNER_EMAIL = get_secret("OWNER_EMAIL", "Sheetalsriv03@gmail.com").lower()
OWNER_PASSWORD_SECRET = get_secret("OWNER_PASSWORD", "")

DB_PATH = "niftydesk.db"
UPLOAD_DIR = "uploads"
ALLOWED_VIDEO_EXTS = {".mp4", ".webm", ".mov"}
os.makedirs(UPLOAD_DIR, exist_ok=True)

VIDEO_THUMBS = {
    "vid-free-01": "thumb_free_1.jpg",
    "vid-free-02": "thumb_free_2.jpg",
    "vid-paid-01": "thumb_paid_1.jpg",
    "vid-paid-02": "thumb_paid_2.jpg",
}

PLANS = {
    "monthly-pro": {"name": "Nifty Pro Monthly", "price": 999, "billing": "Per month"},
    "quarterly-desk": {"name": "Trader Desk Quarterly", "price": 2499, "billing": "3 months"},
    "annual-elite": {"name": "Mentorship Annual", "price": 7999, "billing": "12 months"},
}

HERO_B64 = img_to_base64("hero.jpg")


def get_thumb_data_uri(video_id: str, tier: str) -> str:
    default_file = "thumb_paid_1.jpg" if tier == "paid" else "thumb_free_1.jpg"
    fname = VIDEO_THUMBS.get(video_id, default_file)
    b64 = img_to_base64(fname)
    return f"data:image/jpeg;base64,{b64}" if b64 else ""


# ── Exact Screenshot Visual System (Obsidian + Warm Gold + Hairlines) ─
hero_bg_layer = (
    f"linear-gradient(90deg, rgba(10,13,18,0.95) 0%, rgba(10,13,18,0.82) 52%, rgba(10,13,18,0.48) 100%), "
    f"linear-gradient(180deg, rgba(10,13,18,0.28) 0%, rgba(10,13,18,0.96) 100%), "
    f"url('data:image/jpeg;base64,{HERO_B64}')"
    if HERO_B64
    else "linear-gradient(135deg, #0A0D12 0%, #11161F 60%, #1A1F2B 100%)"
)

st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Outfit:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

      :root {{
        --nd-bg: #0A0D12;
        --nd-surface: #11161F;
        --nd-surface-hover: #161C27;
        --nd-border: #232B3A;
        --nd-border-strong: #334155;
        --nd-gold: #D4A14A;
        --nd-gold-hover: #E0B15E;
        --nd-text: #F1F5F9;
        --nd-body: #CBD5E1;
        --nd-muted: #94A3B8;
        --nd-green: #4ADE80;
        --nd-red: #F87171;
      }}

      html, body, .stApp {{
        background-color: var(--nd-bg) !important;
        color: var(--nd-text) !important;
        font-family: 'Plus Jakarta Sans', system-ui, sans-serif !important;
      }}

      h1, h2, h3, h4, .nd-display {{
        font-family: 'Outfit', system-ui, sans-serif !important;
        letter-spacing: -0.02em;
      }}

      .block-container {{
        max-width: 1240px !important;
        padding-top: 1.25rem !important;
        padding-bottom: 3rem !important;
      }}

      /* Hide default Streamlit chrome for clean app look */
      #MainMenu, footer {{ visibility: hidden; }}
      header[data-testid="stHeader"] {{
        background: rgba(10,13,18,0.88) !important;
        backdrop-filter: blur(10px);
        border-bottom: 1px solid var(--nd-border);
      }}

      [data-testid="stSidebar"] {{
        background-color: #0D1118 !important;
        border-right: 1px solid var(--nd-border) !important;
      }}

      /* Top Brand Bar */
      .nd-topbar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 14px 4px 18px 4px;
        border-bottom: 1px solid var(--nd-border);
        margin-bottom: 22px;
      }}
      .nd-brand {{
        font-family: 'Outfit', sans-serif;
        font-size: 1.38rem;
        font-weight: 700;
        color: #FFFFFF;
        letter-spacing: -0.02em;
      }}
      .nd-top-sub {{
        color: var(--nd-muted);
        font-size: 0.82rem;
      }}

      /* Hero Banner (Matches Screenshot 2) */
      .nd-hero {{
        position: relative;
        background-image: {hero_bg_layer};
        background-size: cover;
        background-position: center;
        border: 1px solid var(--nd-border);
        border-radius: 16px;
        padding: 52px 34px;
        margin-bottom: 34px;
        overflow: hidden;
      }}
      .nd-kicker {{
        color: var(--nd-gold);
        font-size: 0.82rem;
        font-weight: 500;
        letter-spacing: 0.015em;
        margin-bottom: 14px;
      }}
      .nd-hero-title {{
        font-family: 'Outfit', sans-serif;
        font-size: clamp(2.1rem, 4.6vw, 3.35rem);
        font-weight: 700;
        line-height: 1.08;
        letter-spacing: -0.03em;
        color: #FFFFFF;
        max-width: 640px;
        margin: 0 0 18px 0;
      }}
      .nd-hero-desc {{
        font-size: 1.02rem;
        line-height: 1.62;
        color: var(--nd-body);
        max-width: 560px;
        margin: 0 0 26px 0;
      }}

      /* Section Header */
      .nd-section-head {{
        display: flex;
        align-items: flex-end;
        justify-content: space-between;
        gap: 16px;
        margin: 12px 0 18px 0;
      }}
      .nd-section-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 1.7rem;
        font-weight: 700;
        color: #FFFFFF;
        margin: 0;
      }}
      .nd-section-sub {{
        color: var(--nd-muted);
        font-size: 0.92rem;
        margin: 4px 0 0 0;
      }}
      .nd-section-link {{
        color: var(--nd-gold);
        font-size: 0.9rem;
        font-weight: 500;
        white-space: nowrap;
      }}

      /* Featured Video Card (Exact match to Screenshot 1) */
      .nd-lesson-card {{
        background: var(--nd-surface);
        border: 1px solid var(--nd-border);
        border-radius: 14px;
        overflow: hidden;
        margin-bottom: 12px;
        transition: border-color 0.18s ease;
      }}
      .nd-lesson-card:hover {{
        border-color: var(--nd-border-strong);
      }}
      .nd-thumb-wrap {{
        position: relative;
        width: 100%;
        aspect-ratio: 4 / 3;
        background: #0A0D12;
        overflow: hidden;
      }}
      .nd-thumb-wrap img {{
        width: 100%;
        height: 100%;
        object-fit: cover;
        display: block;
      }}
      .nd-thumb-scrim {{
        position: absolute;
        inset: 0;
        background: linear-gradient(to top, rgba(10,13,18,0.92) 0%, rgba(10,13,18,0.22) 45%, transparent 100%);
      }}
      .nd-thumb-meta {{
        position: absolute;
        left: 14px;
        right: 14px;
        bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-size: 0.8rem;
      }}
      .nd-tier-free {{
        color: var(--nd-green);
        font-weight: 500;
      }}
      .nd-tier-paid {{
        color: var(--nd-gold);
        font-weight: 500;
      }}
      .nd-duration {{
        font-family: 'IBM Plex Mono', monospace;
        color: #FFFFFF;
        font-variant-numeric: tabular-nums;
      }}
      .nd-card-body {{
        padding: 18px 20px 18px 20px;
      }}
      .nd-card-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 1.08rem;
        font-weight: 600;
        line-height: 1.35;
        color: #FFFFFF;
        margin: 0 0 8px 0;
      }}
      .nd-card-stats {{
        font-size: 0.82rem;
        color: var(--nd-muted);
        font-variant-numeric: tabular-nums;
      }}
      .nd-card-desc {{
        font-size: 0.84rem;
        color: var(--nd-muted);
        line-height: 1.5;
        margin: 6px 0 10px 0;
      }}

      /* Dark Surface Cards & Metrics */
      .nd-panel {{
        background: var(--nd-surface);
        border: 1px solid var(--nd-border);
        border-radius: 14px;
        padding: 20px;
        margin-bottom: 14px;
      }}
      div[data-testid="stMetric"] {{
        background: var(--nd-surface);
        border: 1px solid var(--nd-border);
        padding: 16px 18px;
        border-radius: 12px;
      }}
      div[data-testid="stMetric"] label {{
        color: var(--nd-muted) !important;
        font-size: 0.78rem !important;
      }}
      div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
        font-family: 'IBM Plex Mono', monospace !important;
        color: #FFFFFF !important;
        font-variant-numeric: tabular-nums;
      }}

      /* Primary Gold Buttons & Secondary Dark Buttons */
      .stButton > button,
      .stFormSubmitButton > button,
      .stLinkButton > a {{
        border-radius: 10px !important;
        font-family: 'Plus Jakarta Sans', sans-serif !important;
        font-weight: 600 !important;
        font-size: 0.9rem !important;
        padding: 0.58rem 1.2rem !important;
        transition: all 0.18s ease !important;
      }}
      .stButton > button[kind="primary"],
      .stFormSubmitButton > button[kind="primary"],
      .stLinkButton > a[kind="primary"] {{
        background-color: var(--nd-gold) !important;
        color: #0A0D12 !important;
        border: 1px solid var(--nd-gold) !important;
      }}
      .stButton > button[kind="primary"]:hover,
      .stFormSubmitButton > button[kind="primary"]:hover {{
        background-color: var(--nd-gold-hover) !important;
        border-color: var(--nd-gold-hover) !important;
        color: #0A0D12 !important;
      }}
      .stButton > button[kind="secondary"],
      .stFormSubmitButton > button[kind="secondary"],
      .stLinkButton > a {{
        background-color: var(--nd-surface) !important;
        color: #FFFFFF !important;
        border: 1px solid var(--nd-border) !important;
      }}
      .stButton > button[kind="secondary"]:hover,
      .stLinkButton > a:hover {{
        background-color: var(--nd-surface-hover) !important;
        border-color: var(--nd-border-strong) !important;
      }}

      /* Clean Inputs & Tabs */
      input, textarea, select,
      div[data-baseweb="input"] > div,
      div[data-baseweb="select"] > div {{
        background-color: #0D1118 !important;
        border-color: var(--nd-border) !important;
        color: #FFFFFF !important;
        border-radius: 9px !important;
      }}
      button[data-baseweb="tab"] {{
        color: var(--nd-muted) !important;
        font-weight: 500 !important;
      }}
      button[data-baseweb="tab"][aria-selected="true"] {{
        color: #FFFFFF !important;
        border-bottom-color: var(--nd-gold) !important;
      }}
      div[data-testid="stRadio"] > div {{
        gap: 10px;
      }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Database Helpers (SQLite, Parameterized Queries) ─────────────────
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return f"{salt}:{digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, key_hex = stored.split(":")
        derived = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
        return hmac.compare_digest(derived, key_hex)
    except Exception:
        return False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db():
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT DEFAULT '',
                role TEXT NOT NULL DEFAULT 'trader',
                password_hash TEXT NOT NULL,
                subscription_status TEXT NOT NULL DEFAULT 'free',
                subscription_plan TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                last_login_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                tier TEXT NOT NULL DEFAULT 'free',
                category TEXT DEFAULT 'Nifty Strategy',
                duration TEXT DEFAULT '12:00',
                video_url TEXT DEFAULT '',
                file_path TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS video_views (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                user_email TEXT NOT NULL,
                viewed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS video_likes (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                user_email TEXT NOT NULL,
                liked_at TEXT NOT NULL,
                UNIQUE(video_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS subscriptions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                user_name TEXT NOT NULL,
                user_email TEXT NOT NULL,
                user_phone TEXT DEFAULT '',
                plan_id TEXT NOT NULL,
                plan_name TEXT NOT NULL,
                amount INTEGER NOT NULL,
                utr TEXT NOT NULL,
                note TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                action_token TEXT NOT NULL,
                decided_by TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS paper_accounts (
                user_id TEXT PRIMARY KEY,
                capital REAL NOT NULL,
                positions_json TEXT NOT NULL,
                history_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        count = cur.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        if count == 0:
            ts = now_iso()
            seed_videos = [
                (
                    "vid-free-01",
                    "Nifty 50 Market Structure & Opening Range Basics",
                    "Understand how the first 15 minutes of NSE open build institutional liquidity zones and clean breakout levels.",
                    "free",
                    "Foundations",
                    "14:22",
                    "",
                    "",
                    ts,
                ),
                (
                    "vid-free-01",
                    "Position Sizing & 1% Risk Rule for Newcomers",
                    "Exact Nifty (25 qty) and BankNifty (15 qty) lot-size formulas, hard stop-loss placement, and discipline checklist.",
                    "free",
                    "Risk Management",
                    "11:48",
                    "",
                    "",
                    ts,
                ),
                (
                    "vid-paid-01",
                    "Weekly Expiry Option Chain & Open Interest Playbook",
                    "Read ATM straddle writing, OI walls, and spot short-covering rallies before weekly expiry.",
                    "paid",
                    "Options Mastery",
                    "26:15",
                    "",
                    "",
                    ts,
                ),
                (
                    "vid-paid-02",
                    "Institutional Price Action: Liquidity Sweeps & Reversals",
                    "High-probability 5-minute Nifty reversal setups using failed breakouts, order blocks, and volume confirmation.",
                    "paid",
                    "Price Action Pro",
                    "22:08",
                    "",
                    "",
                    ts,
                ),
            ]
            cur.executemany(
                "INSERT INTO videos (id,title,description,tier,category,duration,video_url,file_path,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                seed_videos,
            )
        conn.commit()
    finally:
        conn.close()


init_db()


def log_audit(action: str, detail: str):
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO audit_log (id,action,detail,created_at) VALUES (?,?,?,?)",
            (f"aud-{secrets.token_hex(6)}", action, detail, now_iso()),
        )
        conn.commit()
    finally:
        conn.close()


def apply_subscription_decision(sub_id: str, decision: str, decided_by: str):
    conn = get_conn()
    try:
        sub = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()
        if not sub:
            return None
        ts = now_iso()
        conn.execute(
            "UPDATE subscriptions SET status = ?, decided_by = ?, updated_at = ? WHERE id = ?",
            (decision, decided_by, ts, sub_id),
        )
        new_user_status = "active" if decision == "allowed" else "denied"
        conn.execute(
            "UPDATE users SET subscription_status = ?, subscription_plan = CASE WHEN ? = 'allowed' THEN ? ELSE subscription_plan END WHERE id = ?",
            (new_user_status, decision, sub["plan_name"], sub["user_id"]),
        )
        title = "Subscription Approved" if decision == "allowed" else "Payment Request Denied"
        msg = (
            f"{OWNER_NAME} approved your {sub['plan_name']} payment (UTR: {sub['utr']}). All Paid videos are now unlocked!"
            if decision == "allowed"
            else f"{OWNER_NAME} could not verify your {sub['plan_name']} payment (UTR: {sub['utr']}). Please contact {OWNER_WHATSAPP_DISPLAY}."
        )
        conn.execute(
            "INSERT INTO notifications (id,user_id,kind,title,message,is_read,created_at) VALUES (?,?,?,?,?,0,?)",
            (f"ntf-{secrets.token_hex(6)}", sub["user_id"], decision, title, msg, ts),
        )
        conn.execute(
            "INSERT INTO audit_log (id,action,detail,created_at) VALUES (?,?,?,?)",
            (
                f"aud-{secrets.token_hex(6)}",
                f"SUBSCRIPTION_{decision.upper()}",
                f"{sub['user_name']} ({sub['plan_name']}, INR {sub['amount']}, UTR {sub['utr']}) -> {decision} by {decided_by}",
                ts,
            ),
        )
        conn.commit()
        return dict(sub)
    finally:
        conn.close()


def make_upi_qr_bytes(amount: int, note: str) -> bytes:
    upi_uri = (
        f"upi://pay?pa={urllib.parse.quote(OWNER_UPI_ID)}"
        f"&pn={urllib.parse.quote(OWNER_NAME)}"
        f"&am={amount}&cu=INR&tn={urllib.parse.quote(note)}"
    )
    img = qrcode.make(upi_uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def is_safe_url(url: str) -> bool:
    if not url:
        return True
    try:
        parsed = urllib.parse.urlparse(url)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def get_owner_password_hash():
    conn = get_conn()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = 'owner_password_hash'").fetchone()
        return row["value"] if row else None
    finally:
        conn.close()


def get_paper_account(user_id: str):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM paper_accounts WHERE user_id = ?", (user_id,)).fetchone()
        if not row:
            ts = now_iso()
            conn.execute(
                "INSERT INTO paper_accounts (user_id,capital,positions_json,history_json,updated_at) VALUES (?,?,?,?,?)",
                (user_id, 1000000.0, "[]", "[]", ts),
            )
            conn.commit()
            return {"capital": 1000000.0, "positions": [], "history": []}
        return {
            "capital": float(row["capital"]),
            "positions": json.loads(row["positions_json"]),
            "history": json.loads(row["history_json"]),
        }
    finally:
        conn.close()


def save_paper_account(user_id: str, capital: float, positions: list, history: list):
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE paper_accounts SET capital = ?, positions_json = ?, history_json = ?, updated_at = ? WHERE user_id = ?",
            (round(capital, 2), json.dumps(positions), json.dumps(history), now_iso(), user_id),
        )
        conn.commit()
    finally:
        conn.close()


def render_lesson_card_html(video: dict, views: int, likes: int, show_desc: bool = False):
    tier_cls = "nd-tier-paid" if video["tier"] == "paid" else "nd-tier-free"
    tier_lbl = "Paid Pro" if video["tier"] == "paid" else "Free"
    thumb_uri = get_thumb_data_uri(video["id"], video["tier"])
    img_html = (
        f'<img src="{thumb_uri}" alt="{html.escape(video["title"])}" />'
        if thumb_uri
        else '<div style="width:100%;height:100%;background:linear-gradient(135deg,#11161F,#1E293B);"></div>'
    )
    desc_html = (
        f'<p class="nd-card-desc">{html.escape(video["description"])}</p>'
        if show_desc and video.get("description")
        else ""
    )
    st.markdown(
        f"""
        <div class="nd-lesson-card">
          <div class="nd-thumb-wrap">
            {img_html}
            <div class="nd-thumb-scrim"></div>
            <div class="nd-thumb-meta">
              <span class="{tier_cls}">{tier_lbl}</span>
              <span class="nd-duration">{html.escape(video["duration"])}</span>
            </div>
          </div>
          <div class="nd-card-body">
            <h3 class="nd-card-title">{html.escape(video["title"])}</h3>
            {desc_html}
            <div class="nd-card-stats">{views} views · {likes} likes</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Session Boot ─────────────────────────────────────────────────────
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "last_notif_id" not in st.session_state:
    st.session_state.last_notif_id = None
if "nav_page" not in st.session_state:
    st.session_state.nav_page = "Overview"
if "nifty_candles" not in st.session_state:
    price = 24780.0
    rows = []
    for i in range(45):
        o = price
        c = round(o + random.uniform(-22, 24), 2)
        h = round(max(o, c) + random.uniform(4, 16), 2)
        l = round(min(o, c) - random.uniform(4, 16), 2)
        rows.append({"idx": i, "open": o, "high": h, "low": l, "close": c})
        price = c
    st.session_state.nifty_candles = rows


def fetch_current_user():
    if not st.session_state.user_id:
        return None
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (st.session_state.user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ── Auth Gate (Exact Hero Texture + Connected Login / Sign Up / Owner) ─
current_user = fetch_current_user()
if not current_user:
    st.markdown(
        """
        <div class="nd-topbar">
          <div class="nd-brand">NiftyDesk</div>
          <div class="nd-top-sub">Sumit Saxena Trading Desk</div>
        </div>
        <div class="nd-hero">
          <div class="nd-kicker">Sumit Saxena Trading Desk · Nifty 50 &amp; BankNifty</div>
          <h1 class="nd-hero-title">Master Nifty price action with risk-free live simulation./n----SUMIT SAXENA----</h1>
          <p class="nd-hero-desc">
            Practice real-time option &amp; futures entries with ₹10,00,000 paper margin, learn from structured Free and Paid video modules, and unlock premium content with instant live payment approval.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_login, tab_signup, tab_owner = st.tabs(["Log In", "Sign Up", "Owner Setup / Login"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log In", type="primary")
            if submitted:
                conn = get_conn()
                logged_in = False
                try:
                    row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
                    if row and verify_password(password, row["password_hash"]):
                        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), row["id"]))
                        conn.commit()
                        st.session_state.user_id = row["id"]
                        st.session_state.nav_page = "Owner Logs & DB" if row["role"] == "owner" else "Overview"
                        user_name, user_email = row["name"], row["email"]
                        logged_in = True
                finally:
                    conn.close()
                if logged_in:
                    log_audit("USER_LOGIN", f"{user_name} ({user_email}) logged in.")
                    st.rerun()
                else:
                    st.error("Invalid email or password.")

    with tab_signup:
        with st.form("signup_form"):
            name = st.text_input("Full Name")
            email = st.text_input("Email Address")
            phone = st.text_input("WhatsApp / Phone Number")
            password = st.text_input("Password (min 6 chars)", type="password")
            submitted = st.form_submit_button("Create Account", type="primary")
            if submitted:
                clean_email = email.strip().lower()
                if not name.strip() or not clean_email or len(password) < 6:
                    st.error("Please fill all fields (password minimum 6 characters).")
                elif clean_email == OWNER_EMAIL:
                    st.error("Use the Owner tab for the owner account.")
                else:
                    conn = get_conn()
                    created = False
                    try:
                        exists = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
                        if not exists:
                            uid = f"usr-{secrets.token_hex(6)}"
                            ts = now_iso()
                            conn.execute(
                                "INSERT INTO users (id,name,email,phone,role,password_hash,subscription_status,created_at,last_login_at) VALUES (?,?,?,?,?,?,?,?,?)",
                                (uid, name.strip(), clean_email, phone.strip(), "trader", hash_password(password), "free", ts, ts),
                            )
                            conn.commit()
                            st.session_state.user_id = uid
                            st.session_state.nav_page = "Overview"
                            created = True
                    finally:
                        conn.close()
                    if created:
                        log_audit("USER_SIGNUP", f"New trader signed up: {name.strip()} ({clean_email}, {phone.strip()})")
                        st.rerun()
                    else:
                        st.error("This email is already registered. Please log in.")

    with tab_owner:
        saved_owner_hash = get_owner_password_hash()
        needs_claim = not OWNER_PASSWORD_SECRET and not saved_owner_hash
        if needs_claim:
            st.info(f"First-run setup: claim Owner Access once for {OWNER_EMAIL}. Once saved, this form locks permanently.")
            with st.form("owner_claim_form"):
                o_email = st.text_input("Owner Email", value=OWNER_EMAIL)
                o_pass = st.text_input("Choose Strong Owner Password (min 8 chars)", type="password")
                submitted = st.form_submit_button("Save Owner Password & Enter", type="primary")
                if submitted:
                    if o_email.strip().lower() != OWNER_EMAIL or len(o_pass) < 8:
                        st.error("Email must match owner email and password must be at least 8 characters.")
                    else:
                        pw_hash = hash_password(o_pass)
                        oid = f"usr-owner-{secrets.token_hex(4)}"
                        ts = now_iso()
                        conn = get_conn()
                        try:
                            conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('owner_password_hash', ?)", (pw_hash,))
                            conn.execute(
                                "INSERT OR REPLACE INTO users (id,name,email,phone,role,password_hash,subscription_status,subscription_plan,created_at,last_login_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (oid, OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP_DISPLAY, "owner", pw_hash, "active", "Owner Access", ts, ts),
                            )
                            conn.commit()
                        finally:
                            conn.close()
                        st.session_state.user_id = oid
                        st.session_state.nav_page = "Owner Logs & DB"
                        log_audit("OWNER_CLAIMED", f"Owner account claimed ({OWNER_EMAIL}).")
                        st.rerun()
        else:
            with st.form("owner_login_form"):
                o_email = st.text_input("Owner Email", value=OWNER_EMAIL)
                o_pass = st.text_input("Owner Password", type="password")
                submitted = st.form_submit_button("Enter Owner Console", type="primary")
                if submitted:
                    valid = False
                    if OWNER_PASSWORD_SECRET:
                        valid = o_email.strip().lower() == OWNER_EMAIL and hmac.compare_digest(o_pass, OWNER_PASSWORD_SECRET)
                    elif saved_owner_hash:
                        valid = o_email.strip().lower() == OWNER_EMAIL and verify_password(o_pass, saved_owner_hash)
                    if valid:
                        conn = get_conn()
                        try:
                            row = conn.execute("SELECT * FROM users WHERE email = ?", (OWNER_EMAIL,)).fetchone()
                            if not row:
                                oid = f"usr-owner-{secrets.token_hex(4)}"
                                ts = now_iso()
                                conn.execute(
                                    "INSERT INTO users (id,name,email,phone,role,password_hash,subscription_status,subscription_plan,created_at,last_login_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                    (oid, OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP_DISPLAY, "owner", hash_password(secrets.token_hex(16)), "active", "Owner Access", ts, ts),
                                )
                                conn.commit()
                                st.session_state.user_id = oid
                            else:
                                conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), row["id"]))
                                conn.commit()
                                st.session_state.user_id = row["id"]
                        finally:
                            conn.close()
                        st.session_state.nav_page = "Owner Logs & DB"
                        st.rerun()
                    else:
                        st.error("Incorrect owner credentials.")
    st.stop()


# ── Live Auto-Notification Watcher (Updates WITHOUT Refresh) ─────────
@st.fragment(run_every=3)
def live_notification_watcher():
    u = fetch_current_user()
    if not u:
        return
    should_rerun_app = False
    conn = get_conn()
    try:
        if u["role"] == "owner":
            pending = conn.execute("SELECT COUNT(*) FROM subscriptions WHERE status = 'pending'").fetchone()[0]
            if pending > 0:
                st.warning(f"Live Alert: {pending} pending payment verification request(s) waiting in Owner Logs.")
        else:
            latest = conn.execute(
                "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
                (u["id"],),
            ).fetchone()
            if latest and latest["id"] != st.session_state.last_notif_id:
                if latest["kind"] == "allowed":
                    st.success(f"{latest['title']}: {latest['message']}")
                    st.toast(latest["title"], icon="✅")
                    should_rerun_app = True
                elif latest["kind"] == "denied":
                    st.error(f"{latest['title']}: {latest['message']}")
                    st.toast(latest["title"], icon="❌")
                    should_rerun_app = True
                elif latest["kind"] == "pending":
                    st.info(f"{latest['title']}: {latest['message']}")
                st.session_state.last_notif_id = latest["id"]
    finally:
        conn.close()

    if should_rerun_app:
        st.rerun(scope="app")


live_notification_watcher()

# ── Top Navigation Bar (Matches Screenshot Header) ───────────────────
nav_items = ["Overview", "Paper Simulator", "Video Library", "Subscribe & Verify"]
if current_user["role"] == "owner":
    nav_items.append("Owner Logs & DB")

if st.session_state.nav_page not in nav_items:
    st.session_state.nav_page = "Overview"

top_l, top_r = st.columns([3, 1.2])
with top_l:
    st.markdown(
        f'<div class="nd-brand" style="padding-top:4px;">NiftyDesk <span style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:0.78rem;font-weight:500;color:#94A3B8;margin-left:10px;">{html.escape(current_user["name"])} · {html.escape(current_user["subscription_status"].upper())}</span></div>',
        unsafe_allow_html=True,
    )
with top_r:
    if st.button("Log Out", key="top_logout", use_container_width=True):
        st.session_state.user_id = None
        st.session_state.last_notif_id = None
        st.session_state.nav_page = "Overview"
        st.rerun()

st.markdown('<div style="border-bottom:1px solid #232B3A;margin:6px 0 14px 0;"></div>', unsafe_allow_html=True)

nav_cols = st.columns(len(nav_items))
for idx, label in enumerate(nav_items):
    btn_type = "primary" if st.session_state.nav_page == label else "secondary"
    if nav_cols[idx].button(label, key=f"nav-{label}", type=btn_type, use_container_width=True):
        st.session_state.nav_page = label
        st.rerun()

page = st.session_state.nav_page


# ── PAGE 0: Overview (Exact Match to Both Screenshots!) ──────────────
if page == "Overview":
    st.markdown(
        """
        <div class="nd-hero">
          <div class="nd-kicker">Sumit Saxena Trading Desk · Nifty 50 &amp; BankNifty</div>
          <h1 class="nd-hero-title">Master Nifty price action with risk-free live simulation.</h1>
          <p class="nd-hero-desc">
            Practice real-time option &amp; futures entries with ₹10,00,000 paper margin, learn from structured Free and Paid video modules, and unlock premium content with instant live payment approval.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cta1, cta2, _ = st.columns([1.4, 1.4, 2.2])
    if cta1.button("Open Paper Simulator  →", type="primary", use_container_width=True):
        st.session_state.nav_page = "Paper Simulator"
        st.rerun()
    if cta2.button("▷  Browse Video Library", type="secondary", use_container_width=True):
        st.session_state.nav_page = "Video Library"
        st.rerun()

    st.markdown(
        """
        <div class="nd-section-head" style="margin-top:42px;">
          <div>
            <h2 class="nd-section-title">Featured Lessons</h2>
            <p class="nd-section-sub">Preview both Free foundations and Paid Pro strategy releases.</p>
          </div>
          <div class="nd-section-link">View all videos</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    conn = get_conn()
    try:
        feat_videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC LIMIT 4").fetchall()]
        feat_stats = {
            v["id"]: (
                conn.execute("SELECT COUNT(*) FROM video_views WHERE video_id = ?", (v["id"],)).fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM video_likes WHERE video_id = ?", (v["id"],)).fetchone()[0],
            )
            for v in feat_videos
        }
    finally:
        conn.close()

    fcols = st.columns(2)
    for i, v in enumerate(feat_videos):
        vw, lk = feat_stats[v["id"]]
        with fcols[i % 2]:
            render_lesson_card_html(v, vw, lk, show_desc=False)


# ── PAGE 1: Paper Trading Simulator ──────────────────────────────────
elif page == "Paper Simulator":
    st.markdown('<h1 style="margin-bottom:4px;">Nifty 50 Paper Trading Simulator</h1>', unsafe_allow_html=True)
    candles = st.session_state.nifty_candles
    if st.button("Simulate Next Market Tick", type="primary"):
        last = candles[-1]
        o = last["close"]
        c = round(o + random.uniform(-24, 26), 2)
        h = round(max(o, c) + random.uniform(3, 14), 2)
        l = round(min(o, c) - random.uniform(3, 14), 2)
        candles.append({"idx": last["idx"] + 1, "open": o, "high": h, "low": l, "close": c})
        if len(candles) > 60:
            candles.pop(0)
        st.session_state.nifty_candles = candles

    spot = candles[-1]["close"]
    atm = round(spot / 50) * 50
    acct = get_paper_account(current_user["id"])

    def est_ltp(inst: str, strike: int):
        if inst == "FUT":
            return round(spot + 18.0, 2)
        intr = max(0.0, spot - strike) if inst == "CE" else max(0.0, strike - spot)
        tv = max(8.0, 115.0 * (0.5 ** (abs(spot - strike) / 180.0)))
        return round(intr + tv, 2)

    unrealized = sum(
        (est_ltp(p["inst"], p.get("strike", atm)) - p["entry"])
        * p["qty"]
        * (1 if p["side"] == "BUY" else -1)
        for p in acct["positions"]
    )
    realized = sum(t["pnl"] for t in acct["history"])

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("NIFTY Spot", f"{spot:,.2f}")
    c2.metric("Available Margin", f"₹{acct['capital']:,.0f}")
    c3.metric("Unrealized P&L", f"₹{unrealized:,.2f}")
    c4.metric("Realized P&L", f"₹{realized:,.2f}")

    chart_col, order_col = st.columns([2.2, 1])
    with chart_col:
        df_c = pd.DataFrame(candles)
        fig = go.Figure(
            data=[
                go.Candlestick(
                    x=df_c["idx"],
                    open=df_c["open"],
                    high=df_c["high"],
                    low=df_c["low"],
                    close=df_c["close"],
                    increasing_line_color="#16A34A",
                    decreasing_line_color="#DC2626",
                )
            ]
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#11161F",
            plot_bgcolor="#0A0D12",
            xaxis_rangeslider_visible=False,
            height=380,
            margin=dict(l=12, r=12, t=24, b=12),
        )
        st.plotly_chart(fig, use_container_width=True)

    with order_col:
        st.subheader("Order Ticket")
        inst = st.selectbox("Instrument", ["CE", "PE", "FUT"])
        strike = atm
        if inst != "FUT":
            strike = st.selectbox("Strike", [atm + d * 50 for d in range(-3, 4)], index=3)
        lots = st.number_input("Lots (1 Lot = 25 Qty)", min_value=1, max_value=50, value=1)
        qty = lots * 25
        sym = "NIFTY FUT" if inst == "FUT" else f"NIFTY {strike} {inst}"
        ltp = est_ltp(inst, strike)
        margin = round(ltp * qty * (0.14 if inst == "FUT" else 1.0), 2)
        st.write(f"**{sym}** · LTP **₹{ltp:.2f}** · Est. Margin **₹{margin:,.2f}**")
        bcol, scol = st.columns(2)
        for col, side in [(bcol, "BUY"), (scol, "SELL")]:
            if col.button(side, use_container_width=True, type="primary" if side == "BUY" else "secondary"):
                if margin > acct["capital"]:
                    st.error("Insufficient paper margin.")
                else:
                    acct["capital"] -= margin
                    acct["positions"].insert(
                        0,
                        {
                            "id": secrets.token_hex(4),
                            "symbol": sym,
                            "inst": inst,
                            "strike": strike,
                            "side": side,
                            "qty": qty,
                            "entry": ltp,
                            "margin": margin,
                            "opened_at": now_iso(),
                        },
                    )
                    save_paper_account(current_user["id"], acct["capital"], acct["positions"], acct["history"])
                    st.success(f"{side} {qty} qty {sym} @ ₹{ltp:.2f}")
                    st.rerun()

        if st.button("Reset Paper Capital (₹10L)", use_container_width=True):
            save_paper_account(current_user["id"], 1000000.0, [], [])
            st.rerun()

    st.subheader("Open Positions")
    if not acct["positions"]:
        st.caption("No open positions. Place a Buy or Sell order above to practice.")
    else:
        for p in acct["positions"]:
            cur_ltp = est_ltp(p["inst"], p.get("strike", atm))
            pnl = round((cur_ltp - p["entry"]) * p["qty"] * (1 if p["side"] == "BUY" else -1), 2)
            r1, r2, r3, r4 = st.columns([2.2, 1.2, 1.2, 1])
            r1.write(f"**{p['symbol']}** ({p['side']} · {p['qty']} qty)")
            r2.write(f"Entry ₹{p['entry']:.2f} → LTP ₹{cur_ltp:.2f}")
            r3.write(f"P&L: ₹{pnl:,.2f}")
            if r4.button("Square Off", key=f"sq-{p['id']}"):
                acct["positions"] = [x for x in acct["positions"] if x["id"] != p["id"]]
                acct["capital"] += p["margin"] + pnl
                acct["history"].insert(
                    0,
                    {
                        "symbol": p["symbol"],
                        "side": p["side"],
                        "qty": p["qty"],
                        "entry": p["entry"],
                        "exit": cur_ltp,
                        "pnl": pnl,
                        "closed_at": now_iso(),
                    },
                )
                save_paper_account(current_user["id"], acct["capital"], acct["positions"], acct["history"])
                st.rerun()

    if acct["history"]:
        st.subheader("Closed Trade History")
        st.dataframe(pd.DataFrame(acct["history"]), use_container_width=True)


# ── PAGE 2: Free & Paid Video Hub ────────────────────────────────────
elif page == "Video Library":
    st.markdown(
        """
        <div class="nd-section-head">
          <div>
            <h1 class="nd-section-title" style="font-size:2rem;">Featured Lessons</h1>
            <p class="nd-section-sub">Preview both Free foundations and Paid Pro strategy releases.</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    tier_filter = st.radio("Filter", ["All", "Free", "Paid Pro"], horizontal=True)
    is_unlocked = current_user["role"] == "owner" or current_user["subscription_status"] == "active"

    conn = get_conn()
    try:
        all_videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()]
        video_stats = {}
        for v in all_videos:
            views = conn.execute("SELECT COUNT(*) FROM video_views WHERE video_id = ?", (v["id"],)).fetchone()[0]
            likes = conn.execute("SELECT COUNT(*) FROM video_likes WHERE video_id = ?", (v["id"],)).fetchone()[0]
            liked = (
                conn.execute(
                    "SELECT 1 FROM video_likes WHERE video_id = ? AND user_id = ?",
                    (v["id"], current_user["id"]),
                ).fetchone()
                is not None
            )
            video_stats[v["id"]] = (views, likes, liked)
    finally:
        conn.close()

    shown = [
        v
        for v in all_videos
        if (tier_filter == "All") or (tier_filter == "Free" and v["tier"] == "free") or (tier_filter == "Paid Pro" and v["tier"] == "paid")
    ]

    vcols = st.columns(2)
    for i, v in enumerate(shown):
        views, likes, liked = video_stats[v["id"]]
        locked = v["tier"] == "paid" and not is_unlocked
        with vcols[i % 2]:
            render_lesson_card_html(v, views, likes, show_desc=True)
            b1, b2 = st.columns(2)
            if b1.button(f"{'Unlike' if liked else 'Like'} ({likes})", key=f"lk-{v['id']}", use_container_width=True):
                conn = get_conn()
                try:
                    if liked:
                        conn.execute("DELETE FROM video_likes WHERE video_id = ? AND user_id = ?", (v["id"], current_user["id"]))
                    else:
                        conn.execute(
                            "INSERT INTO video_likes (id,video_id,user_id,user_name,user_email,liked_at) VALUES (?,?,?,?,?,?)",
                            (f"lk-{secrets.token_hex(5)}", v["id"], current_user["id"], current_user["name"], current_user["email"], now_iso()),
                        )
                    conn.commit()
                finally:
                    conn.close()
                st.rerun()

            if locked:
                if b2.button("Unlock Pro", key=f"un-{v['id']}", type="primary", use_container_width=True):
                    st.session_state.nav_page = "Subscribe & Verify"
                    st.rerun()
            else:
                if b2.button("Watch Lesson", key=f"wt-{v['id']}", type="primary", use_container_width=True):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "INSERT INTO video_views (id,video_id,user_id,user_name,user_email,viewed_at) VALUES (?,?,?,?,?,?)",
                            (f"vw-{secrets.token_hex(5)}", v["id"], current_user["id"], current_user["name"], current_user["email"], now_iso()),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    if v["file_path"] and os.path.exists(v["file_path"]):
                        st.video(v["file_path"])
                    elif v["video_url"] and is_safe_url(v["video_url"]):
                        st.video(v["video_url"])
                    else:
                        st.info(f"Lesson brief opened: {v['description']}")


# ── PAGE 3: Subscription Payment (Silent Verify -> Live Notify) ──────
elif page == "Subscribe & Verify":
    st.markdown(
        f"""
        <div class="nd-section-head">
          <div>
            <div class="nd-kicker" style="margin-bottom:6px;">Paid Membership · Instant Live Verification</div>
            <h1 class="nd-section-title" style="font-size:2rem;">Unlock Paid Pro Videos</h1>
            <p class="nd-section-sub">Pay directly to {OWNER_NAME} · UPI ID: {OWNER_UPI_ID}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    plan_key = st.selectbox(
        "Select Plan",
        list(PLANS.keys()),
        format_func=lambda k: f"{PLANS[k]['name']} — ₹{PLANS[k]['price']} ({PLANS[k]['billing']})",
    )
    plan = PLANS[plan_key]

    left, right = st.columns([1, 1.3])
    with left:
        if os.path.exists("qr.jpg"):
            st.image("qr.jpg", caption=f"Scan to pay {OWNER_NAME} ({OWNER_UPI_ID})", width=280)
        else:
            st.image(
                make_upi_qr_bytes(plan["price"], f"NiftyDesk {plan['name']}"),
                caption=f"Scan to pay ₹{plan['price']} to {OWNER_UPI_ID}",
                width=280,
            )
        st.code(OWNER_UPI_ID, language=None)
        upi_url = f"upi://pay?pa={urllib.parse.quote(OWNER_UPI_ID)}&pn={urllib.parse.quote(OWNER_NAME)}&am={plan['price']}&cu=INR"
        st.link_button(f"Pay ₹{plan['price']} via UPI App", upi_url, use_container_width=True)

    with right:
        with st.form("verify_payment_form"):
            st.subheader("Verify Payment")
            st.caption("No message needs to be sent manually — once submitted, the owner receives it silently and your screen updates live on Allow or Deny.")
            phone = st.text_input("Your WhatsApp / Phone Number", value=current_user["phone"])
            utr = st.text_input("UPI Transaction ID / UTR Number")
            note = st.text_input("Optional Note")
            submitted = st.form_submit_button("Verify Payment", type="primary", use_container_width=True)
            if submitted:
                if len(utr.strip()) < 6:
                    st.error("Please enter a valid UTR / Transaction ID (min 6 characters).")
                else:
                    sub_id = f"sub-{secrets.token_hex(5)}"
                    token = secrets.token_hex(20)
                    ts = now_iso()
                    conn = get_conn()
                    try:
                        conn.execute("UPDATE users SET phone = ? WHERE id = ?", (phone.strip(), current_user["id"]))
                        conn.execute(
                            "INSERT INTO subscriptions (id,user_id,user_name,user_email,user_phone,plan_id,plan_name,amount,utr,note,status,action_token,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (
                                sub_id,
                                current_user["id"],
                                current_user["name"],
                                current_user["email"],
                                phone.strip(),
                                plan_key,
                                plan["name"],
                                plan["price"],
                                utr.strip(),
                                note.strip(),
                                "pending",
                                token,
                                ts,
                                ts,
                            ),
                        )
                        if current_user["subscription_status"] != "active":
                            conn.execute("UPDATE users SET subscription_status = 'pending' WHERE id = ?", (current_user["id"],))
                        conn.execute(
                            "INSERT INTO notifications (id,user_id,kind,title,message,is_read,created_at) VALUES (?,?,?,?,?,0,?)",
                            (
                                f"ntf-{secrets.token_hex(5)}",
                                current_user["id"],
                                "pending",
                                "Verification Submitted",
                                f"UTR {utr.strip()} received silently. You will be notified live here as soon as the owner approves or denies.",
                                ts,
                            ),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    log_audit("PAYMENT_SUBMITTED", f"{current_user['name']} submitted {plan['name']} UTR {utr.strip()}")
                    st.success("Verification submitted silently. Keep this page open — you will be notified live without refreshing when the owner agrees or denies.")


# ── PAGE 4: Owner-Only Database & Logs ───────────────────────────────
elif page == "Owner Logs & DB" and current_user["role"] == "owner":
    st.markdown(
        """
        <div class="nd-section-head">
          <div>
            <div class="nd-kicker" style="margin-bottom:6px;">Private Database · Owner Access Only</div>
            <h1 class="nd-section-title" style="font-size:2rem;">Owner Database &amp; Verification Console</h1>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    conn = get_conn()
    try:
        subs = [dict(r) for r in conn.execute("SELECT * FROM subscriptions ORDER BY created_at DESC").fetchall()]
        users = [
            dict(r)
            for r in conn.execute(
                "SELECT id,name,email,phone,role,subscription_status,created_at,last_login_at FROM users ORDER BY created_at DESC"
            ).fetchall()
        ]
        videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()]
        views_all = [dict(r) for r in conn.execute("SELECT * FROM video_views ORDER BY viewed_at DESC").fetchall()]
        likes_all = [dict(r) for r in conn.execute("SELECT * FROM video_likes ORDER BY liked_at DESC").fetchall()]
        audits = [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 100").fetchall()]
    finally:
        conn.close()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Registered Traders", len(users))
    m2.metric("Pending Payments", sum(1 for s in subs if s["status"] == "pending"))
    m3.metric("Total Views", len(views_all))
    m4.metric("Total Likes", len(likes_all))

    t1, t2, t3, t4, t5 = st.tabs(["Payment Queue", "Users DB", "Who Viewed / Liked", "Upload Video", "Audit Trail"])

    with t1:
        if not subs:
            st.caption("No payment verification requests yet.")
        for s in subs:
            c1, c2, c3 = st.columns([3.2, 0.9, 0.9])
            c1.write(
                f"**{s['user_name']}** ({s['user_email']} · {s['user_phone']}) — {s['plan_name']} ₹{s['amount']} · UTR `{s['utr']}` · **{s['status'].upper()}**"
            )
            if c2.button("Allow", key=f"al-{s['id']}", disabled=s["status"] == "allowed", type="primary"):
                apply_subscription_decision(s["id"], "allowed", f"Owner Console ({OWNER_NAME})")
                st.rerun()
            if c3.button("Deny", key=f"dn-{s['id']}", disabled=s["status"] == "denied"):
                apply_subscription_decision(s["id"], "denied", f"Owner Console ({OWNER_NAME})")
                st.rerun()

    with t2:
        st.dataframe(pd.DataFrame(users), use_container_width=True)
        export_json = json.dumps(
            {"users": users, "videos": videos, "views": views_all, "likes": likes_all, "audit": audits},
            indent=2,
        )
        st.download_button(
            "Export Owner DB (JSON)",
            export_json,
            file_name="niftydesk-owner-db.json",
            mime="application/json",
        )

    with t3:
        if videos:
            vid_choice = st.selectbox("Select Video", videos, format_func=lambda v: f"{v['title']} ({v['tier'].upper()})")
            v_views = [x for x in views_all if x["video_id"] == vid_choice["id"]]
            v_likes = [x for x in likes_all if x["video_id"] == vid_choice["id"]]
            col_v, col_l = st.columns(2)
            col_v.subheader(f"Who Viewed ({len(v_views)})")
            col_v.dataframe(
                pd.DataFrame(v_views)[["user_name", "user_email", "viewed_at"]] if v_views else pd.DataFrame(),
                use_container_width=True,
            )
            col_l.subheader(f"Who Liked ({len(v_likes)})")
            col_l.dataframe(
                pd.DataFrame(v_likes)[["user_name", "user_email", "liked_at"]] if v_likes else pd.DataFrame(),
                use_container_width=True,
            )

    with t4:
        with st.form("upload_video_form"):
            vt = st.text_input("Lesson Title")
            vd = st.text_area("Description")
            vtier = st.radio("Tier", ["free", "paid"], horizontal=True)
            vcat = st.text_input("Category", value="Price Action")
            vdur = st.text_input("Duration", value="15:00")
            vurl = st.text_input("YouTube / MP4 URL (optional)")
            vfile = st.file_uploader("Or Upload Video File (.mp4 / .webm / .mov)", type=["mp4", "webm", "mov"])
            pub = st.form_submit_button("Publish Lesson", type="primary")
            if pub and vt.strip():
                if vurl.strip() and not is_safe_url(vurl.strip()):
                    st.error("Video URL must start with http:// or https://.")
                else:
                    saved_path = ""
                    if vfile is not None:
                        ext = os.path.splitext(vfile.name)[1].lower()
                        if ext not in ALLOWED_VIDEO_EXTS:
                            st.error("Only .mp4, .webm, or .mov files are allowed.")
                            st.stop()
                        fname = f"vid-{secrets.token_hex(6)}{ext}"
                        saved_path = os.path.join(UPLOAD_DIR, fname)
                        with open(saved_path, "wb") as f:
                            f.write(vfile.getbuffer())
                    conn = get_conn()
                    try:
                        conn.execute(
                            "INSERT INTO videos (id,title,description,tier,category,duration,video_url,file_path,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                            (f"vid-{secrets.token_hex(5)}", vt.strip(), vd.strip(), vtier, vcat.strip(), vdur.strip(), vurl.strip(), saved_path, now_iso()),
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    log_audit("VIDEO_UPLOADED", f"Published {vtier.upper()}: {vt.strip()}")
                    st.success(f"Published '{vt.strip()}'!")
                    st.rerun()

    with t5:
        st.dataframe(pd.DataFrame(audits), use_container_width=True)
