from __future__ import annotations

import base64
import hashlib
import hmac
import html
import io
import json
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
import streamlit as st
from plotly.subplots import make_subplots

try:
    import qrcode

    HAS_QRCODE = True
except Exception:
    HAS_QRCODE = False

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
SUPPORT_PHONE = "+91 94545 90377"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024

PLANS = {
    "Monthly Pro": {
        "amount": 999,
        "label": "₹999 / month",
        "desc": "All Paid Pro strategy modules + live desk updates",
    },
    "Quarterly Pro": {
        "amount": 2499,
        "label": "₹2,499 / 3 months",
        "desc": "Save ₹498 + priority verification",
    },
    "Annual Elite": {
        "amount": 7999,
        "label": "₹7,999 / year",
        "desc": "Best value · full year Pro access",
    },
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
# GENERAL & IMAGE HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def clean_html(raw: str) -> str:
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())


def esc(text: object) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    s = f"{abs(float(value)):.2f}"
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


def safe_http_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    parsed = urlparse(u)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return u
    return ""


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


def make_upi_qr_bytes(amount: int, plan_name: str) -> bytes | None:
    if not HAS_QRCODE:
        return None
    try:
        upi_url = (
            f"upi://pay?pa={quote(UPI_ID)}&pn={quote(UPI_NAME)}"
            f"&am={amount}&cu=INR&tn={quote('NiftyDesk ' + plan_name)}"
        )
        img = qrcode.make(upi_url)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    if df is None or df.empty:
        return b""
    return df.to_csv(index=False).encode("utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# SECURITY HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32
    )
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, hash_hex = str(stored).split("$", 2)
        if algo != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32
        )
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# DATABASE LAYER (SQLITE + SAFE SCHEMA MIGRATION)
# ─────────────────────────────────────────────────────────────────────────────
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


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

        # Safe column migration if upgrading from an older niftydesk.db
        ensure_column(conn, "users", "phone", "TEXT DEFAULT ''")
        ensure_column(conn, "users", "role", "TEXT NOT NULL DEFAULT 'user'")
        ensure_column(conn, "users", "plan_status", "TEXT NOT NULL DEFAULT 'free'")
        ensure_column(conn, "users", "plan_name", "TEXT DEFAULT ''")
        ensure_column(conn, "users", "created_at", "TEXT DEFAULT ''")

        ensure_column(conn, "videos", "description", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "duration", "TEXT DEFAULT '15:00'")
        ensure_column(conn, "videos", "video_url", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "local_file", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "thumb_key", "TEXT DEFAULT 'thumb_free_1'")
        ensure_column(conn, "videos", "created_at", "TEXT DEFAULT ''")

        ensure_column(conn, "payments", "decided_at", "TEXT DEFAULT ''")
        ensure_column(conn, "payments", "note", "TEXT DEFAULT ''")

        ensure_column(conn, "notifications", "kind", "TEXT NOT NULL DEFAULT 'info'")
        ensure_column(conn, "notifications", "is_read", "INTEGER NOT NULL DEFAULT 0")

        ensure_column(conn, "paper_positions", "exit_price", "REAL")
        ensure_column(conn, "paper_positions", "pnl", "REAL NOT NULL DEFAULT 0.0")
        ensure_column(conn, "paper_positions", "closed_at", "TEXT DEFAULT ''")

        # Seed default 4 videos once so deleted videos do not return
        seeded = conn.execute(
            "SELECT value FROM meta WHERE key='videos_seeded'"
        ).fetchone()
        if not seeded:
            default_videos = [
                (
                    "vid-free-01",
                    "Nifty 50 Market Structure & Opening Range Basics",
                    "Understand the first 15 minutes of Nifty spot, liquidity sweeps, and clean opening-range breakouts.",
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
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('videos_seeded', '1')"
            )

        # Optional owner bootstrap strictly from Streamlit Secrets / environment
        if OWNER_PASSWORD_ENV:
            existing = conn.execute(
                "SELECT id FROM users WHERE email=?", (OWNER_EMAIL,)
            ).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO users (name, email, phone, password_hash, role, plan_status, plan_name, created_at)
                    VALUES (?, ?, ?, ?, 'owner', 'pro', 'Owner', ?)
                    """,
                    (
                        UPI_NAME,
                        OWNER_EMAIL,
                        SUPPORT_PHONE,
                        hash_password(OWNER_PASSWORD_ENV),
                        now_str(),
                    ),
                )

        conn.commit()
    finally:
        conn.close()


def log_event(
    conn: sqlite3.Connection, actor: str, action: str, details: str = ""
) -> None:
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
        row = conn.execute(
            "SELECT * FROM users WHERE email=?", (email.strip().lower(),)
        ).fetchone()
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


def get_pending_payment_count() -> int:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM payments WHERE status='pending'"
        ).fetchone()
        return int(row["c"]) if row else 0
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


def delete_video_by_id(video_id: str, owner_email: str) -> None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT title, local_file FROM videos WHERE id=?", (video_id,)
        ).fetchone()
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


def export_db_snapshot() -> bytes:
    conn = get_conn()
    try:
        snapshot = {}
        for table in [
            "users",
            "videos",
            "video_views",
            "video_likes",
            "payments",
            "notifications",
            "paper_accounts",
            "paper_positions",
            "audit_logs",
        ]:
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            items = []
            for r in rows:
                d = dict(r)
                if table == "users":
                    d.pop("password_hash", None)
                items.append(d)
            snapshot[table] = items
        return json.dumps(snapshot, indent=2, ensure_ascii=False).encode("utf-8")
    finally:
        conn.close()


# ─────────────────────────────────────────────────────────────────────────────
# THEME & CSS (EXACT OBSIDIAN + WARM GOLD)
# ─────────────────────────────────────────────────────────────────────────────
def inject_css(hide_sidebar: bool = False) -> None:
    hero_uri = img_to_data_uri("hero")
    hero_bg = (
        f"linear-gradient(100deg, rgba(10,13,18,0.96) 0%, rgba(10,13,18,0.88) 48%, rgba(10,13,18,0.52) 100%), url('{hero_uri}')"
        if hero_uri
        else "radial-gradient(circle at 82% 28%, rgba(212,161,74,0.16), transparent 44%), linear-gradient(135deg, #0D131D 0%, #0A0D12 58%, #141923 100%)"
    )

    sidebar_css = (
        """
        section[data-testid="stSidebar"],
        div[data-testid="collapsedControl"] {
            display: none !important;
        }
        """
        if hide_sidebar
        else ""
    )

    css = f"""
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
        accent-color: #D4A14A;
    }}

    html, body, .stApp {{
        background-color: var(--nd-bg) !important;
        background-image:
            radial-gradient(circle at 88% 8%, rgba(212,161,74,0.07), transparent 36%),
            radial-gradient(circle at 12% 92%, rgba(74,222,128,0.03), transparent 34%);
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

    {sidebar_css}

    h1, h2, h3, .nd-display {{
        font-family: 'Outfit', sans-serif !important;
        letter-spacing: -0.02em;
        color: var(--nd-text) !important;
    }}

    .nd-mono {{
        font-family: 'IBM Plex Mono', monospace !important;
        font-variant-numeric: tabular-nums;
    }}

    div.stButton > button[kind="primary"],
    div.stFormSubmitButton > button,
    button[data-testid="baseButton-primary"],
    button[data-testid="baseButton-primaryFormSubmit"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"],
    div.stDownloadButton > button {{
        background-color: var(--nd-gold) !important;
        color: #0A0D12 !important;
        border: 1px solid var(--nd-gold) !important;
        font-weight: 700 !important;
        border-radius: 10px !important;
        padding: 0.55rem 1.05rem !important;
        transition: all 0.16s ease !important;
    }}
    div.stButton > button[kind="primary"]:hover,
    div.stFormSubmitButton > button:hover,
    button[data-testid="baseButton-primary"]:hover,
    button[data-testid="baseButton-primaryFormSubmit"]:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover,
    div.stDownloadButton > button:hover {{
        background-color: var(--nd-gold-hover) !important;
        border-color: var(--nd-gold-hover) !important;
        color: #0A0D12 !important;
    }}

    div.stButton > button[kind="secondary"],
    button[data-testid="baseButton-secondary"],
    button[data-testid="stBaseButton-secondary"] {{
        background-color: var(--nd-surface-2) !important;
        color: var(--nd-text) !important;
        border: 1px solid var(--nd-border) !important;
        font-weight: 600 !important;
        border-radius: 10px !important;
        padding: 0.55rem 1.0rem !important;
    }}
    div.stButton > button[kind="secondary"]:hover,
    button[data-testid="baseButton-secondary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover {{
        border-color: var(--nd-gold) !important;
        color: var(--nd-gold) !important;
    }}

    div[data-baseweb="tab-highlight"] {{
        background-color: var(--nd-gold) !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: var(--nd-gold) !important;
    }}
    div[role="radiogroup"] label div[data-testid="stMarkdownContainer"] p {{
        color: var(--nd-text) !important;
    }}

    div[data-baseweb="input"] > div,
    div[data-baseweb="textarea"] > div,
    div[data-baseweb="select"] > div {{
        background-color: #0E131B !important;
        border-color: var(--nd-border) !important;
        color: var(--nd-text) !important;
        border-radius: 10px !important;
    }}

    .nd-brand-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 12px 18px;
        background: rgba(17, 22, 31, 0.9);
        border: 1px solid var(--nd-border);
        border-radius: 14px;
        margin-bottom: 24px;
    }}
    .nd-brand-name {{
        font-family: 'Outfit', sans-serif;
        font-size: 1.38rem;
        font-weight: 800;
        color: #FFFFFF;
        letter-spacing: -0.02em;
    }}
    .nd-brand-sub {{
        color: var(--nd-gold);
        font-size: 0.82rem;
        font-weight: 600;
    }}

    .nd-hero {{
        background: {hero_bg};
        background-size: cover;
        background-position: center;
        border: 1px solid var(--nd-border);
        border-radius: 18px;
        padding: 52px 42px;
        margin-bottom: 22px;
        position: relative;
        overflow: hidden;
    }}
    .nd-auth-hero {{
        background: {hero_bg};
        background-size: cover;
        background-position: center;
        border: 1px solid var(--nd-border);
        border-radius: 18px;
        padding: 46px 38px;
        min-height: 440px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }}
    .nd-auth-card {{
        background: var(--nd-surface);
        border: 1px solid var(--nd-border);
        border-radius: 18px;
        padding: 24px 26px 12px 26px;
        margin-bottom: 12px;
    }}
    .nd-eyebrow {{
        color: var(--nd-gold);
        font-size: 0.88rem;
        font-weight: 600;
        letter-spacing: 0.02em;
        margin-bottom: 12px;
    }}
    .nd-hero h1, .nd-auth-hero h1 {{
        font-size: clamp(1.9rem, 3.8vw, 3.3rem);
        line-height: 1.09;
        font-weight: 800;
        margin: 0 0 16px 0;
        color: #FFFFFF !important;
    }}
    .nd-hero p, .nd-auth-hero p {{
        color: #CBD3DF;
        font-size: 1rem;
        line-height: 1.62;
        max-width: 580px;
        margin: 0;
    }}
    .nd-feature-list {{
        margin-top: 26px;
        display: grid;
        gap: 10px;
    }}
    .nd-feature-item {{
        color: #E2E8F0;
        font-size: 0.92rem;
        background: rgba(10,13,18,0.62);
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 10px;
        padding: 10px 14px;
    }}

    .nd-kpi {{
        background: var(--nd-surface);
        border: 1px solid var(--nd-border);
        border-radius: 14px;
        padding: 16px 18px;
    }}
    .nd-kpi-label {{
        color: var(--nd-muted);
        font-size: 0.78rem;
        margin-bottom: 6px;
    }}
    .nd-kpi-val {{
        font-family: 'IBM Plex Mono', monospace;
        font-size: 1.28rem;
        font-weight: 600;
        color: var(--nd-text);
    }}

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
        height: 215px;
        background-size: cover;
        background-position: center;
        background-color: #121822;
        border-bottom: 1px solid var(--nd-border);
        overflow: hidden;
    }}
    .nd-thumb-scrim {{
        position: absolute;
        inset: 0;
        background: linear-gradient(180deg, rgba(10,13,18,0.06) 0%, rgba(10,13,18,0.20) 46%, rgba(10,13,18,0.93) 100%);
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
        min-height: 126px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }}
    .nd-card-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 1.1rem;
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
        font-size: 0.85rem;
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
    """
    st.markdown(css, unsafe_allow_html=True)


def render_lesson_card_html(v: dict) -> str:
    tier = v.get("tier", "free")
    tier_cls = "nd-tier-free" if tier == "free" else "nd-tier-paid"
    tier_label = "Free" if tier == "free" else "Paid Pro"
    thumb_uri = img_to_data_uri(get_thumb_key_for_video(v))

    if thumb_uri:
        bg_style = f"background-image:url('{thumb_uri}');"
    elif tier == "free":
        bg_style = "background:radial-gradient(circle at 25% 25%, rgba(74,222,128,0.20), transparent 55%), linear-gradient(135deg,#121A24 0%,#0B0F16 100%);"
    else:
        bg_style = "background:radial-gradient(circle at 75% 25%, rgba(212,161,74,0.24), transparent 55%), linear-gradient(135deg,#1A1612 0%,#0B0F16 100%);"

    return clean_html(
        f"""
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
    )


# ─────────────────────────────────────────────────────────────────────────────
# LIVE NOTIFICATION WATCHER (VERSION-SAFE, SILENT APPROVAL WITHOUT REFRESH)
# ─────────────────────────────────────────────────────────────────────────────
def _check_live_updates() -> None:
    user = st.session_state.get("user")
    if not user:
        return
    email = user["email"]
    should_rerun = False
    conn = get_conn()
    try:
        fresh = conn.execute(
            "SELECT plan_status, plan_name, role FROM users WHERE email=?", (email,)
        ).fetchone()
        unread = conn.execute(
            "SELECT * FROM notifications WHERE user_email=? AND is_read=0 ORDER BY id ASC",
            (email,),
        ).fetchall()
        pending_count = 0
        if user.get("role") == "owner":
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM payments WHERE status='pending'"
            ).fetchone()
            pending_count = int(row["c"]) if row else 0

        for n in unread:
            icon = (
                "✅"
                if n["kind"] == "success"
                else ("❌" if n["kind"] == "error" else "🔔")
            )
            if hasattr(st, "toast"):
                st.toast(f"{n['title']} — {n['body']}", icon=icon)
            st.session_state["last_alert"] = {
                "title": n["title"],
                "body": n["body"],
                "kind": n["kind"],
                "at": n["created_at"],
            }
            conn.execute("UPDATE notifications SET is_read=1 WHERE id=?", (n["id"],))
            should_rerun = True

        if fresh and (
            fresh["plan_status"] != user.get("plan_status")
            or fresh["plan_name"] != user.get("plan_name")
            or fresh["role"] != user.get("role")
        ):
            st.session_state["user"]["plan_status"] = fresh["plan_status"]
            st.session_state["user"]["plan_name"] = fresh["plan_name"]
            st.session_state["user"]["role"] = fresh["role"]
            should_rerun = True

        if user.get("role") == "owner":
            prev_pending = st.session_state.get("_owner_pending_seen")
            if prev_pending is not None and pending_count > prev_pending:
                if hasattr(st, "toast"):
                    st.toast("New payment request received in Owner Console!", icon="💰")
                should_rerun = True
            st.session_state["_owner_pending_seen"] = pending_count

        if unread:
            conn.commit()
    finally:
        conn.close()

    if should_rerun:
        try:
            st.rerun(scope="app")
        except TypeError:
            st.rerun()


if hasattr(st, "fragment"):

    @st.fragment(run_every=3)
    def live_status_watcher() -> None:
        _check_live_updates()

elif hasattr(st, "experimental_fragment"):

    @st.experimental_fragment(run_every=3)
    def live_status_watcher() -> None:
        _check_live_updates()

else:

    def live_status_watcher() -> None:
        _check_live_updates()


# ─────────────────────────────────────────────────────────────────────────────
# LOGIN / SIGN UP FIRST SCREEN (UNIQUE KEYS TO PREVENT DUPLICATE WIDGET IDS)
# ─────────────────────────────────────────────────────────────────────────────
def render_auth_gate() -> None:
    st.markdown(
        clean_html(
            """
            <div class="nd-brand-bar">
            <div class="nd-brand-name">NiftyDesk</div>
            <div class="nd-brand-sub">Sumit Saxena Trading Desk · Nifty 50 &amp; BankNifty</div>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.22, 1], gap="large")

    with left:
        st.markdown(
            clean_html(
                """
                <div class="nd-auth-hero">
                <div>
                <div class="nd-eyebrow">Official Trading &amp; Learning Portal</div>
                <h1>Master Nifty price action with risk-free live simulation.</h1>
                <p>Sign in or create your account to access ₹10,00,000 paper trading capital, structured Free &amp; Paid Pro video modules, and instant silent payment approval.</p>
                </div>
                <div class="nd-feature-list">
                <div class="nd-feature-item">📈 Paper Trading Simulator · Nifty 50 &amp; BankNifty · Option Chain &amp; Live P&amp;L</div>
                <div class="nd-feature-item">🎬 Free &amp; Paid Pro Video Hub · Views &amp; Likes tracked securely</div>
                <div class="nd-feature-item">⚡ Silent Payment Verification · Live Allow / Deny notification without refresh</div>
                <div class="nd-feature-item">🔒 Owner Logs &amp; DB · Protected access exclusively for the desk owner</div>
                </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

    with right:
        st.markdown(
            clean_html(
                """
                <div class="nd-auth-card">
                <div class="nd-eyebrow" style="margin-bottom:6px;">Member &amp; Owner Access</div>
                <h2 style="margin:0 0 6px 0;">Welcome to NiftyDesk</h2>
                <p style="color:#9AA5B4;font-size:0.9rem;margin:0 0 4px 0;">Log in to your account or sign up as a new trader.</p>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

        with tab_login:
            with st.form("gate_login_form"):
                em = st.text_input(
                    "Email Address", placeholder="you@example.com", key="gate_login_email"
                )
                pw = st.text_input(
                    "Password",
                    type="password",
                    placeholder="Enter password",
                    key="gate_login_password",
                )
                submit_login = st.form_submit_button(
                    "Log In to NiftyDesk →", type="primary", use_container_width=True
                )
            if submit_login:
                clean_em = em.strip().lower()
                rec = fetch_user(clean_em)
                if rec and verify_password(pw, rec["password_hash"]):
                    conn = get_conn()
                    try:
                        log_event(conn, clean_em, "login", f"role={rec['role']}")
                        conn.commit()
                    finally:
                        conn.close()
                    st.session_state["user"] = {
                        k: rec[k]
                        for k in (
                            "id",
                            "name",
                            "email",
                            "phone",
                            "role",
                            "plan_status",
                            "plan_name",
                        )
                    }
                    st.session_state["page"] = (
                        "Owner Logs & DB" if rec["role"] == "owner" else "Home"
                    )
                    st.rerun()
                else:
                    st.error("Invalid email or password.")

        with tab_signup:
            owner_exists = has_owner_account()
            with st.form("gate_signup_form"):
                nm = st.text_input(
                    "Full Name", placeholder="Your full name", key="gate_signup_name"
                )
                em = st.text_input(
                    "Email Address",
                    placeholder="you@example.com",
                    key="gate_signup_email",
                )
                ph = st.text_input(
                    "Phone Number (optional)",
                    placeholder="+91 98XXXXXX10",
                    key="gate_signup_phone",
                )
                pw = st.text_input(
                    "Create Password (min 6 characters)",
                    type="password",
                    placeholder="Minimum 6 characters",
                    key="gate_signup_password",
                )
                if not owner_exists:
                    st.caption(
                        f"Owner setup: Sign up with `{OWNER_EMAIL}` to claim **Owner Logs & DB** access (one-time)."
                    )
                submit_signup = st.form_submit_button(
                    "Create Free Account →", type="primary", use_container_width=True
                )
            if submit_signup:
                clean_em = em.strip().lower()
                if not nm.strip() or "@" not in clean_em or len(pw) < 6:
                    st.error(
                        "Please enter your name, a valid email address, and a password of at least 6 characters."
                    )
                else:
                    role = (
                        "owner"
                        if (not owner_exists and clean_em == OWNER_EMAIL)
                        else "user"
                    )
                    plan_status = "pro" if role == "owner" else "free"
                    plan_name = "Owner" if role == "owner" else ""
                    created = False
                    dup = False
                    user_dict = None
                    conn = get_conn()
                    try:
                        conn.execute(
                            """
                            INSERT INTO users (name, email, phone, password_hash, role, plan_status, plan_name, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                nm.strip(),
                                clean_em,
                                ph.strip(),
                                hash_password(pw),
                                role,
                                plan_status,
                                plan_name,
                                now_str(),
                            ),
                        )
                        conn.execute(
                            "INSERT OR IGNORE INTO paper_accounts (user_email, capital) VALUES (?, 1000000.0)",
                            (clean_em,),
                        )
                        log_event(conn, clean_em, "signup", f"role={role}")
                        conn.commit()
                        rec = conn.execute(
                            "SELECT * FROM users WHERE email=?", (clean_em,)
                        ).fetchone()
                        if rec:
                            user_dict = {
                                k: rec[k]
                                for k in (
                                    "id",
                                    "name",
                                    "email",
                                    "phone",
                                    "role",
                                    "plan_status",
                                    "plan_name",
                                )
                            }
                            created = True
                    except sqlite3.IntegrityError:
                        dup = True
                    finally:
                        conn.close()

                    if dup:
                        st.error("This email is already registered. Please log in instead.")
                    elif created and user_dict:
                        st.session_state["user"] = user_dict
                        st.session_state["page"] = (
                            "Owner Logs & DB" if role == "owner" else "Home"
                        )
                        st.rerun()

        st.caption(
            f"All accounts are stored in the private database visible only to the owner. Support: {SUPPORT_PHONE}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# PAPER TRADING SIMULATOR (NIFTY 50 & BANKNIFTY + OPTION CHAIN)
# ─────────────────────────────────────────────────────────────────────────────
def generate_ohlc(symbol: str, seed_offset: int = 0) -> pd.DataFrame:
    base = 24850.0 if symbol == "NIFTY" else 52400.0
    step = 18.0 if symbol == "NIFTY" else 55.0
    rng = int(time.time() // 15) + seed_offset
    rows = []
    price = base
    for i in range(44):
        h = hashlib.sha256(f"{symbol}:{rng}:{i}".encode()).digest()
        delta = ((h[0] / 255.0) - 0.49) * step * 2.2
        open_p = price
        close_p = round(open_p + delta, 2)
        high_p = round(max(open_p, close_p) + (h[1] / 255.0) * step, 2)
        low_p = round(min(open_p, close_p) - (h[2] / 255.0) * step, 2)
        vol = int(1200 + (h[3] / 255.0) * 4800)
        rows.append(
            {
                "idx": i + 1,
                "Open": open_p,
                "High": high_p,
                "Low": low_p,
                "Close": close_p,
                "Volume": vol,
            }
        )
        price = close_p
    df = pd.DataFrame(rows)
    df["EMA9"] = df["Close"].ewm(span=9, adjust=False).mean()
    return df


def build_option_chain(symbol: str, ltp: float) -> tuple[int, list[dict], dict[str, float]]:
    strike_step = 50 if symbol == "NIFTY" else 100
    atm = int(round(ltp / strike_step) * strike_step)
    base_prem = 145.0 if symbol == "NIFTY" else 340.0
    rows = []
    price_map: dict[str, float] = {"FUT": round(ltp, 2)}

    for k in range(-3, 4):
        strike = atm + k * strike_step
        dist = ltp - strike
        ce_ltp = round(
            max(12.0, base_prem + dist * 0.52 - abs(k) * (10 if symbol == "NIFTY" else 24)),
            2,
        )
        pe_ltp = round(
            max(12.0, base_prem - dist * 0.52 - abs(k) * (10 if symbol == "NIFTY" else 24)),
            2,
        )
        h = hashlib.sha256(f"oc:{symbol}:{strike}".encode()).digest()
        rows.append(
            {
                "CE OI": f"{18 + h[0] // 4}L",
                "CE LTP": ce_ltp,
                "Strike": strike,
                "PE LTP": pe_ltp,
                "PE OI": f"{16 + h[1] // 4}L",
                "IV %": round(12.4 + (h[2] / 255.0) * 5.2, 1),
            }
        )
        price_map[f"{strike} CE"] = ce_ltp
        price_map[f"{strike} PE"] = pe_ltp
    return atm, rows, price_map


def estimate_position_ltp(
    pos: dict, spot_ltp: float, spot_open: float, price_map: dict[str, float]
) -> float:
    inst = pos["instrument"]
    if inst in price_map:
        return price_map[inst]
    move = spot_ltp - spot_open
    if "CE" in inst:
        return round(max(1.0, pos["entry_price"] + move * 0.45), 2)
    if "PE" in inst:
        return round(max(1.0, pos["entry_price"] - move * 0.45), 2)
    return round(spot_ltp, 2)


def render_simulator(user: dict) -> None:
    st.markdown("## Paper Trading Simulator")
    st.caption("Practice Nifty 50 & BankNifty futures and options with ₹10,00,000 virtual margin.")

    c1, c2, c3 = st.columns([1.2, 1.2, 1])
    with c1:
        symbol = st.selectbox("Index", ["NIFTY", "BANKNIFTY"], key="sim_symbol")
    lot_size = 75 if symbol == "NIFTY" else 30
    with c2:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Lot Size</div><div class='nd-kpi-val'>{lot_size}</div></div>",
            unsafe_allow_html=True,
        )
    with c3:
        if st.button("Refresh Live Tick", key="sim_refresh_tick", use_container_width=True):
            st.session_state["sim_tick"] = st.session_state.get("sim_tick", 0) + 1
            st.rerun()

    df = generate_ohlc(symbol, st.session_state.get("sim_tick", 0))
    ltp = float(df["Close"].iloc[-1])
    prev = float(df["Open"].iloc[0])
    chg = ltp - prev
    chg_pct = (chg / prev) * 100.0 if prev else 0.0
    atm, oc_rows, price_map = build_option_chain(symbol, ltp)

    email = user["email"]
    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO paper_accounts (user_email, capital) VALUES (?, 1000000.0)",
            (email,),
        )
        conn.commit()
        acct = conn.execute(
            "SELECT capital FROM paper_accounts WHERE user_email=?", (email,)
        ).fetchone()
        capital = float(acct["capital"]) if acct else 1000000.0
        positions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM paper_positions WHERE user_email=? ORDER BY id DESC LIMIT 40",
                (email,),
            ).fetchall()
        ]
    finally:
        conn.close()

    open_pos = [p for p in positions if p["status"] == "open"]
    closed_pos = [p for p in positions if p["status"] == "closed"]
    unrealized_total = 0.0
    for p in open_pos:
        curr_p = estimate_position_ltp(p, ltp, prev, price_map)
        pnl = (
            (curr_p - p["entry_price"]) * p["qty"]
            if p["side"] == "BUY"
            else (p["entry_price"] - curr_p) * p["qty"]
        )
        unrealized_total += pnl

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>{symbol} Spot (Simulated)</div><div class='nd-kpi-val'>{ltp:,.2f}</div></div>",
            unsafe_allow_html=True,
        )
    with k2:
        color = "#4ADE80" if chg >= 0 else "#F87171"
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Session Move</div><div class='nd-kpi-val' style='color:{color};'>{chg:+.2f} ({chg_pct:+.2f}%)</div></div>",
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Virtual Capital</div><div class='nd-kpi-val'>{format_inr(capital)}</div></div>",
            unsafe_allow_html=True,
        )
    with k4:
        pcolor = "#4ADE80" if unrealized_total >= 0 else "#F87171"
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Live Unrealized P&amp;L</div><div class='nd-kpi-val' style='color:{pcolor};'>{format_inr(unrealized_total)}</div></div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.05
    )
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
    fig.add_trace(
        go.Scatter(
            x=df["idx"], y=df["EMA9"], line=dict(color="#D4A14A", width=2), name="EMA 9"
        ),
        row=1,
        col=1,
    )
    vol_colors = [
        "#4ADE80" if c >= o else "#F87171" for o, c in zip(df["Open"], df["Close"])
    ]
    fig.add_trace(
        go.Bar(
            x=df["idx"],
            y=df["Volume"],
            marker_color=vol_colors,
            opacity=0.55,
            name="Volume",
        ),
        row=2,
        col=1,
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#11161F",
        plot_bgcolor="#0D1219",
        height=430,
        margin=dict(l=12, r=12, t=18, b=12),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    )
    st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns([1, 1.45], gap="large")
    with left:
        st.markdown("### Order Ticket")
        contract_opts = list(price_map.keys())
        inst = st.selectbox("Contract", contract_opts, index=0, key="sim_contract")
        side = st.radio("Side", ["BUY", "SELL"], horizontal=True, key="sim_side")
        lots = st.number_input("Lots", min_value=1, max_value=20, value=1, step=1, key="sim_lots")
        qty = int(lots * lot_size)
        est_price = price_map[inst]
        st.caption(f"Est. Fill Price: **₹{est_price:,.2f}** · Total Qty: **{qty}**")

        if st.button(
            f"Place {side} Order ({qty} qty)",
            key="sim_place_order",
            type="primary",
            use_container_width=True,
        ):
            conn = get_conn()
            try:
                conn.execute(
                    """
                    INSERT INTO paper_positions (user_email, symbol, instrument, side, qty, entry_price, status, opened_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
                    """,
                    (email, symbol, inst, side, qty, est_price, now_str()),
                )
                log_event(
                    conn,
                    email,
                    "paper_order",
                    f"{side} {symbol} {inst} x {qty} @ {est_price}",
                )
                conn.commit()
            finally:
                conn.close()
            st.success(f"Executed: {side} {symbol} {inst} ({qty} qty) @ {est_price:,.2f}")
            st.rerun()

        if st.button(
            "Reset Capital to ₹10,00,000", key="sim_reset_cap", use_container_width=True
        ):
            conn = get_conn()
            try:
                conn.execute(
                    "UPDATE paper_accounts SET capital=1000000.0 WHERE user_email=?",
                    (email,),
                )
                conn.execute("DELETE FROM paper_positions WHERE user_email=?", (email,))
                log_event(conn, email, "paper_reset", "Reset virtual capital to 10,00,000")
                conn.commit()
            finally:
                conn.close()
            st.success("Paper trading account reset to ₹10,00,000.")
            st.rerun()

    with right:
        st.markdown(f"### Option Chain (ATM {atm:,})")
        st.dataframe(pd.DataFrame(oc_rows), use_container_width=True, hide_index=True)

    st.markdown("---")
    h_l, h_r = st.columns([3, 1])
    with h_l:
        st.markdown(f"### Open Positions ({len(open_pos)})")
    with h_r:
        if open_pos and st.button("Square Off All", key="sim_sq_all", use_container_width=True):
            total_realized = 0.0
            conn = get_conn()
            try:
                for p in open_pos:
                    cp = estimate_position_ltp(p, ltp, prev, price_map)
                    pnl = (
                        (cp - p["entry_price"]) * p["qty"]
                        if p["side"] == "BUY"
                        else (p["entry_price"] - cp) * p["qty"]
                    )
                    total_realized += pnl
                    conn.execute(
                        "UPDATE paper_positions SET status='closed', exit_price=?, pnl=?, closed_at=? WHERE id=? AND user_email=?",
                        (cp, pnl, now_str(), p["id"], email),
                    )
                conn.execute(
                    "UPDATE paper_accounts SET capital = capital + ? WHERE user_email=?",
                    (total_realized, email),
                )
                log_event(conn, email, "paper_squareoff_all", f"pnl={total_realized:.2f}")
                conn.commit()
            finally:
                conn.close()
            st.rerun()

    if not open_pos:
        st.caption("No open positions right now.")
    else:
        for p in open_pos:
            cp = estimate_position_ltp(p, ltp, prev, price_map)
            pnl = (
                (cp - p["entry_price"]) * p["qty"]
                if p["side"] == "BUY"
                else (p["entry_price"] - cp) * p["qty"]
            )
            c_info, c_btn = st.columns([3.5, 1])
            with c_info:
                c = "#4ADE80" if pnl >= 0 else "#F87171"
                st.markdown(
                    f"**{esc(p['side'])} {esc(p['symbol'])} {esc(p['instrument'])}** · Qty `{p['qty']}` · "
                    f"Entry `{p['entry_price']:,.2f}` · LTP `{cp:,.2f}` · "
                    f"P&amp;L <span style='color:{c};font-family:IBM Plex Mono;'>{format_inr(pnl)}</span>",
                    unsafe_allow_html=True,
                )
            with c_btn:
                if st.button("Square Off", key=f"sq_{p['id']}", use_container_width=True):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "UPDATE paper_positions SET status='closed', exit_price=?, pnl=?, closed_at=? WHERE id=? AND user_email=?",
                            (cp, pnl, now_str(), p["id"], email),
                        )
                        conn.execute(
                            "UPDATE paper_accounts SET capital = capital + ? WHERE user_email=?",
                            (pnl, email),
                        )
                        log_event(conn, email, "paper_squareoff", f"id={p['id']} pnl={pnl:.2f}")
                        conn.commit()
                    finally:
                        conn.close()
                    st.rerun()

    if closed_pos:
        st.markdown("### Closed Trade History")
        closed_df = pd.DataFrame(
            [
                {
                    "Symbol": p["symbol"],
                    "Contract": p["instrument"],
                    "Side": p["side"],
                    "Qty": p["qty"],
                    "Entry": p["entry_price"],
                    "Exit": p["exit_price"],
                    "P&L (₹)": round(float(p["pnl"]), 2),
                    "Closed At": p["closed_at"],
                }
                for p in closed_pos
            ]
        )
        st.dataframe(closed_df, use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# VIDEO LIBRARY (ROW-BY-ROW 2-COL GRID + COUNTS PUBLIC, NAMES OWNER ONLY)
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
            conn.execute(
                "DELETE FROM video_likes WHERE video_id=? AND user_email=?",
                (video_id, user["email"]),
            )
        else:
            conn.execute(
                "INSERT INTO video_likes (video_id, user_email, user_name, liked_at) VALUES (?, ?, ?, ?)",
                (video_id, user["email"], user["name"], now_str()),
            )
        conn.commit()
    finally:
        conn.close()


def render_video_grid(videos: list[dict], user: dict, key_prefix: str) -> None:
    is_pro = user.get("role") == "owner" or user.get("plan_status") == "pro"
    for row_start in range(0, len(videos), 2):
        row_items = videos[row_start : row_start + 2]
        row_cols = st.columns(2, gap="large")
        for idx, v in enumerate(row_items):
            with row_cols[idx]:
                st.markdown(render_lesson_card_html(v), unsafe_allow_html=True)
                b1, b2 = st.columns([1, 1.35])
                with b1:
                    liked = bool(v.get("liked_by_me"))
                    like_label = (
                        f"❤️ Liked ({int(v.get('likes', 0))})"
                        if liked
                        else f"Like ({int(v.get('likes', 0))})"
                    )
                    if st.button(
                        like_label,
                        key=f"{key_prefix}_like_{v['id']}",
                        use_container_width=True,
                    ):
                        toggle_like(v["id"], user)
                        st.rerun()
                with b2:
                    if v["tier"] == "free" or is_pro:
                        if st.button(
                            "Watch Lesson",
                            key=f"{key_prefix}_watch_{v['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            record_view(v["id"], user)
                            st.session_state["active_video_id"] = v["id"]
                            st.rerun()
                    else:
                        if st.button(
                            "Unlock Pro",
                            key=f"{key_prefix}_unlock_{v['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            st.session_state["page"] = "Subscribe & Verify"
                            st.rerun()
        st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)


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
        st.info(
            video.get("description")
            or "Owner can attach a YouTube link or MP4 video inside Owner Logs & DB."
        )
    if st.button("Close Player", key="close_player"):
        st.session_state.pop("active_video_id", None)
        st.rerun()
    st.markdown("---")


def render_videos_page(user: dict) -> None:
    st.markdown("## Video Library")
    st.caption(
        "Structured Free foundations and Paid Pro strategy modules. View and like counts are public; viewer identities are strictly owner-only."
    )

    videos = fetch_videos_with_counts(user["email"])
    active_id = st.session_state.get("active_video_id")
    if active_id:
        match = next((v for v in videos if v["id"] == active_id), None)
        if match:
            is_pro = user.get("role") == "owner" or user.get("plan_status") == "pro"
            if match["tier"] == "free" or is_pro:
                render_video_player(match)
            else:
                st.session_state.pop("active_video_id", None)

    flt = st.radio(
        "Filter",
        ["All", "Free", "Paid Pro"],
        horizontal=True,
        label_visibility="collapsed",
        key="lib_filter",
    )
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
def render_subscribe_page(user: dict) -> None:
    st.markdown("## Subscribe & Verify")
    st.caption(
        "Scan the GPay QR or pay via UPI ID, then submit your UTR silently. You will receive a live notification automatically as soon as the owner approves or denies — no message sending or page refresh needed."
    )

    status = user.get("plan_status", "free")
    if status == "pro":
        st.markdown(
            f"<div class='nd-notice success'><strong>Pro Access Active</strong> — Plan: {esc(user.get('plan_name') or 'Pro')}. All Paid Pro videos are unlocked.</div>",
            unsafe_allow_html=True,
        )
    elif status == "pending":
        st.markdown(
            "<div class='nd-notice'><strong>Verification Pending</strong> — Your payment request was sent silently to the owner. Stay on the app and you will be notified live once decided.</div>",
            unsafe_allow_html=True,
        )
    elif status == "denied":
        st.markdown(
            "<div class='nd-notice error'><strong>Previous Request Denied</strong> — Please verify your UTR / payment details and submit again below.</div>",
            unsafe_allow_html=True,
        )

    plan_name = st.selectbox("Select Plan", list(PLANS.keys()), key="sub_plan_select")
    plan = PLANS[plan_name]

    col_qr, col_form = st.columns([1, 1.35], gap="large")
    with col_qr:
        qr_uri = img_to_data_uri("qr")
        if qr_uri:
            st.image(qr_uri, caption=f"{UPI_NAME} · {UPI_ID}", width=280)
        else:
            qr_bytes = make_upi_qr_bytes(plan["amount"], plan_name)
            if qr_bytes:
                st.image(qr_bytes, caption=f"{UPI_NAME} · {UPI_ID}", width=280)
            else:
                st.info(f"Pay via UPI ID: **{UPI_ID}**")

        st.markdown(
            clean_html(
                f"""
                <div class='nd-kpi'>
                <div class='nd-kpi-label'>UPI ID</div>
                <div class='nd-kpi-val' style='font-size:1.05rem;color:#D4A14A;'>{UPI_ID}</div>
                <div style='color:#9AA5B4;font-size:0.84rem;margin-top:6px;'>Payee: {UPI_NAME} · Amount: <strong>₹{plan['amount']:,}</strong></div>
                <div style='color:#9AA5B4;font-size:0.8rem;margin-top:4px;'>Contact: {SUPPORT_PHONE}</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

    with col_form:
        st.markdown(f"### {plan_name} — {plan['label']}")
        st.caption(plan["desc"])
        with st.form("silent_payment_form", clear_on_submit=True):
            utr = st.text_input(
                "12-digit UPI UTR / Transaction Reference ID",
                placeholder="e.g. 436512345678",
                key="sub_utr",
            )
            note = st.text_input(
                "Optional note for owner", placeholder="e.g. Paid via GPay", key="sub_note"
            )
            submitted = st.form_submit_button(
                "Submit Payment Silently", type="primary", use_container_width=True
            )
        if submitted:
            clean_utr = re.sub(r"\s+", "", utr)
            if len(clean_utr) < 8:
                st.error(
                    "Please enter a valid UTR / transaction reference number (at least 8 characters)."
                )
            else:
                pid = f"pay-{int(time.time())}-{secrets.token_hex(2)}"
                conn = get_conn()
                try:
                    conn.execute(
                        """
                        INSERT INTO payments (id, user_email, user_name, plan_name, amount, utr, status, created_at, note)
                        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                        """,
                        (
                            pid,
                            user["email"],
                            user["name"],
                            plan_name,
                            plan["amount"],
                            clean_utr,
                            now_str(),
                            note.strip(),
                        ),
                    )
                    conn.execute(
                        "UPDATE users SET plan_status='pending', plan_name=? WHERE email=?",
                        (plan_name, user["email"]),
                    )
                    log_event(
                        conn,
                        user["email"],
                        "payment_submitted",
                        f"{plan_name} ₹{plan['amount']} UTR={clean_utr}",
                    )
                    conn.commit()
                finally:
                    conn.close()
                st.session_state["user"]["plan_status"] = "pending"
                st.session_state["user"]["plan_name"] = plan_name
                st.success(
                    "Payment submitted silently! You will receive a live notification automatically once reviewed."
                )
                st.rerun()

    conn = get_conn()
    try:
        my_pays = [
            dict(r)
            for r in conn.execute(
                "SELECT plan_name, amount, utr, status, created_at, decided_at FROM payments WHERE user_email=? ORDER BY created_at DESC LIMIT 10",
                (user["email"],),
            ).fetchall()
        ]
    finally:
        conn.close()

    if my_pays:
        st.markdown("### Your Payment History")
        st.dataframe(pd.DataFrame(my_pays), use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# OWNER LOGS & DB CONSOLE (OWNER ONLY)
# ─────────────────────────────────────────────────────────────────────────────
def render_owner_console(user: dict) -> None:
    if user.get("role") != "owner":
        st.error("Access denied. This database console is restricted strictly to the owner.")
        return

    st.markdown("## Owner Logs & DB")
    st.caption(
        "Full private database: live subscription approvals, video upload & delete, who viewed/liked each video, registered users, paper trading leaderboard, audit logs, and backup downloads."
    )

    conn = get_conn()
    try:
        total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        pending_pays = conn.execute(
            "SELECT COUNT(*) AS c FROM payments WHERE status='pending'"
        ).fetchone()["c"]
        total_videos = conn.execute("SELECT COUNT(*) AS c FROM videos").fetchone()["c"]
        total_views = conn.execute("SELECT COUNT(*) AS c FROM video_views").fetchone()["c"]
    finally:
        conn.close()

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Registered Users</div><div class='nd-kpi-val'>{total_users}</div></div>",
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Pending Payments</div><div class='nd-kpi-val' style='color:#D4A14A;'>{pending_pays}</div></div>",
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Total Videos</div><div class='nd-kpi-val'>{total_videos}</div></div>",
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Total Views Logged</div><div class='nd-kpi-val'>{total_views}</div></div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

    tabs = st.tabs(
        [
            "Payment Queue",
            "Upload & Manage Videos",
            "Who Viewed & Liked",
            "Users DB",
            "Paper Leaderboard",
            "Audit Logs & Backup",
        ]
    )

    with tabs[0]:
        conn = get_conn()
        try:
            pays = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM payments ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, created_at DESC"
                ).fetchall()
            ]
        finally:
            conn.close()

        pending = [p for p in pays if p["status"] == "pending"]
        st.markdown(f"### Pending Approvals ({len(pending)})")
        if not pending:
            st.caption("No pending requests right now.")
        for p in pending:
            c1, c2, c3 = st.columns([2.8, 0.9, 0.9])
            with c1:
                st.markdown(
                    f"**{esc(p['user_name'])}** ({esc(p['user_email'])}) — **{esc(p['plan_name'])}** (₹{p['amount']:,})  \n"
                    f"UTR: `{esc(p['utr'])}` · {esc(p['created_at'])}"
                    + (f" · Note: {esc(p['note'])}" if p.get("note") else "")
                )
            with c2:
                if st.button(
                    "Allow", key=f"allow_{p['id']}", type="primary", use_container_width=True
                ):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "UPDATE payments SET status='approved', decided_at=? WHERE id=?",
                            (now_str(), p["id"]),
                        )
                        conn.execute(
                            "UPDATE users SET plan_status='pro', plan_name=? WHERE email=?",
                            (p["plan_name"], p["user_email"]),
                        )
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'success', ?)",
                            (
                                p["user_email"],
                                "Payment Approved",
                                f"{p['plan_name']} is now active! Paid Pro videos are unlocked.",
                                now_str(),
                            ),
                        )
                        log_event(
                            conn,
                            user["email"],
                            "payment_approved",
                            f"{p['user_email']} ({p['id']})",
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    st.success(f"Approved {p['user_email']}")
                    st.rerun()
            with c3:
                if st.button("Deny", key=f"deny_{p['id']}", use_container_width=True):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "UPDATE payments SET status='denied', decided_at=? WHERE id=?",
                            (now_str(), p["id"]),
                        )
                        conn.execute(
                            "UPDATE users SET plan_status='denied' WHERE email=?",
                            (p["user_email"],),
                        )
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'error', ?)",
                            (
                                p["user_email"],
                                "Payment Denied",
                                f"UTR {p['utr']} could not be verified. Please check and resubmit.",
                                now_str(),
                            ),
                        )
                        log_event(
                            conn,
                            user["email"],
                            "payment_denied",
                            f"{p['user_email']} ({p['id']})",
                        )
                        conn.commit()
                    finally:
                        conn.close()
                    st.warning(f"Denied {p['user_email']}")
                    st.rerun()
            st.markdown("---")

        if pays:
            pay_df = pd.DataFrame(pays)
            st.markdown("### All Payment History")
            st.dataframe(pay_df, use_container_width=True, hide_index=True)
            st.download_button(
                "Download Payments CSV",
                data=df_to_csv_bytes(pay_df),
                file_name="niftydesk_payments.csv",
                mime="text/csv",
                key="dl_payments_csv",
            )

    with tabs[1]:
        st.markdown("### Upload New Video")
        with st.form("upload_video_form", clear_on_submit=True):
            title = st.text_input("Lesson Title", key="up_title")
            desc = st.text_area("Short Description", key="up_desc")
            c1, c2, c3 = st.columns(3)
            with c1:
                tier = st.selectbox("Tier", ["free", "paid"], key="up_tier")
            with c2:
                duration = st.text_input("Duration", value="15:00", key="up_duration")
            with c3:
                thumb_key = st.selectbox(
                    "Thumbnail Image",
                    ["thumb_free_1", "thumb_free_2", "thumb_paid_1", "thumb_paid_2"],
                    key="up_thumb",
                )
            video_url = st.text_input("YouTube / MP4 URL (optional)", key="up_url")
            uploaded = st.file_uploader(
                "Or upload MP4 / WebM / MOV file (max 50 MB)",
                type=["mp4", "webm", "mov"],
                key="up_file",
            )
            submitted = st.form_submit_button(
                "Publish Video", type="primary", use_container_width=True
            )

        if submitted:
            clean_title = title.strip()
            clean_url = safe_http_url(video_url) if video_url.strip() else ""
            if not clean_title:
                st.error("Title is required.")
            elif video_url.strip() and not clean_url:
                st.error("Video URL must start with https:// or http://")
            elif (
                uploaded is not None
                and Path(uploaded.name).suffix.lower() not in ALLOWED_VIDEO_EXTS
            ):
                st.error("Unsupported video format. Use MP4, WebM, or MOV.")
            elif uploaded is not None and uploaded.size > MAX_UPLOAD_BYTES:
                st.error("Video file is too large (max 50 MB). Use a YouTube link instead.")
            else:
                local_name = ""
                if uploaded is not None:
                    ext = Path(uploaded.name).suffix.lower()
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
                        (
                            vid_id,
                            clean_title,
                            desc.strip(),
                            tier,
                            duration.strip() or "15:00",
                            clean_url,
                            local_name,
                            thumb_key,
                            now_str(),
                        ),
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

    with tabs[2]:
        conn = get_conn()
        try:
            summary_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT v.title, v.tier,
                        (SELECT COUNT(*) FROM video_views vv WHERE vv.video_id=v.id) AS views,
                        (SELECT COUNT(*) FROM video_likes vl WHERE vl.video_id=v.id) AS likes
                    FROM videos v ORDER BY v.created_at DESC
                    """
                ).fetchall()
            ]
            views_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT v.title AS video, vv.user_name, vv.user_email, vv.viewed_at
                    FROM video_views vv JOIN videos v ON v.id = vv.video_id
                    ORDER BY vv.id DESC LIMIT 300
                    """
                ).fetchall()
            ]
            likes_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT v.title AS video, vl.user_name, vl.user_email, vl.liked_at
                    FROM video_likes vl JOIN videos v ON v.id = vl.video_id
                    ORDER BY vl.liked_at DESC LIMIT 300
                    """
                ).fetchall()
            ]
        finally:
            conn.close()

        st.markdown("### Video Engagement Summary")
        st.dataframe(
            pd.DataFrame(summary_rows) if summary_rows else pd.DataFrame(),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("### Who Viewed Each Video (Owner Only)")
        vdf = pd.DataFrame(views_rows) if views_rows else pd.DataFrame()
        st.dataframe(vdf, use_container_width=True, hide_index=True)
        if not vdf.empty:
            st.download_button(
                "Download Views CSV",
                data=df_to_csv_bytes(vdf),
                file_name="niftydesk_views.csv",
                mime="text/csv",
                key="dl_views_csv",
            )

        st.markdown("### Who Liked Each Video (Owner Only)")
        ldf = pd.DataFrame(likes_rows) if likes_rows else pd.DataFrame()
        st.dataframe(ldf, use_container_width=True, hide_index=True)
        if not ldf.empty:
            st.download_button(
                "Download Likes CSV",
                data=df_to_csv_bytes(ldf),
                file_name="niftydesk_likes.csv",
                mime="text/csv",
                key="dl_likes_csv",
            )

    with tabs[3]:
        conn = get_conn()
        try:
            users_rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name, email, phone, role, plan_status, plan_name, created_at FROM users ORDER BY id DESC"
                ).fetchall()
            ]
        finally:
            conn.close()
        udf = pd.DataFrame(users_rows) if users_rows else pd.DataFrame()
        st.dataframe(udf, use_container_width=True, hide_index=True)
        if not udf.empty:
            st.download_button(
                "Download Users CSV",
                data=df_to_csv_bytes(udf),
                file_name="niftydesk_users.csv",
                mime="text/csv",
                key="dl_users_csv",
            )

        non_owners = [u for u in users_rows if u["role"] != "owner"]
        if non_owners:
            st.markdown("### Quick Manual Access Control")
            target_em = st.selectbox(
                "Select User", [u["email"] for u in non_owners], key="owner_target_user"
            )
            mc1, mc2 = st.columns(2)
            with mc1:
                if st.button(
                    "Grant Pro Access",
                    key="owner_grant_pro",
                    type="primary",
                    use_container_width=True,
                ):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "UPDATE users SET plan_status='pro', plan_name='Manual Pro' WHERE email=?",
                            (target_em,),
                        )
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'success', ?)",
                            (
                                target_em,
                                "Pro Access Granted",
                                "The owner unlocked your Paid Pro videos!",
                                now_str(),
                            ),
                        )
                        log_event(conn, user["email"], "manual_grant_pro", target_em)
                        conn.commit()
                    finally:
                        conn.close()
                    st.success(f"Pro granted to {target_em}")
                    st.rerun()
            with mc2:
                if st.button(
                    "Revoke to Free", key="owner_revoke_free", use_container_width=True
                ):
                    conn = get_conn()
                    try:
                        conn.execute(
                            "UPDATE users SET plan_status='free', plan_name='' WHERE email=?",
                            (target_em,),
                        )
                        conn.execute(
                            "INSERT INTO notifications (user_email, title, body, kind, created_at) VALUES (?, ?, ?, 'info', ?)",
                            (
                                target_em,
                                "Plan Updated",
                                "Your account has been moved back to the Free tier.",
                                now_str(),
                            ),
                        )
                        log_event(conn, user["email"], "manual_revoke_free", target_em)
                        conn.commit()
                    finally:
                        conn.close()
                    st.warning(f"Revoked {target_em} to Free")
                    st.rerun()

    with tabs[4]:
        conn = get_conn()
        try:
            lb_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT u.name, u.email,
                        COALESCE(pa.capital, 1000000.0) AS virtual_capital,
                        ROUND(COALESCE(pa.capital, 1000000.0) - 1000000.0, 2) AS net_realized_pnl,
                        (SELECT COUNT(*) FROM paper_positions pp WHERE pp.user_email = u.email) AS total_trades,
                        (SELECT COUNT(*) FROM paper_positions pp WHERE pp.user_email = u.email AND pp.status='open') AS open_trades
                    FROM users u
                    LEFT JOIN paper_accounts pa ON pa.user_email = u.email
                    ORDER BY virtual_capital DESC
                    """
                ).fetchall()
            ]
        finally:
            conn.close()
        st.markdown("### Trader Paper P&L Leaderboard")
        st.dataframe(
            pd.DataFrame(lb_rows) if lb_rows else pd.DataFrame(),
            use_container_width=True,
            hide_index=True,
        )

    with tabs[5]:
        st.markdown("### GitHub Image Files Status")
        status_rows = []
        for key in ["hero", "thumb_free_1", "thumb_free_2", "thumb_paid_1", "thumb_paid_2", "qr"]:
            found = find_image_file(key)
            status_rows.append(
                {
                    "Expected Name": f"{key}.jpg",
                    "Status": "✅ Found" if found else "❌ Missing",
                    "Detected File": found.name if found else "Not found in root / assets / images",
                }
            )
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)
        bc1, bc2 = st.columns(2)
        with bc1:
            if st.button(
                "Refresh Image Cache", key="owner_refresh_imgs", use_container_width=True
            ):
                img_to_data_uri.clear()
                st.rerun()
        with bc2:
            st.download_button(
                "Download Full DB Backup (JSON)",
                data=export_db_snapshot(),
                file_name=f"niftydesk_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.json",
                mime="application/json",
                use_container_width=True,
                key="dl_db_json",
            )

        st.markdown("### Complete Audit Logs")
        conn = get_conn()
        try:
            logs_rows = [
                dict(r)
                for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 300").fetchall()
            ]
        finally:
            conn.close()
        log_df = pd.DataFrame(logs_rows) if logs_rows else pd.DataFrame()
        st.dataframe(log_df, use_container_width=True, hide_index=True)
        if not log_df.empty:
            st.download_button(
                "Download Audit Logs CSV",
                data=df_to_csv_bytes(log_df),
                file_name="niftydesk_audit_logs.csv",
                mime="text/csv",
                key="dl_logs_csv",
            )


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR NAVIGATION (WHEN LOGGED IN)
# ─────────────────────────────────────────────────────────────────────────────
def render_sidebar(user: dict) -> None:
    is_owner = user.get("role") == "owner"
    pending_c = get_pending_payment_count() if is_owner else 0

    with st.sidebar:
        st.markdown(
            "<div class='nd-display' style='font-size:1.55rem;font-weight:800;margin-bottom:2px;'>NiftyDesk</div>",
            unsafe_allow_html=True,
        )
        st.caption("Sumit Saxena Trading Desk")

        nav_options = ["Home", "Paper Simulator", "Video Library", "Subscribe & Verify"]
        if is_owner:
            nav_options.append("Owner Logs & DB")

        current = st.session_state.get("page", "Home")
        if current not in nav_options:
            current = "Home"

        def fmt_nav(opt: str) -> str:
            if opt == "Owner Logs & DB" and pending_c > 0:
                return f"Owner Logs & DB ({pending_c} pending)"
            return opt

        page = st.radio(
            "Navigation",
            nav_options,
            index=nav_options.index(current),
            format_func=fmt_nav,
            label_visibility="collapsed",
            key="sidebar_nav",
        )
        st.session_state["page"] = page

        st.markdown("---")
        status_label = "OWNER" if is_owner else user.get("plan_status", "free").upper()
        st.markdown(f"**{esc(user['name'])}**  \n`{status_label}`")
        st.caption(user["email"])
        if st.button("Log Out", key="sidebar_logout", use_container_width=True):
            conn = get_conn()
            try:
                log_event(conn, user["email"], "logout", "")
                conn.commit()
            finally:
                conn.close()
            for k in ["user", "active_video_id", "last_alert", "_owner_pending_seen"]:
                st.session_state.pop(k, None)
            st.session_state["page"] = "Home"
            st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# HOME PAGE (EXACT HERO + FEATURED LESSONS)
# ─────────────────────────────────────────────────────────────────────────────
def render_alert_banner() -> None:
    alert = st.session_state.get("last_alert")
    if not alert:
        return
    cls = (
        "success"
        if alert["kind"] == "success"
        else ("error" if alert["kind"] == "error" else "")
    )
    c1, c2 = st.columns([5, 0.8])
    with c1:
        st.markdown(
            f"<div class='nd-notice {cls}'><strong>{esc(alert['title'])}:</strong> {esc(alert['body'])}</div>",
            unsafe_allow_html=True,
        )
    with c2:
        if st.button("Dismiss", key="dismiss_alert", use_container_width=True):
            st.session_state.pop("last_alert", None)
            st.rerun()


def render_home(user: dict) -> None:
    render_alert_banner()

    st.markdown(
        clean_html(
            """
            <div class="nd-hero">
            <div class="nd-eyebrow">Sumit Saxena Trading Desk · Nifty 50 &amp; BankNifty</div>
            <h1>Master Nifty price action with risk-free live simulation.</h1>
            <p>Practice real-time option &amp; futures entries with ₹10,00,000 paper margin, learn from structured Free and Paid video modules, and unlock premium content with instant live payment approval.</p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    b1, b2, _ = st.columns([1.2, 1.2, 2.2])
    with b1:
        if st.button(
            "Open Paper Simulator →",
            key="home_open_sim",
            type="primary",
            use_container_width=True,
        ):
            st.session_state["page"] = "Paper Simulator"
            st.rerun()
    with b2:
        if st.button(
            "▷ Browse Video Library", key="home_browse_vids", use_container_width=True
        ):
            st.session_state["page"] = "Video Library"
            st.rerun()

    videos = fetch_videos_with_counts(user["email"])
    free_count = sum(1 for v in videos if v["tier"] == "free")
    paid_count = sum(1 for v in videos if v["tier"] == "paid")

    conn = get_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO paper_accounts (user_email, capital) VALUES (?, 1000000.0)",
            (user["email"],),
        )
        conn.commit()
        acct = conn.execute(
            "SELECT capital FROM paper_accounts WHERE user_email=?", (user["email"],)
        ).fetchone()
        cap = float(acct["capital"]) if acct else 1000000.0
    finally:
        conn.close()

    st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Paper Margin</div><div class='nd-kpi-val'>{format_inr(cap)}</div></div>",
            unsafe_allow_html=True,
        )
    with k2:
        st_lbl = (
            "OWNER" if user["role"] == "owner" else user.get("plan_status", "free").upper()
        )
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Subscription</div><div class='nd-kpi-val' style='color:#D4A14A;'>{st_lbl}</div></div>",
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Free Lessons</div><div class='nd-kpi-val'>{free_count}</div></div>",
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            f"<div class='nd-kpi'><div class='nd-kpi-label'>Paid Pro Lessons</div><div class='nd-kpi-val'>{paid_count}</div></div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:30px'></div>", unsafe_allow_html=True)
    head_l, head_r = st.columns([3, 1])
    with head_l:
        st.markdown("## Featured Lessons")
        st.caption("Preview both Free foundations and Paid Pro strategy releases.")
    with head_r:
        if st.button("View all videos", key="home_view_all", use_container_width=True):
            st.session_state["page"] = "Video Library"
            st.rerun()

    render_video_grid(videos[:4], user, key_prefix="home")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN ENTRYPOINT
# ─────────────────────────────────────────────────────────────────────────────
init_db()
current_user = st.session_state.get("user")

if not current_user:
    inject_css(hide_sidebar=True)
    render_auth_gate()
else:
    inject_css(hide_sidebar=False)
    render_sidebar(current_user)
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
