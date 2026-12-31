import base64
import hashlib
import hmac
import html
import io
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlparse

import pandas as pd
import plotly.graph_objects as go
import qrcode
import streamlit as st
from plotly.subplots import make_subplots

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG & CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="NiftyDesk · Sumit Saxena",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "niftydesk_v2.db"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def get_secret(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return str(os.environ.get(key, default)).strip()


OWNER_EMAIL = get_secret("OWNER_EMAIL", "Sheetalsriv03@gmail.com").lower()
OWNER_PASSWORD_ENV = get_secret("OWNER_PASSWORD", "")
UPI_NAME = "Sumit Saxena"
UPI_ID = "sumitsaxena1450@okicici"

PLANS = {
    "Monthly Pro": {"amount": 999, "label": "₹999 / month", "desc": "All Paid Pro strategies + live desk updates"},
    "Quarterly Pro": {"amount": 2499, "label": "₹2,499 / 3 months", "desc": "Save ₹498 + priority review"},
    "Annual Elite": {"amount": 7999, "label": "₹7,999 / year", "desc": "Best value · full year Pro access"},
}

ALLOWED_VIDEO_EXTS = {".mp4", ".webm", ".mov"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

IMAGE_ALIASES = {
    "hero": ["hero", "hero_nifty_desk"],
    "thumb_free_1": ["thumb_free_1", "thumb_free_basics"],
    "thumb_free_2": ["thumb_free_2", "thumb_free_risk"],
    "thumb_paid_1": ["thumb_paid_1", "thumb_paid_options"],
    "thumb_paid_2": ["thumb_paid_2", "thumb_paid_priceaction"],
    "qr": ["qr", "gpay_qr", "upi_qr"],
}


# ─────────────────────────────────────────────────────────────────────────────
# IMAGE HELPERS (CASE-INSENSITIVE & MULTI-EXTENSION)
# ─────────────────────────────────────────────────────────────────────────────
def find_image_file(key: str) -> Path | None:
    stems = [s.lower() for s in IMAGE_ALIASES.get(key, [key])]
    search_dirs = [BASE_DIR, BASE_DIR / "assets", BASE_DIR / "images"]
    for d in search_dirs:
        if not d.exists() or not d.is_dir():
            continue
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for stem in stems:
            for p in entries:
                if (
                    p.is_file()
                    and p.suffix.lower() in ALLOWED_IMAGE_EXTS
                    and (p.stem.lower() == stem or p.stem.lower().startswith(stem + "_"))
                ):
                    return p
    return None


@st.cache_data(ttl=60, show_spinner=False)
def img_to_data_uri(key: str) -> str:
    path = find_image_file(key)
    if not path:
        return ""
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    mime = mime_map.get(path.suffix.lower(), "image/jpeg")
    try:
        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"
    except OSError:
        return ""


def make_upi_qr_bytes(amount: int, plan_name: str) -> bytes:
    upi_url = (
        f"upi://pay?pa={quote(UPI_ID)}&pn={quote(UPI_NAME)}"
        f"&am={amount}&cu=INR&tn={quote('NiftyDesk ' + plan_name)}"
    )
    img = qrcode.make(upi_url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# SECURITY HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, hash_hex = stored.split("$", 2)
        if algo != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def safe_http_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    parsed = urlparse(u)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return u
    return ""


def esc(text: object) -> str:
    return html.escape(str(text or ""), quote=True)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    s = f"{abs(value):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        whole = ",".join(parts) + "," + last3
    return f"{sign}₹{whole}.{frac}"


# ─────────────────────────────────────────────────────────────────────────────
# DATABASE LAYER (SQLITE + CLEAN CLOSE)
# ─────────────────────────────────────────────────────────────────────────────
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                plan_status TEXT NOT NULL DEFAULT 'free',
                plan_name TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                tier TEXT NOT NULL CHECK(tier IN ('free','paid')),
                duration TEXT DEFAULT '15:00',
                video_url TEXT DEFAULT '',
                local_file TEXT DEFAULT '',
                thumb_key TEXT DEFAULT 'thumb_free_1',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS video_views (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id TEXT NOT NULL,
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL,
                viewed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS video_likes (
                video_id TEXT NOT NULL,
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL,
                liked_at TEXT NOT NULL,
                PRIMARY KEY (video_id, user_email)
            );

            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL,
                plan_name TEXT NOT NULL,
                amount INTEGER NOT NULL,
                utr TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                decided_at TEXT DEFAULT '',
                note TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS paper_accounts (
                user_email TEXT PRIMARY KEY,
                capital REAL NOT NULL DEFAULT 1000000.0
            );

            CREATE TABLE IF NOT EXISTS paper_positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                symbol TEXT NOT NULL,
                instrument TEXT NOT NULL,
                side TEXT NOT NULL,
                qty INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                exit_price REAL,
                pnl REAL NOT NULL DEFAULT 0.0,
                opened_at TEXT NOT NULL,
                closed_at TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )

        # Seed default lessons only once so deleted lessons do not return
        seeded = conn.execute("SELECT value FROM meta WHERE key='videos_seeded'").fetchone()
        if not seeded:
            default_videos = [
                (
                    "vid-free-01",
                    "Nifty 50 Market Structure & Opening Range Basics",
                    "Understand the first 15 minutes of Nifty spot, institutional liquidity sweeps, and clean opening-range breakouts.",
                    "free",
                    "14:22",
                    "",
                    "",
                    "thumb_free_1",
                    now_str(),
                ),
                (
                    "vid-free-02",
                    "Position Sizing & 1% Risk Rule for Newcomers",
                    "Learn exact lot sizing, stop-loss placement, and drawdown control before risking real capital.",
                    "free",
                    "18:45",
                    "",
                    "",
                    "thumb_free_2",
                    now_str(),
                ),
                (
                    "vid-paid-01",
                    "Weekly Option Chain Reading & Intraday OI Shifts",
                    "Track Call/Put writing traps, PCR momentum shifts, and high-probability expiry reversals.",
                    "paid",
                    "26:10",
                    "",
                    "",
                    "thumb_paid_1",
                    now_str(),
                ),
                (
                    "vid-paid-02",
                    "High-Probability Nifty Price Action Entry Playbook",
                    "Step-by-step confluence entries combining EMA 9, VWAP reclaim, and multi-timeframe structure.",
                    "paid",
                    "31:05",
                    "",
                    "",
                    "thumb_paid_2",
                    now_str(),
                ),
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO videos
                (id, title, description, tier, duration, video_url, local_file, thumb_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                default_videos,
            )
            conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('videos_seeded', '1')")

        # Optional owner bootstrap strictly from environment / Streamlit Secrets
        if OWNER_PASSWORD_ENV:
            existing = conn.execute("SELECT id FROM users WHERE email=?", (OWNER_EMAIL,)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO users (name, email, phone, password_hash, role, plan_status, plan_name, created_at)
                    VALUES (?, ?, ?, ?, 'owner', 'pro', 'Owner', ?)
                    """,
                    (UPI_NAME, OWNER_EMAIL, "+91 94545 90377", hash_password(OWNER_PASSWORD_ENV), now_str()),
                )

        conn.commit()
    finally:
        conn.close()


def log_event(conn: sqlite3.Connection, actor: str, action: str, details: str = "") -> None:
    conn.execute(
        "INSERT INTO audit_logs (actor, action, details, created_at) VALUES (?, ?, ?, ?)",
        (actor, action, details, now_str()),
    )


def has_owner_account() -> bool:
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM users WHERE role='owner' LIMIT 1").fetchone()
        return row is not None
    finally:
        conn.close()


def fetch_user(email: str) -> dict | None:
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower(),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def fetch_videos_with_counts(user_email: str = "") -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT v.*,
                (SELECT COUNT(*) FROM video_views vv WHERE vv.video_id = v.id) AS views,
                (SELECT COUNT(*) FROM video_likes vl WHERE vl.video_id = v.id) AS likes,
                (SELECT COUNT(*) FROM video_likes vl2 WHERE vl2.video_id = v.id AND vl2.user_email = ?) AS liked_by_me
            FROM videos v
            ORDER BY
                CASE WHEN v.tier = 'free' THEN 0 ELSE 1 END,
                v.created_at DESC
            """,
            (user_email.lower(),),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_thumb_key_for_video(v: dict) -> str:
    key = (v.get("thumb_key") or "").strip()
    if key and find_image_file(key):
        return key
    vid = v.get("id", "")
    if vid == "vid-free-01":
        return "thumb_free_1"
    if vid == "vid-free-02":
        return "thumb_free_2"
    if vid == "vid-paid-01":
        return "thumb_paid_1"
    if vid == "vid-paid-02":
        return "thumb_paid_2"
    return "thumb_free_1" if v.get("tier") == "free" else "thumb_paid_1"


# ─────────────────────────────────────────────────────────────────────────────
# THEME & CSS (EXACT OBSIDIAN + WARM GOLD MATCH)
# ─────────────────────────────────────────────────────────────────────────────
def inject_css() -> None:
    hero_uri = img_to_data_uri("hero")
    hero_bg = (
        f"linear-gradient(100deg, rgba(10,13,18,0.96) 0%, rgba(10,13,18,0.88) 48%, rgba(10,13,18,0.48) 100%), url('{hero_uri}')"
        if hero_uri
        else "radial-gradient(circle at 82% 28%, rgba(212,161,74,0.16), transparent 44%), linear-gradient(135deg, #0D131D 0%, #0A0D12 58%, #141923 100%)"
    )

    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Outfit:wght@600;700;800&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

        :root {{
            --nd-bg: #0A0D12;
            --nd-surface: #11161F;
            --nd-surface-2: #161C27;
            --nd-border: #232B3A;
            --nd-gold: #D4A14A;
            --nd-gold-hover: #E0B262;
            --nd-green: #4ADE80;
            --nd-red: #F87171;
            --nd-text: #F3F5F8;
            --nd-muted: #9AA5B4;
        }}

        html, body, .stApp {{
            background-color: var(--nd-bg) !important;
            background-image:
                radial-gradient(circle at 88% 8%, rgba(212,161,74,0.06), transparent 36%),
                radial-gradient(circle at 10% 90%, rgba(74,222,128,0.03), transparent 34%);
            color: var(--nd-text) !important;
            font-family: 'Plus Jakarta Sans', sans-serif !important;
        }}

        header[data-testid="stHeader"] {{
            background: rgba(10, 13, 18, 0.85) !important;
            border-bottom: 1px solid var(--nd-border);
        }}

        section[data-testid="stSidebar"] {{
            background-color: #0D1118 !important;
            border-right: 1px solid var(--nd-border) !important;
        }}

        h1, h2, h3, .nd-display {{
            font-family: 'Outfit', sans-serif !important;
            letter-spacing: -0.02em;
            color: var(--nd-text) !important;
        }}

        .nd-mono {{
            font-family: 'IBM Plex Mono', monospace !important;
            font-variant-numeric: tabular-nums;
        }}

        /* Primary warm-gold button */
        div.stButton > button[kind="primary"],
        div.stFormSubmitButton > button[kind="primary"] {{
            background-color: var(--nd-gold) !important;
            color: #0A0D12 !important;
            border: 1px solid var(--nd-gold) !important;
            font-weight: 700 !important;
            border-radius: 10px !important;
            padding: 0.55rem 1.1rem !important;
            transition: all 0.16s ease !important;
        }}
        div.stButton > button[kind="primary"]:hover,
        div.stFormSubmitButton > button[kind="primary"]:hover {{
            background-color: var(--nd-gold-hover) !important;
            border-color: var(--nd-gold-hover) !important;
            color: #0A0D12 !important;
        }}

        /* Secondary dark card button */
        div.stButton > button[kind="secondary"] {{
            background-color: var(--nd-surface-2) !important;
            color: var(--nd-text) !important;
            border: 1px solid var(--nd-border) !important;
            font-weight: 600 !important;
            border-radius: 10px !important;
            padding: 0.55rem 1.0rem !important;
        }}
        div.stButton > button[kind="secondary"]:hover {{
            border-color: var(--nd-gold) !important;
            color: var(--nd-gold) !important;
        }}

        /* Inputs */
        div[data-baseweb="input"] > div,
        div[data-baseweb="textarea"] > div,
        div[data-baseweb="select"] > div {{
            background-color: #0E131B !important;
            border-color: var(--nd-border) !important;
            color: var(--nd-text) !important;
            border-radius: 10px !important;
        }}

        /* Hero banner */
        .nd-hero {{
            background: {hero_bg};
            background-size: cover;
            background-position: center;
            border: 1px solid var(--nd-border);
            border-radius: 18px;
            padding: 56px 44px;
            margin-bottom: 24px;
            position: relative;
            overflow: hidden;
        }}
        .nd-eyebrow {{
            color: var(--nd-gold);
            font-size: 0.9rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            margin-bottom: 14px;
        }}
        .nd-hero h1 {{
            font-size: clamp(2.1rem, 4.2vw, 3.6rem);
            line-height: 1.08;
            font-weight: 800;
            margin: 0 0 18px 0;
            max-width: 720px;
            color: #FFFFFF !important;
        }}
        .nd-hero p {{
            color: #CBD3DF;
            font-size: 1.03rem;
            line-height: 1.65;
            max-width: 600px;
            margin: 0;
        }}

        /* Metric cards */
        .nd-kpi {{
            background: var(--nd-surface);
            border: 1px solid var(--nd-border);
            border-radius: 14px;
            padding: 18px 20px;
        }}
        .nd-kpi-label {{
            color: var(--nd-muted);
            font-size: 0.8rem;
            margin-bottom: 6px;
        }}
        .nd-kpi-val {{
            font-family: 'IBM Plex Mono', monospace;
            font-size: 1.38rem;
            font-weight: 600;
            color: var(--nd-text);
        }}

        /* Lesson cards */
        .nd-lesson-card {{
            background: var(--nd-surface);
            border: 1px solid var(--nd-border);
            border-radius: 16px;
            overflow: hidden;
            margin-bottom: 10px;
            transition: border-color 0.18s ease;
        }}
        .nd-lesson-card:hover {{
            border-color: rgba(212,161,74,0.55);
        }}
        .nd-thumb {{
            position: relative;
            width: 100%;
            height: 220px;
            background-size: cover;
            background-position: center;
            background-color: #121822;
            border-bottom: 1px solid var(--nd-border);
            overflow: hidden;
        }}
        .nd-thumb-scrim {{
            position: absolute;
            inset: 0;
            background: linear-gradient(180deg, rgba(10,13,18,0.06) 0%, rgba(10,13,18,0.18) 45%, rgba(10,13,18,0.92) 100%);
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            padding: 12px 16px;
        }}
        .nd-tier-free {{
            color: var(--nd-green);
            font-size: 0.82rem;
            font-weight: 600;
        }}
        .nd-tier-paid {{
            color: var(--nd-gold);
            font-size: 0.82rem;
            font-weight: 600;
        }}
        .nd-duration {{
            color: #F3F5F8;
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.8rem;
        }}
        .nd-card-body {{
            padding: 16px 18px 18px 18px;
            min-height: 124px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }}
        .nd-card-title {{
            font-family: 'Outfit', sans-serif;
            font-size: 1.12rem;
            font-weight: 700;
            color: #FFFFFF;
            line-height: 1.32;
            margin-bottom: 8px;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }}
        .nd-card-desc {{
            color: var(--nd-muted);
            font-size: 0.86rem;
            line-height: 1.48;
            margin-bottom: 12px;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
        }}
        .nd-card-meta {{
            color: var(--nd-muted);
            font-size: 0.8rem;
            font-family: 'IBM Plex Mono', monospace;
        }}

        /* Notice banners */
        .nd-notice {{
            background: var(--nd-surface);
            border: 1px solid var(--nd-border);
            border-left: 4px solid var(--nd-gold);
            border-radius: 12px;
            padding: 14px 18px;
            margin-bottom: 14px;
        }}
        .nd-notice.success {{ border-left-color: var(--nd-green); }}
        .nd-notice.error {{ border-left-color: var(--nd-red); }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_lesson_card_html(v: dict) -> str:
    tier = v.get("tier", "free")
    tier_cls = "nd-tier-free" if tier == "free" else "nd-tier-paid"
    tier_label = "Free" if tier == "free" else "Paid Pro"
    thumb_key = get_thumb_key_for_video(v)
    thumb_uri = img_to_data_uri(thumb_key)

    if thumb_uri:
        bg_style = f"background-image:url('{thumb_uri}');"
    elif tier == "free":
        bg_style = "background:radial-gradient(circle at 25% 25%, rgba(74,222,128,0.18), transparent 55%), linear-gradient(135deg,#121A24 0%,#0B0F16 100%);"
    else:
        bg_style = "background:radial-gradient(circle at 75% 25%, rgba(212,161,74,0.22), transparent 55%), linear-gradient(135deg,#1A1612 0%,#0B0F16 100%);"

    return f"""
    <div class="nd-lesson-card">
        <div class="nd-thumb" style="{bg_style}">
            <div class="nd-thumb-scrim">
                <span class="{tier_cls}">{tier_label}</span>
                <span class="nd-duration">{esc(v.get('duration') or '15:00')}</span>
            </div>
        </div>
        <div class="nd-card-body">
            <div>
                <div class="nd-card-title">{esc(v.get('title'))}</div>
                <div class="nd-card-desc">{esc(v.get('description') or 'Practical NiftyDesk trading breakdown.')}</div>
            </div>
            <div class="nd-card-meta">{int(v.get('views', 0))} views · {int(v.get('likes', 0))} likes</div>
        </div>
    </div>
    """


# ─────────────────────────────────────────────────────────────────────────────
# LIVE NOTIFICATION WATCHER (SILENT APPROVAL WITHOUT REFRESH)
# ─────────────────────────────────────────────────────────────────────────────
@st.fragment(run_every=3)
def live_status_watcher() -> None:
    user = st.session_state.get("user")
    if not user:
        return
    email = user["email"]
    conn = get_conn()
    try:
        fresh = conn.execute("SELECT plan_status, plan_name, role FROM users WHERE email=?", (email,)).fetchone()
        unread = conn.execute(
            "SELECT * FROM notifications WHERE user_email=? AND is_read=0 ORDER BY id ASC",
            (email,),
        ).fetchall()
        pending_count = 0
        if user.get("role") == "owner":
            row = conn.execute("SELECT COUNT(*) AS c FROM payments WHERE status='pending'").fetchone()
            pending_count = int(row["c"]) if row else 0

        should_rerun = False
        for n in unread:
            icon = "✅" if n["kind"] == "success" else ("❌" if n["kind"] == "error" else "🔔")
            st.toast(f"{n['title']} — {n['body']}", icon=icon)
            conn.execute("UPDATE notifications SET is_read=1 WHERE id=?", (n["id"],))
            should_rerun = True

        if fresh and fresh["plan_status"] != user.get("plan_status"):
            st.session_state["user"]["plan_status"] = fresh["plan_status"]
            st.session_state["user"]["plan_name"] = fresh["plan_name"]
            should_rerun = True

        if user.get("role") == "owner":
            prev_pending = st.session_state.get("_owner_pending_seen")
            if prev_pending is not None and pending_count > prev_pending:
                st.toast("New payment request waiting in Owner Console!", icon="💰")
                should_rerun = True
            st.session_state["_owner_pending_seen"] = pending_count

        if should_rerun:
            conn.commit()
            st.rerun(scope="app")
    finally:
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# PAPER TRADING HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def generate_ohlc(symbol: str, seed_offset: int = 0) -> pd.DataFrame:
    base = 24850.0 if symbol == "NIFTY" else 52400.0
    step = 18.0 if symbol == "NIFTY" else 55.0
    rng = int(time.time() // 15) + seed_offset
    rows = []
    price = base
    for i in range(42):
        # Deterministic pseudo-random wave
        h = hashlib.sha256(f"{symbol}:{rng}:{i}".encode()).digest()
        delta = ((h[0] / 255.0) - 0.49) * step * 2.2
        open_p = price
        close_p = round(open_p + delta, 2)
        high_p = round(max(open_p, close_p) + (h[1] / 255.0) * step, 2)
        low_p = round(min(open_p, close_p) - (h[2] / 255.0) * step, 2)
        vol = int(1200 + (h[3] / 255.0) * 4800)
        rows.append({"idx": i + 1, "Open": open_p, "High": high_p, "Low": low_p, "Close": close_p, "Volume": vol})
        price = close_p
    df = pd.DataFrame(rows)
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    return df


def render_simulator(user: dict | None) -> None:
    st.markdown("## Paper Trading Simulator")
    st.caption("Practice Nifty 50 & BankNifty futures and options with ₹10,00,000 virtual margin.")

    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    with c1:
        symbol = st.selectbox("Index", ["NIFTY", "BANKNIFTY"], key="sim_symbol")
    with c2:
        lot_size = 75 if symbol == "NIFTY" else 30
        st.markdown(f"<div class='nd-kpi'><div class='nd-kpi-label'>Lot Size</div><div class='nd-kpi-val'>{lot_size}</div></div>", unsafe_allow_html=True)
    with c3:
        if st.button("Refresh Live Tick", use_container_width=True):
            st.session_state["sim_tick"] = st.session_state.get("sim_tick", 0) + 1
            st.rerun()

    df = generate_ohlc(symbol, st.session_state.get("sim_tick", 0))
    ltp = float(df["Close"].iloc[-1])
    prev = float(df["Open"].iloc[0])
    chg = ltp - prev
    chg_pct = (chg / prev) * 100.0 if prev else 0.0

    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(f"<div class='nd-kpi'><div class='nd-kpi-label'>{symbol} Spot (Simulated)</div><div class='nd-kpi-val'>{ltp:,.2f}</div></div>", unsafe_allow_html=True)
    with k2:
        color = "#4ADE80" if chg >= 0 else "#F87171"
        st.markdown(f"<div class='nd-kpi'><div class='nd-kpi-label'>Session Move</div><div class='nd-kpi-val' style='color:{color};'>{chg:+.2f} ({chg_pct:+.2f}%)</div></div>", unsafe_allow_html=True)
    with k3:
        atm = int(round(ltp / (50 if symbol == "NIFTY" else 100)) * (50 if symbol == "NIFTY" else 100))
        st.markdown(f"<div class='nd-kpi'><div class='nd-kpi-label'>ATM Strike</div><div class='nd-kpi-val'>{atm:,}</div></div>", unsafe_allow_html=True)

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.05)
    fig.add_trace(
        go.Candlestick(
            x=df["idx"],
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            increasing_line_color="#4ADE80",
            decreasing_line_color="#F87171",
            name=symbol,
        ),
        row=1,
        col=1,
    )
    fig.add_trace(go.Scatter(x=df["idx"], y=df["EMA9"], line=dict(color="#D4A14A", width=2), name="EMA 9"), row=1, col=1)
    vol_colors = ["#4ADE80" if c >= o else "#F87171" for o, c in zip(df["Open"], df["Close"])]
    fig.add_trace(go.Bar(x=df["idx"], y=df["Volume"], marker_color=vol_colors, opacity=0.55, name="Volume"), row=2, col=1)
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#11161F",
        plot_bgcolor="#0D1219",
        height=440,
        margin=dict(l=12, r=12, t=18, b=12),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True)

    if not user:
        st.info("Log in from the sidebar to place paper orders and save your virtual P&L.")
        return

    email = user["email"]
    conn = get_conn()
    try:
        conn.execute("INSERT OR IGNORE INTO paper_accounts (user_email, capital) VALUES (?, 1000000.0)", (email,))
        conn.commit()
        acct = conn.execute("SELECT capital FROM paper_accounts WHERE user_email=?", (email,)).fetchone()
        capital = float(acct["capital"]) if acct else 1000000.0
    finally:
        conn.close()

    left, right = st.columns([1, 1.4], gap="large")
    with left:
        st.markdown("### Order Ticket")
        st.caption(f"Available Virtual Capital: **{format_inr(capital)}**")
        inst = st.selectbox("Contract", ["FUT", f"{atm} CE", f"{atm} PE"])
        side = st.radio("Side", ["BUY", "SELL"], horizontal=True)
        lots = st.number_input("Lots", min_value=1, max_value=20, value=1, step=1)
        qty = int(lots * lot_size)
        est_price = ltp if inst == "FUT" else round((145.0 if symbol == "NIFTY" else 340.0), 2)
        if st.button(f"Place {side} Order ({qty} qty)", type="primary", use_container_width=True):
            conn = get_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO paper_positions (user_email, symbol, instrument, side, qty, entry_price, status, opened_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
                    """,
                    (email, symbol, inst, side, qty, est_price, now_str()),
                )
                log_event(conn, email, "paper_order", f"{side} {symbol} {inst} x {qty} @ {est_price}")
                conn.commit()
            finally:
                conn.close()
            st.success(f"Order executed: {side} {symbol} {inst} ({qty} qty) @ {est_price:,.2f}")
            st.rerun()

        if st.button("Reset Capital to ₹10,00,000", use_container_width=True):
            conn = get_conn()
            try:
                conn.execute("UPDATE paper_accounts SET capital=1000000.0 WHERE user_email=?", (email,))
                conn.execute("DELETE FROM paper_positions WHERE user_email=?", (email,))
                conn.commit()
            finally:
                conn.close()
            st.success("Paper trading account reset.")
            st.rerun()

    with right:
        st.markdown("### Open & Closed Positions")
        conn = get_conn()
        try:
            positions = conn.execute(
                "SELECT * FROM paper_positions WHERE user_email=? ORDER BY id DESC LIMIT 20", (email,)
            ).fetchall()
        finally:
            conn.close()

        if not positions:
            st.caption("No paper trades yet.")
        else:
            for p in positions:
                p = dict(p)
                curr_p = ltp if p["instrument"] == "FUT" else round(p["entry_price"] + ((ltp - prev) * (0.45 if "CE" in p["instrument"] else -0.45)), 2)
                live_pnl = (curr_p - p["entry_price"]) * p["qty"] if p["side"] == "BUY" else (p["entry_price"] - curr_p) * p["qty"]
                if p["status"] == "open":
                    col_a, col_b = st.columns([3, 1])
                    with col_a:
                        c = "#4ADE80" if live_pnl >= 0 else "#F87171"
                        st.markdown(
                            f"**{esc(p['side'])} {esc(p['symbol'])} {esc(p['instrument'])}** · Qty `{p['qty']}` · "
                            f"Entry `{p['entry_price']:,.2f}` · Live P&L <span style='color:{c};font-family:IBM Plex Mono;'>{format_inr(live_pnl)}</span>",
                            unsafe_allow_html=True,
                        )
                    with col_b:
                        if st.button("Square Off", key=f"sq_{p['id']}", use_container_width=True):
                            conn = get_conn()
                            try:
                                conn.execute(
                                    "UPDATE paper_positions SET status='closed', exit_price=?, pnl=?, closed_at=? WHERE id=? AND user_email=?",
                                    (curr_p, live_pnl, now_str(), p["id"], email),
                                )
                                conn.execute(
                                    "UPDATE paper_accounts SET capital = capital + ? WHERE user_email=?",
                                    (live_pnl, email),
                                )
                                conn.commit()
                            finally:
                                conn.close()
                            st.rerun()
                else:
                    c = "#4ADE80" if p["pnl"] >= 0 else "#F87171"
                    st.markdown(
                        f"Closed · {esc(p['side'])} {esc(p['symbol'])} {esc(p['instrument'])} · "
                        f"P&L <span style='color:{c};font-family:IBM Plex Mono;'>{format_inr(p['pnl'])}</span>",
                        unsafe_allow_html=True,
                    )


# ─────────────────────────────────────────────────────────────────────────────
# VIDEO LIBRARY (FIXED ROW-BY-ROW 2-COL GRID + SPACING)
# ─────────────────────────────────────────────────────────────────────────────
def record_view(video_id: str, user: dict) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO video_views (video_id, user_email, user_name, viewed_at) VALUES (?, ?, ?, ?)",
            (video_id, user["email"], user["name"], now_str()),
        )
        conn.commit()
    finally:
        conn.close()


def toggle_like(video_id: str, user: dict) -> None:
    conn = get_conn()
    try:
        existing = conn.execute(
            "SELECT 1 FROM video_likes WHERE video_id=? AND user_email=?",
            (video_id, user["email"]),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM video_likes WHERE video_id=? AND user_email=?", (video_id, user["email"]))
        else:
            conn.execute(
                "INSERT INTO video_likes (video_id, user_email, user_name, liked_at) VALUES (?, ?, ?, ?)",
                (video_id, user["email"], user["name"], now_str()),
            )
        conn.commit()
    finally:
        conn.close()


def render_video_grid(videos: list[dict], user: dict | None, key_prefix: str) -> None:
    is_pro = bool(user and (user.get("role") == "owner" or user.get("plan_status") == "pro"))
    for row_start in range(0, len(videos), 2):
        row_items = videos[row_start : row_start + 2]
        row_cols = st.columns(2, gap="large")
        for idx, v in enumerate(row_items):
            with row_cols[idx]:
                st.markdown(render_lesson_card_html(v), unsafe_allow_html=True)
                b1, b2 = st.columns([1, 1.35])
                with b1:
                    liked = bool(v.get("liked_by_me"))
                    like_label = f"❤️ Liked ({int(v.get('likes', 0))})" if liked else f"Like ({int(v.get('likes', 0))})"
                    if st.button(like_label, key=f"{key_prefix}_like_{v['id']}", use_container_width=True):
                        if not user:
                            st.warning("Please log in to like videos.")
                        else:
                            toggle_like(v["id"], user)
                            st.rerun()
                with b2:
                    if v["tier"] == "free" or is_pro:
                        if st.button("Watch Lesson", key=f"{key_prefix}_watch_{v['id']}", type="primary", use_container_width=True):
                            if user:
                                record_view(v["id"], user)
                            st.session_state["active_video_id"] = v["id"]
                            st.rerun()
                    else:
                        if st.button("Unlock Pro", key=f"{key_prefix}_unlock_{v['id']}", type="primary", use_container_width=True):
                            st.session_state["page"] = "Subscribe & Verify"
                            st.rerun()
        st.markdown("<div style='height:22px'></div>", unsafe_allow_html=True)


def render_video_player(video: dict) -> None:
    st.markdown(
        f"<div class='nd-notice'><strong>Now Playing:</strong> {esc(video['title'])}</div>",
        unsafe_allow_html=True,
    )
    local_file = (video.get("local_file") or "").strip()
    url = safe_http_url(video.get("video_url", ""))
    played = False
    if local_file:
        fpath = (UPLOAD_DIR / Path(local_file).name).resolve()
        if fpath.parent == UPLOAD_DIR.resolve() and fpath.exists():
            st.video(str(fpath))
            played = True
    if not played and url:
        st.video(url)
        played = True
    if not played:
        thumb_uri = img_to_data_uri(get_thumb_key_for_video(video))
        if thumb_uri:
            st.image(thumb_uri, use_container_width=True)
        st.info(video.get("description") or "Owner can attach a YouTube link or MP4 video inside Owner Logs & DB.")
    if st.button("Close Player", key="close_player"):
        st.session_state.pop("active_video_id", None)
        st.rerun()
    st.markdown("---")


def render_videos_page(user: dict | None) -> None:
    st.markdown("## Video Library")
    st.caption("Structured Free foundations and Paid Pro strategy modules. View and like counts are public; viewer identities are visible only to the owner.")

    videos = fetch_videos_with_counts(user["email"] if user else "")
    active_id = st.session_state.get("active_video_id")
    if active_id:
        match = next((v for v in videos if v["id"] == active_id), None)
        if match:
            is_pro = bool(user and (user.get("role") == "owner" or user.get("plan_status") == "pro"))
            if match["tier"] == "free" or is_pro:
                render_video_player(match)
            else:
                st.session_state.pop("active_video_id", None)

    flt = st.radio("Filter", ["All", "Free", "Paid Pro"], horizontal=True, label_visibility="collapsed")
    if flt == "Free":
        shown = [v for v in videos if v["tier"] == "free"]
    elif flt == "Paid Pro":
        shown = [v for v in videos if v["tier"] == "paid"]
    else:
        shown = videos

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    if not shown:
        st.info("No videos in this category yet.")
    else:
        render_video_grid(shown, user, key_prefix="lib")


# ─────────────────────────────────────────────────────────────────────────────
# SILENT SUBSCRIPTION & PAYMENT VERIFICATION (NO WHATSAPP SEND)
# ─────────────────────────────────────────────────────────────────────────────
def render_subscribe_page(user: dict | None) -> None:
    st.markdown("## Subscribe & Verify")
    st.caption("Scan the GPay QR or pay via UPI ID, then submit your 12-digit UTR silently. Your page updates automatically as soon as the owner approves or denies your request.")

    if not user:
        st.info("Please log in or sign up from the sidebar before submitting payment verification.")
        return

    status = user.get("plan_status", "free")
    if status == "pro":
        st.markdown(
            f"<div class='nd-notice success'><strong>Pro Access Active</strong> — Plan: {esc(user.get('plan_name') or 'Pro')}. All Paid Pro videos are unlocked.</div>",
            unsafe_allow_html=True,
        )
    elif status == "pending":
        st.markdown(
            "<div class='nd-notice'><strong>Verification Pending</strong> — Your UTR has been sent silently to the owner. Keep this page open; you will get a live notification automatically once reviewed.</div>",
            unsafe_allow_html=True,
        )
    elif status == "denied":
        st.markdown(
            "<div class='nd-notice error'><strong>Previous Request Denied</strong> — Please verify your payment UTR and resubmit below.</div>",
            unsafe_allow_html=True,
        )

    plan_name = st.selectbox("Select Plan", list(PLANS.keys()))
    plan = PLANS[plan_name]

    col_qr, col_form = st.columns([1, 1.35], gap="large")
    with col_qr:
        qr_uri = img_to_data_uri("qr")
        if qr_uri:
            st.image(qr_uri, caption=f"{UPI_NAME} · {UPI_ID}", width=280)
        else:
            st.image(make_upi_qr_bytes(plan["amount"], plan_name), caption=f"{UPI_NAME} · {UPI_ID}", width=280)
        st.markdown(
            f"""
            <div class='nd-kpi'>
                <div class='nd-kpi-label'>UPI ID</div>
                <div class='nd-kpi-val' style='font-size:1.05rem; color:#D4A14A;'>{UPI_ID}</div>
                <div style='color:#9AA5B4; font-size:0.84rem; margin-top:6px;'>Payee: {UPI_NAME} · Amount: <strong>₹{plan['amount']:,}</strong></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_form:
        st.markdown(f"### {plan_name} — {plan['label']}")
        st.caption(plan["desc"])
        with st.form("silent_payment_form", clear_on_submit=True):
            utr = st.text_input("12-digit UPI UTR / Transaction Reference ID", placeholder="e.g. 436512345678")
            note = st.text_input("Optional note for owner", placeholder="e.g. Paid via GPay")
            submitted = st.form_submit_button("Submit Payment Silently", type="primary", use_container_width=True)
            if submitted:
                clean_utr = re.sub(r"\s+", "", utr)
                if len(clean_utr) < 8:
                    st.error("Please enter a valid UTR / transaction reference number (at least 8 characters).")
                else:
                    pid = f"pay-{int(time.time())}-{secrets.token_hex(2)}"
                    conn = get_conn()
                    try:
                        conn.execute(
                            """
                            INSERT INTO payments (id, user_email, user_name, plan_name, amount, utr, status, created_at, note)
                            VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                            """,
                            (pid, user["email"], user["name"], plan_name, plan["amount"], clean_utr, now_str(), note.strip()),
                        )
                        conn.execute("UPDATE users SET plan_status='pending', plan_name=? WHERE email=?", (plan_name, user["email"]))
                        log_event(conn, user["email"], "payment_submitted", f"{plan_name} ₹{plan['amount']} UTR={clean_utr}")
                        conn.commit()
                    finally:
                        conn.close()
                    st.session_state["user"]["plan_status"] = "pending"
                    st.session_state["user"]["plan_name"] = plan_name
                    st.success("Submitted silently! You will receive a live notification as soon as the owner decides.")
                    st.rerun()

    # Recent requests for this user
    conn = get_conn()
    try:
        my_pays = conn.execute(
            "SELECT plan_name, amount, utr, status, created_at, decided_at FROM payments WHERE user_email=? ORDER BY created_at DESC LIMIT 5",
            (user["email"],),
        ).fetchall()
    finally:
        conn.close()
    if my_pays:
        st.markdown("### Your Payment Requests")
        st.dataframe(pd.DataFrame([dict(r) for r in my_pays]), use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# OWNER CONSOLE (APPROVE/DENY + DELETE VIDEOS + IMAGE CHECK + FULL AUDIT DB)
# ─────────────────────────────────────────────────────────────────────────────
def delete_video_by_id(video_id: str, owner_email: str) -> None:
    conn = get_conn()
    try:
        row = conn.execute("SELECT title, local_file FROM videos WHERE id=?", (video_id,)).fetchone()
        if not row:
            return
        local_file = (row["local_file"] or "").strip()
        if local_file:
            fpath = (UPLOAD_DIR / Path(local_file).name).resolve()
            if fpath.parent == UPLOAD_DIR.resolve() and fpath.exists():
                try:
                    fpath.unlink()
                except OSError:
                    pass
        conn.execute("DELETE FROM video_views WHERE video_id=?", (video_id,))
        conn.execute("DELETE FROM video_likes WHERE video_id=?", (video_id,))
        conn.execute("DELETE FROM videos WHERE id=?", (video_id,))
        log_event(conn, owner_email, "video_deleted", f"{video_id} ({row['title']})")
        conn.commit()
    finally:
        conn.close()


def render_owner_console(user: dict | None) -> None:
    if not user or user.get("role") != "owner":
        st.error("Owner access only.")
        return

    st.markdown("## Owner Logs & DB")
    st.caption("Manage silent subscription approvals, videos (upload & delete), user database, and private viewer/liker logs.")

    tabs = st.tabs(["Payment Queue", "Upload & Manage Videos", "Who Viewed & Liked", "Users DB", "Audit Logs & Images"])

    # Tab 1: Payment Queue
    with tabs[0]:
        conn = get_conn()
        try:
            pays = [dict(r) for r in conn.execute("SELECT * FROM payments ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, created_at DESC").fetchall()]
        finally:
            conn.close()

        pending = [p for p in pays if p["status"] == "pending"]
        st.markdown(f"### Pending Approvals ({len(pending)})")
        if not pending:
            st.caption("No pending requests right now.")
        for p in pending:
            c1, c2, c3 = st.columns([2.6, 0.9, 0.9])
            with c1:
                st.markdown(
                    f"**{esc(p['user_name'])}** ({esc(p['user_email'])}) — **{esc(p['plan_name'])}** (₹{p['amount']:,})  \n"
                    f"UTR: `{esc(p['utr'])}` · {esc(p['created_at'])}"
                    + (f" · Note: {esc(p['note'])}" if p.get("note") else "")
                )
            with c2:
                if st.button("Allow", key=f"allow_{p['id']}", type="primary", use_container_width=True):
                    conn = get_conn()
                    try:
                        conn.execute("UPDATE payments SET status='approved', decided_at=? WHERE id=?", (now_str(), p["id"]))
                        conn.execute("UPDATE users SET plan_status='pro', plan_name=? WHERE email=?", (p["plan_name"], p["user_email"]))
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'success', ?)",
                            (p["user_email"], "Payment Approved", f"{p['plan_name']} is now active! Paid Pro videos are unlocked.", now_str()),
                        )
                        log_event(conn, user["email"], "payment_approved", f"{p['user_email']} ({p['id']})")
                        conn.commit()
                    finally:
                        conn.close()
                    st.success(f"Approved {p['user_email']}")
                    st.rerun()
            with c3:
                if st.button("Deny", key=f"deny_{p['id']}", use_container_width=True):
                    conn = get_conn()
                    try:
                        conn.execute("UPDATE payments SET status='denied', decided_at=? WHERE id=?", (now_str(), p["id"]))
                        conn.execute("UPDATE users SET plan_status='denied' WHERE email=?", (p["user_email"],))
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'error', ?)",
                            (p["user_email"], "Payment Denied", f"UTR {p['utr']} could not be verified. Please check and resubmit.", now_str()),
                        )
                        log_event(conn, user["email"], "payment_denied", f"{p['user_email']} ({p['id']})")
                        conn.commit()
                    finally:
                        conn.close()
                    st.warning(f"Denied {p['user_email']}")
                    st.rerun()
            st.markdown("---")

        if pays:
            st.markdown("### All Payment History")
            st.dataframe(pd.DataFrame(pays), use_container_width=True, hide_index=True)

    # Tab 2: Upload & Delete Videos
    with tabs[1]:
        st.markdown("### Upload New Video")
        with st.form("upload_video_form", clear_on_submit=True):
            title = st.text_input("Lesson Title")
            desc = st.text_area("Short Description")
            c1, c2, c3 = st.columns(3)
            with c1:
                tier = st.selectbox("Tier", ["free", "paid"])
            with c2:
                duration = st.text_input("Duration", value="15:00")
            with c3:
                thumb_key = st.selectbox("Thumbnail Image", ["thumb_free_1", "thumb_free_2", "thumb_paid_1", "thumb_paid_2"])
            video_url = st.text_input("YouTube / MP4 URL (optional)")
            uploaded = st.file_uploader("Or upload MP4 / WebM / MOV file", type=["mp4", "webm", "mov"])
            submitted = st.form_submit_button("Publish Video", type="primary", use_container_width=True)
            if submitted:
                clean_title = title.strip()
                if not clean_title:
                    st.error("Title is required.")
                else:
                    clean_url = safe_http_url(video_url) if video_url.strip() else ""
                    if video_url.strip() and not clean_url:
                        st.error("URL must start with https:// or http://")
                    else:
                        local_name = ""
                        if uploaded is not None:
                            ext = Path(uploaded.name).suffix.lower()
                            if ext not in ALLOWED_VIDEO_EXTS:
                                st.error("Unsupported video format. Use MP4, WebM, or MOV.")
                                st.stop()
                            local_name = f"vid_{int(time.time())}_{secrets.token_hex(3)}{ext}"
                            (UPLOAD_DIR / local_name).write_bytes(uploaded.read())
                        vid_id = f"vid-{int(time.time())}-{secrets.token_hex(2)}"
                        conn = get_conn()
                        try:
                            conn.execute(
                                """
                                INSERT INTO videos (id, title, description, tier, duration, video_url, local_file, thumb_key, created_at)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (vid_id, clean_title, desc.strip(), tier, duration.strip() or "15:00", clean_url, local_name, thumb_key, now_str()),
                            )
                            log_event(conn, user["email"], "video_uploaded", f"{vid_id} ({clean_title})")
                            conn.commit()
                        finally:
                            conn.close()
                        st.success(f"Published: {clean_title}")
                        st.rerun()

        st.markdown("### Manage Existing Videos (Delete Duplicates)")
        all_vids = fetch_videos_with_counts(user["email"])
        if not all_vids:
            st.caption("No videos in database.")
        for v in all_vids:
            c1, c2 = st.columns([4, 1])
            with c1:
                badge = "Free" if v["tier"] == "free" else "Paid Pro"
                st.markdown(
                    f"**{esc(v['title'])}** · `{badge}` · `{esc(v['duration'])}` · "
                    f"{int(v['views'])} views · {int(v['likes'])} likes · thumb: `{esc(get_thumb_key_for_video(v))}`"
                )
            with c2:
                if st.button("Delete", key=f"del_vid_{v['id']}", use_container_width=True):
                    delete_video_by_id(v["id"], user["email"])
                    st.success(f"Deleted: {v['title']}")
                    st.rerun()

    # Tab 3: Private Viewer / Liker identities
    with tabs[2]:
        conn = get_conn()
        try:
            views_rows = [dict(r) for r in conn.execute(
                """
                SELECT v.title AS video, vv.user_name, vv.user_email, vv.viewed_at
                FROM video_views vv JOIN videos v ON v.id = vv.video_id
                ORDER BY vv.id DESC LIMIT 200
                """
            ).fetchall()]
            likes_rows = [dict(r) for r in conn.execute(
                """
                SELECT v.title AS video, vl.user_name, vl.user_email, vl.liked_at
                FROM video_likes vl JOIN videos v ON v.id = vl.video_id
                ORDER BY vl.liked_at DESC LIMIT 200
                """
            ).fetchall()]
        finally:
            conn.close()

        st.markdown("### Who Viewed Each Video")
        st.dataframe(pd.DataFrame(views_rows) if views_rows else pd.DataFrame(), use_container_width=True, hide_index=True)
        st.markdown("### Who Liked Each Video")
        st.dataframe(pd.DataFrame(likes_rows) if likes_rows else pd.DataFrame(), use_container_width=True, hide_index=True)

    # Tab 4: Users DB
    with tabs[3]:
        conn = get_conn()
        try:
            users_rows = [dict(r) for r in conn.execute(
                "SELECT id, name, email, phone, role, plan_status, plan_name, created_at FROM users ORDER BY id DESC"
            ).fetchall()]
        finally:
            conn.close()
        st.dataframe(pd.DataFrame(users_rows) if users_rows else pd.DataFrame(), use_container_width=True, hide_index=True)

    # Tab 5: Audit Logs & Image Status Check
    with tabs[4]:
        st.markdown("### GitHub Image Files Status")
        status_rows = []
        for key in ["hero", "thumb_free_1", "thumb_free_2", "thumb_paid_1", "thumb_paid_2", "qr"]:
            found = find_image_file(key)
            status_rows.append(
                {
                    "Expected Name": f"{key}.jpg",
                    "Status": "✅ Found" if found else "❌ Missing",
                    "Detected File": found.name if found else "Not uploaded in repo root / assets / images",
                }
            )
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)
        if st.button("Refresh Image Cache"):
            img_to_data_uri.clear()
            st.rerun()

        st.markdown("### Audit Logs")
        conn = get_conn()
        try:
            logs_rows = [dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 150").fetchall()]
        finally:
            conn.close()
        st.dataframe(pd.DataFrame(logs_rows) if logs_rows else pd.DataFrame(), use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR NAVIGATION & AUTH
# ─────────────────────────────────────────────────────────────────────────────
def render_sidebar() -> dict | None:
    user = st.session_state.get("user")
    with st.sidebar:
        st.markdown("<div class='nd-display' style='font-size:1.55rem;font-weight:800;margin-bottom:4px;'>NiftyDesk</div>", unsafe_allow_html=True)
        st.caption("Sumit Saxena Trading Desk")

        nav_options = ["Home", "Paper Simulator", "Video Library", "Subscribe & Verify"]
        if user and user.get("role") == "owner":
            nav_options.append("Owner Logs & DB")

        current = st.session_state.get("page", "Home")
        if current not in nav_options:
            current = "Home"
        page = st.radio("Navigation", nav_options, index=nav_options.index(current), label_visibility="collapsed")
        st.session_state["page"] = page

        st.markdown("---")

        if user:
            status_label = "Owner" if user["role"] == "owner" else user.get("plan_status", "free").upper()
            st.markdown(f"**{esc(user['name'])}**  \n`{status_label}`")
            st.caption(user["email"])
            if st.button("Log Out", use_container_width=True):
                st.session_state.pop("user", None)
                st.session_state.pop("active_video_id", None)
                st.session_state["page"] = "Home"
                st.rerun()
        else:
            auth_mode = st.radio("Account", ["Log In", "Sign Up"], horizontal=True, label_visibility="collapsed")
            if auth_mode == "Log In":
                with st.form("login_form"):
                    em = st.text_input("Email")
                    pw = st.text_input("Password", type="password")
                    if st.form_submit_button("Log In", type="primary", use_container_width=True):
                        rec = fetch_user(em.strip().lower())
                        if rec and verify_password(pw, rec["password_hash"]):
                            st.session_state["user"] = {
                                k: rec[k] for k in ("id", "name", "email", "phone", "role", "plan_status", "plan_name")
                            }
                            st.rerun()
                        else:
                            st.error("Invalid email or password.")
            else:
                owner_exists = has_owner_account()
                with st.form("signup_form"):
                    nm = st.text_input("Full Name")
                    em = st.text_input("Email")
                    ph = st.text_input("Phone (optional)")
                    pw = st.text_input("Create Password (min 6 chars)", type="password")
                    if not owner_exists:
                        st.caption(f"Tip: Signing up with `{OWNER_EMAIL}` claims Owner access once.")
                    if st.form_submit_button("Create Account", type="primary", use_container_width=True):
                        clean_em = em.strip().lower()
                        if not nm.strip() or "@" not in clean_em or len(pw) < 6:
                            st.error("Enter name, valid email, and password (6+ chars).")
                        else:
                            role = "owner" if (not owner_exists and clean_em == OWNER_EMAIL) else "user"
                            plan_status = "pro" if role == "owner" else "free"
                            conn = get_conn()
                            try:
                                conn.execute(
                                    """
                                    INSERT INTO users (name, email, phone, password_hash, role, plan_status, plan_name, created_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (nm.strip(), clean_em, ph.strip(), hash_password(pw), role, plan_status, "Owner" if role == "owner" else "", now_str()),
                                )
                                log_event(conn, clean_em, "signup", f"role={role}")
                                conn.commit()
                                rec = conn.execute("SELECT * FROM users WHERE email=?", (clean_em,)).fetchone()
                                st.session_state["user"] = {
                                    k: rec[k] for k in ("id", "name", "email", "phone", "role", "plan_status", "plan_name")
                                }
                                st.rerun()
                            except sqlite3.IntegrityError:
                                st.error("This email is already registered.")
                            finally:
                                conn.close()
    return st.session_state.get("user")


# ─────────────────────────────────────────────────────────────────────────────
# HOME PAGE (EXACT HERO + FEATURED LESSONS)
# ─────────────────────────────────────────────────────────────────────────────
def render_home(user: dict | None) -> None:
    st.markdown(
        """
        <div class="nd-hero">
            <div class="nd-eyebrow">Sumit Saxena Trading Desk · Nifty 50 &amp; BankNifty</div>
            <h1>Master Nifty price action with risk-free live simulation.</h1>
            <p>Practice real-time option &amp; futures entries with ₹10,00,000 paper margin, learn from structured Free and Paid video modules, and unlock premium content with instant live payment approval.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    b1, b2, _ = st.columns([1.2, 1.2, 2.2])
    with b1:
        if st.button("Open Paper Simulator →", type="primary", use_container_width=True):
            st.session_state["page"] = "Paper Simulator"
            st.rerun()
    with b2:
        if st.button("▷ Browse Video Library", use_container_width=True):
            st.session_state["page"] = "Video Library"
            st.rerun()

    st.markdown("<div style='height:34px'></div>", unsafe_allow_html=True)

    head_l, head_r = st.columns([3, 1])
    with head_l:
        st.markdown("## Featured Lessons")
        st.caption("Preview both Free foundations and Paid Pro strategy releases.")
    with head_r:
        if st.button("View all videos", use_container_width=True):
            st.session_state["page"] = "Video Library"
            st.rerun()

    videos = fetch_videos_with_counts(user["email"] if user else "")
    featured = videos[:4]
    render_video_grid(featured, user, key_prefix="home")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ENTRYPOINT
# ─────────────────────────────────────────────────────────────────────────────
init_db()
inject_css()
current_user = render_sidebar()
live_status_watcher()

page = st.session_state.get("page", "Home")
if page == "Home":
    render_home(current_user)
elif page == "Paper Simulator":
    render_simulator(current_user)
elif page == "Video Library":
    render_videos_page(current_user)
elif page == "Subscribe & Verify":
    render_subscribe_page(current_user)
elif page == "Owner Logs & DB":
    render_owner_console(current_user)
