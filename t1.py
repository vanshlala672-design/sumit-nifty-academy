from __future__ import annotations

import base64
import csv
import datetime as dt
import hashlib
import hmac
import html
import io
import json
import math
import os
import random
import re
import secrets
import sqlite3
import textwrap
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

try:
    import qrcode  # type: ignore
except Exception:
    qrcode = None

# ==============================================================================
# CONFIGURATION & CONSTANTS
# ==============================================================================
APP_NAME = "NiftyDesk"
OWNER_NAME = "Sumit Saxena"
OWNER_EMAIL = "vanshlala672@gmail.com"
OWNER_EMAIL_LOWER = OWNER_EMAIL.strip().lower()
OWNER_UPI_ID = "sumitsaxena1450@okicici"
OWNER_PHONE = "+91 94545 90377"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "niftydesk_v2.db"
UPLOADS_DIR = BASE_DIR / "uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

MAX_VIDEO_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_VIDEO_EXTS = {".mp4", ".webm", ".mov"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

STARTING_CAPITAL = 1_000_000.0
LOT_SIZES = {"NIFTY": 25, "BANKNIFTY": 15}
STRIKE_STEPS = {"NIFTY": 50, "BANKNIFTY": 100}
BASE_PRICES = {"NIFTY": 24520.0, "BANKNIFTY": 52340.0}

PLANS: dict[str, dict[str, Any]] = {
    "monthly-pro": {
        "id": "monthly-pro",
        "name": "Nifty Pro Monthly",
        "price": 999,
        "billing": "Per month",
        "features": [
            "All Paid Pro strategy & expiry videos",
            "Full Weekly Option Chain playbooks",
            "Live unlock notification on approval",
            "Unlimited Nifty & BankNifty paper trading",
        ],
    },
    "quarterly-desk": {
        "id": "quarterly-desk",
        "name": "Trader Desk Quarterly",
        "price": 2499,
        "billing": "3 months",
        "features": [
            "Everything in Nifty Pro Monthly",
            "Save ₹498 over 3 monthly renewals",
            "Priority payment verification",
            "All new lessons added during quarter",
        ],
    },
    "annual-elite": {
        "id": "annual-elite",
        "name": "Mentorship Annual",
        "price": 7999,
        "billing": "12 months",
        "features": [
            "Full 12-month Paid Pro video access",
            "Save ₹3,989 vs monthly plan",
            "Complete risk & position-sizing library",
            "Continuous simulator & module updates",
        ],
    },
}

REQUIRED_IMAGE_ASSETS: list[dict[str, Any]] = [
    {"key": "hero", "expected": "hero.jpg", "aliases": ["hero", "hero_nifty_desk", "banner", "home_hero"]},
    {"key": "thumb_free_1", "expected": "thumb_free_1.jpg", "aliases": ["thumb_free_1", "thumb_free_basics", "free_1", "free_basics"]},
    {"key": "thumb_free_2", "expected": "thumb_free_2.jpg", "aliases": ["thumb_free_2", "thumb_free_risk", "free_2", "free_risk"]},
    {"key": "thumb_paid_1", "expected": "thumb_paid_1.jpg", "aliases": ["thumb_paid_1", "thumb_paid_options", "paid_1", "paid_options"]},
    {"key": "thumb_paid_2", "expected": "thumb_paid_2.jpg", "aliases": ["thumb_paid_2", "thumb_paid_priceaction", "paid_2", "paid_priceaction"]},
    {"key": "qr", "expected": "qr.jpg", "aliases": ["qr", "gpay_qr", "upi_qr", "payment_qr", "screenshot_20261231_042255_whatsapp"]},
]

# ==============================================================================
# PAGE CONFIG & OBSIDIAN-GOLD THEME CSS
# ==============================================================================
st.set_page_config(
    page_title=f"{APP_NAME} — {OWNER_NAME} Trading Desk",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="auto",
)


def clean_html(raw: str) -> str:
    """Strip leading indentation on every line so Markdown never renders HTML as a code block."""
    dedented = textwrap.dedent(raw).strip()
    return "\n".join(line.lstrip() for line in dedented.splitlines())


def inject_css(hide_sidebar: bool = False) -> None:
    sidebar_rule = """
    [data-testid="stSidebar"], [data-testid="collapsedControl"] { display: none !important; }
    """ if hide_sidebar else """
    [data-testid="stSidebar"] {
        background-color: #0D1117 !important;
        border-right: 1px solid #1E2633 !important;
    }
    """
    css = f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Outfit:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

    :root {{
        --nd-bg: #0A0D12;
        --nd-card: #11161F;
        --nd-card-2: #151B26;
        --nd-border: #232B3A;
        --nd-gold: #D4A14A;
        --nd-gold-hover: #E1B363;
        --nd-text: #F3F5F8;
        --nd-muted: #94A3B8;
        --nd-green: #4ADE80;
        --nd-red: #F87171;
    }}

    html, body, [data-testid="stAppViewContainer"], .stApp {{
        background-color: var(--nd-bg) !important;
        color: var(--nd-text) !important;
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
    }}

    [data-testid="stHeader"] {{
        background: rgba(10, 13, 18, 0.85) !important;
    }}

    {sidebar_rule}

    h1, h2, h3, h4 {{
        font-family: 'Outfit', 'Plus Jakarta Sans', sans-serif !important;
        color: var(--nd-text) !important;
        letter-spacing: -0.02em;
    }}

    .nd-mono {{
        font-family: 'IBM Plex Mono', monospace !important;
    }}

    /* Prevent dark-on-dark autofill and ensure crisp inputs */
    input, textarea {{
        color: #F3F5F8 !important;
        -webkit-text-fill-color: #F3F5F8 !important;
        caret-color: #D4A14A !important;
        background-color: #0D121A !important;
    }}
    input::placeholder, textarea::placeholder {{
        color: #64748B !important;
        -webkit-text-fill-color: #64748B !important;
    }}
    [data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {{
        background-color: #0D121A !important;
        border: 1px solid #263042 !important;
        border-radius: 10px !important;
        color: #F3F5F8 !important;
    }}
    [data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {{
        border-color: #D4A14A !important;
        box-shadow: 0 0 0 1px rgba(212, 161, 74, 0.35) !important;
    }}
    div[data-baseweb="select"] span, div[data-baseweb="select"] input {{
        color: #F3F5F8 !important;
    }}
    label, [data-testid="stWidgetLabel"] p {{
        color: #CBD5E1 !important;
        font-size: 0.86rem !important;
        font-weight: 500 !important;
    }}

    /* Override ALL Streamlit primary/form-submit/download button variants to warm gold */
    button[kind="primary"],
    button[data-testid="baseButton-primary"],
    button[data-testid="baseButton-primaryFormSubmit"],
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-primaryFormSubmit"],
    [data-testid="stFormSubmitButton"] button[kind="primary"],
    [data-testid="stFormSubmitButton"] button {{
        background: linear-gradient(135deg, #D4A14A 0%, #C08E3A 100%) !important;
        color: #0A0D12 !important;
        border: 1px solid #D4A14A !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        letter-spacing: 0.01em !important;
        transition: all 0.16s ease !important;
    }}
    button[kind="primary"]:hover,
    button[data-testid="baseButton-primary"]:hover,
    button[data-testid="baseButton-primaryFormSubmit"]:hover,
    button[data-testid="stBaseButton-primary"]:hover,
    button[data-testid="stBaseButton-primaryFormSubmit"]:hover,
    [data-testid="stFormSubmitButton"] button:hover {{
        background: linear-gradient(135deg, #E2B360 0%, #D4A14A 100%) !important;
        border-color: #E2B360 !important;
        color: #0A0D12 !important;
    }}
    button[kind="primary"] p,
    button[data-testid="baseButton-primary"] p,
    button[data-testid="stBaseButton-primary"] p,
    [data-testid="stFormSubmitButton"] button p {{
        color: #0A0D12 !important;
        font-weight: 700 !important;
    }}

    button[kind="secondary"],
    button[data-testid="baseButton-secondary"],
    button[data-testid="stBaseButton-secondary"],
    [data-testid="stDownloadButton"] button {{
        background-color: #151C28 !important;
        color: #E2E8F0 !important;
        border: 1px solid #2A3447 !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
    }}
    button[kind="secondary"]:hover,
    button[data-testid="baseButton-secondary"]:hover,
    button[data-testid="stBaseButton-secondary"]:hover,
    [data-testid="stDownloadButton"] button:hover {{
        border-color: #D4A14A !important;
        color: #F8FAFC !important;
    }}

    /* Cards & Layout Components */
    .nd-card {{
        background: #11161F;
        border: 1px solid #232B3A;
        border-radius: 14px;
        overflow: hidden;
    }}
    .nd-card-pad {{
        background: #11161F;
        border: 1px solid #232B3A;
        border-radius: 14px;
        padding: 20px 22px;
    }}
    .nd-card-body {{
        padding: 16px 18px 14px 18px;
        min-height: 126px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }}
    .nd-auth-shell {{
        background: linear-gradient(180deg, rgba(20, 26, 38, 0.96) 0%, rgba(15, 20, 29, 0.98) 100%);
        border: 1px solid #273245;
        border-radius: 18px;
        padding: 26px 28px 20px 28px;
        margin-bottom: 14px;
        box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
    }}
    .nd-eyebrow {{
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: #D4A14A;
        font-weight: 600;
        margin-bottom: 8px;
    }}
    .nd-badge {{
        display: inline-block;
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.7rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }}
    .nd-badge-free {{
        background: rgba(74, 222, 128, 0.12);
        color: #4ADE80;
        border: 1px solid rgba(74, 222, 128, 0.3);
    }}
    .nd-badge-paid {{
        background: rgba(212, 161, 74, 0.14);
        color: #D4A14A;
        border: 1px solid rgba(212, 161, 74, 0.38);
    }}
    .nd-badge-pending {{
        background: rgba(251, 191, 36, 0.14);
        color: #FBBF24;
        border: 1px solid rgba(251, 191, 36, 0.35);
    }}
    .nd-badge-denied {{
        background: rgba(248, 113, 113, 0.14);
        color: #F87171;
        border: 1px solid rgba(248, 113, 113, 0.35);
    }}
    .nd-badge-owner {{
        background: rgba(212, 161, 74, 0.22);
        color: #F3D089;
        border: 1px solid #D4A14A;
    }}
    .nd-kpi {{
        background: #11161F;
        border: 1px solid #232B3A;
        border-radius: 12px;
        padding: 14px 16px;
    }}
    .nd-kpi-label {{
        font-size: 0.72rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #94A3B8;
        margin-bottom: 6px;
    }}
    .nd-kpi-val {{
        font-family: 'IBM Plex Mono', monospace;
        font-size: 1.32rem;
        font-weight: 600;
        color: #F3F5F8;
    }}
    .nd-hero {{
        position: relative;
        border-radius: 18px;
        overflow: hidden;
        border: 1px solid #273245;
        background: linear-gradient(125deg, #101622 0%, #171D29 55%, #1E1912 100%);
        padding: 36px 34px;
        margin-bottom: 22px;
    }}
    .nd-hero-bg {{
        background-size: cover;
        background-position: center;
    }}
    .nd-muted {{
        color: #94A3B8;
        font-size: 0.9rem;
    }}
    .nd-divider {{
        border: none;
        border-top: 1px solid #1E2633;
        margin: 18px 0;
    }}
    [data-testid="stMetric"] {{
        background: #11161F;
        border: 1px solid #232B3A;
        border-radius: 12px;
        padding: 12px 14px;
    }}
    [data-testid="stMetricValue"] {{
        font-family: 'IBM Plex Mono', monospace !important;
        color: #F3F5F8 !important;
    }}
    [data-testid="stDataFrame"] {{
        border: 1px solid #232B3A;
        border-radius: 12px;
        overflow: hidden;
    }}
    .nd-thumb-placeholder {{
        width: 100%;
        height: 170px;
        background: linear-gradient(135deg, #131A26 0%, #1E2534 60%, #262116 100%);
        display: flex;
        align-items: center;
        justify-content: center;
        color: #D4A14A;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.8rem;
        letter-spacing: 0.1em;
        text-transform: uppercase;
        border-bottom: 1px solid #232B3A;
    }}
    .nd-video-thumb {{
        width: 100%;
        height: 170px;
        object-fit: cover;
        display: block;
        border-bottom: 1px solid #232B3A;
    }}
    .nd-notif-bar {{
        background: rgba(212, 161, 74, 0.10);
        border: 1px solid rgba(212, 161, 74, 0.38);
        border-radius: 12px;
        padding: 12px 16px;
        margin-bottom: 16px;
        color: #F3F5F8;
    }}
    </style>
    """
    st.markdown(clean_html(css), unsafe_allow_html=True)


# ==============================================================================
# UTILITY & SECURITY HELPERS
# ==============================================================================
def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def format_inr(value: float, signed: bool = False) -> str:
    sign = ""
    if value < 0:
        sign = "-"
        value = abs(value)
    elif signed and value > 0:
        sign = "+"
    s = f"{value:,.2f}"
    parts = s.split(".")
    integer_part = parts[0].replace(",", "")
    if len(integer_part) > 3:
        last3 = integer_part[-3:]
        rest = integer_part[:-3]
        chunks: list[str] = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        integer_part = ",".join(chunks) + "," + last3
    return f"{sign}₹{integer_part}.{parts[1]}"


def is_safe_http_url(url: str) -> bool:
    url = (url or "").strip()
    if not url:
        return True
    try:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def is_confined_path(path: Path, root: Path) -> bool:
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
        return resolved == root_resolved or root_resolved in resolved.parents
    except Exception:
        return False


def is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (email or "").strip()))


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    n, r, p = 16384, 8, 1
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt),
        n=n,
        r=r,
        p=p,
        dklen=32,
    ).hex()
    return f"scrypt${n}${r}${p}${salt}${digest}"


def verify_password(password: str, stored: str) -> tuple[bool, bool]:
    """
    Verify a password against current and legacy hash formats.
    Returns (is_valid, needs_upgrade_to_scrypt).
    """
    if not password or not stored:
        return False, False
    stored = stored.strip()

    # Format 1: current scrypt$n$r$p$salt$digest
    if stored.startswith("scrypt$"):
        parts = stored.split("$")
        if len(parts) != 6:
            return False, False
        _, n_s, r_s, p_s, salt_hex, expected_hex = parts
        try:
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=bytes.fromhex(salt_hex),
                n=int(n_s),
                r=int(r_s),
                p=int(p_s),
                dklen=len(bytes.fromhex(expected_hex)),
            ).hex()
            return hmac.compare_digest(derived, expected_hex), False
        except Exception:
            return False, False

    # Format 2: pbkdf2_sha256$iterations$salt$digest
    if stored.startswith("pbkdf2_sha256$"):
        parts = stored.split("$")
        if len(parts) != 4:
            return False, False
        _, iters_s, salt_str, expected_hex = parts
        try:
            try:
                salt_bytes = bytes.fromhex(salt_str)
            except ValueError:
                salt_bytes = salt_str.encode("utf-8")
            derived = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt_bytes,
                int(iters_s),
                dklen=len(bytes.fromhex(expected_hex)),
            ).hex()
            ok = hmac.compare_digest(derived, expected_hex)
            return ok, ok
        except Exception:
            return False, False

    # Format 3: legacy salt:hash (scrypt, sha256, or pbkdf2)
    if ":" in stored:
        salt_str, expected_hex = stored.split(":", 1)
        expected_hex = expected_hex.strip().lower()
        # Try scrypt with hex salt then utf-8 salt
        for salt_bytes in (
            _safe_hex_bytes(salt_str),
            salt_str.encode("utf-8"),
        ):
            if salt_bytes is None:
                continue
            try:
                dklen = len(bytes.fromhex(expected_hex))
                if dklen in (32, 64):
                    derived = hashlib.scrypt(
                        password.encode("utf-8"),
                        salt=salt_bytes,
                        n=16384,
                        r=8,
                        p=1,
                        dklen=dklen,
                    ).hex()
                    if hmac.compare_digest(derived, expected_hex):
                        return True, True
            except Exception:
                pass
        # Try sha256(salt + password) and sha256(password + salt)
        for payload in (
            salt_str.encode("utf-8") + password.encode("utf-8"),
            password.encode("utf-8") + salt_str.encode("utf-8"),
            f"{salt_str}:{password}".encode("utf-8"),
        ):
            derived = hashlib.sha256(payload).hexdigest()
            if hmac.compare_digest(derived, expected_hex):
                return True, True
        # Try pbkdf2_hmac 100k / 120k / 200k
        for iters in (100_000, 120_000, 200_000):
            try:
                derived = hashlib.pbkdf2_hmac(
                    "sha256",
                    password.encode("utf-8"),
                    salt_str.encode("utf-8"),
                    iters,
                ).hex()
                if hmac.compare_digest(derived, expected_hex):
                    return True, True
            except Exception:
                pass

    return False, False


def _safe_hex_bytes(s: str) -> bytes | None:
    try:
        return bytes.fromhex(s)
    except Exception:
        return None


def find_image_file(asset_key_or_name: str) -> Path | None:
    """Case-insensitive, multi-extension image lookup across root, assets/, images/, uploads/."""
    if not asset_key_or_name:
        return None

    direct = Path(asset_key_or_name)
    if direct.is_absolute() and direct.is_file() and direct.suffix.lower() in ALLOWED_IMAGE_EXTS:
        if is_confined_path(direct, BASE_DIR):
            return direct

    stems: list[str] = []
    target_lower = Path(asset_key_or_name).stem.lower()
    for item in REQUIRED_IMAGE_ASSETS:
        if asset_key_or_name.lower() in {item["key"].lower(), item["expected"].lower(), Path(item["expected"]).stem.lower()}:
            stems.extend([a.lower() for a in item["aliases"]])
    if target_lower not in stems:
        stems.append(target_lower)

    search_dirs = [BASE_DIR, BASE_DIR / "assets", BASE_DIR / "images", BASE_DIR / "static", UPLOADS_DIR]
    candidates: list[Path] = []
    for d in search_dirs:
        if not d.exists() or not d.is_dir():
            continue
        for p in d.iterdir():
            if not p.is_file() or p.suffix.lower() not in ALLOWED_IMAGE_EXTS:
                continue
            p_stem = p.stem.lower()
            p_name = p.name.lower()
            if p_name == asset_key_or_name.lower():
                return p
            if p_stem in stems or any(p_stem.startswith(s) for s in stems if len(s) >= 4):
                candidates.append(p)
    return candidates[0] if candidates else None


@st.cache_data(show_spinner=False)
def image_file_to_data_uri(path_str: str, mtime: float) -> str:
    _ = mtime
    p = Path(path_str)
    ext = p.suffix.lower().lstrip(".")
    mime = "jpeg" if ext in {"jpg", "jpeg"} else ext
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{data}"


def get_image_uri(asset_key_or_name: str) -> str:
    p = find_image_file(asset_key_or_name)
    if p is None:
        return ""
    try:
        return image_file_to_data_uri(str(p), p.stat().st_mtime)
    except Exception:
        return ""


def make_upi_qr_bytes(upi_id: str, name: str, amount: int | None = None) -> bytes | None:
    if qrcode is None:
        return None
    try:
        params = f"pa={quote(upi_id)}&pn={quote(name)}&cu=INR"
        if amount and amount > 0:
            params += f"&am={amount}"
        upi_url = f"upi://pay?{params}"
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data(upi_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def safe_rerun(scope: str = "app") -> None:
    try:
        st.rerun(scope=scope)
    except TypeError:
        st.rerun()


def safe_toast(message: str, icon: str = "🔔") -> None:
    if hasattr(st, "toast"):
        try:
            st.toast(message, icon=icon)
        except Exception:
            pass


def youtube_embed_url(url: str) -> str | None:
    if not is_safe_http_url(url):
        return None
    m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/))([A-Za-z0-9_-]{11})", url)
    if m:
        return f"https://www.youtube.com/embed/{m.group(1)}"
    return None


def rows_to_csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    if not rows:
        return b""
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


# ==============================================================================
# DATABASE & MIGRATIONS
# ==============================================================================
def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    conn = db_connect()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT DEFAULT '',
                password_hash TEXT NOT NULL,
                role TEXT DEFAULT 'trader',
                subscription_status TEXT DEFAULT 'free',
                subscription_plan TEXT DEFAULT '',
                paper_capital REAL DEFAULT 1000000,
                starting_capital REAL DEFAULT 1000000,
                created_at TEXT,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                tier TEXT DEFAULT 'free',
                category TEXT DEFAULT 'Foundations',
                duration TEXT DEFAULT '12:00',
                thumbnail TEXT DEFAULT '',
                video_source TEXT DEFAULT '',
                source_type TEXT DEFAULT 'lesson',
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS video_views (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL,
                video_title TEXT,
                user_id TEXT NOT NULL,
                user_name TEXT,
                user_email TEXT,
                viewed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS video_likes (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL,
                video_title TEXT,
                user_id TEXT NOT NULL,
                user_name TEXT,
                user_email TEXT,
                liked_at TEXT,
                UNIQUE(video_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                user_name TEXT,
                user_email TEXT,
                user_phone TEXT,
                plan_id TEXT,
                plan_name TEXT,
                amount REAL DEFAULT 0,
                utr TEXT NOT NULL,
                note TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                decided_by TEXT DEFAULT '',
                created_at TEXT,
                updated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS notifications (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                type TEXT DEFAULT 'info',
                title TEXT,
                message TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS paper_positions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                instrument_type TEXT NOT NULL,
                strike REAL,
                side TEXT NOT NULL,
                lots INTEGER NOT NULL,
                lot_size INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                stop_loss REAL,
                target REAL,
                opened_at TEXT
            );

            CREATE TABLE IF NOT EXISTS paper_trades (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                symbol TEXT NOT NULL,
                instrument_type TEXT NOT NULL,
                strike REAL,
                side TEXT NOT NULL,
                lots INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL NOT NULL,
                realized_pnl REAL NOT NULL,
                opened_at TEXT,
                closed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                action TEXT,
                detail TEXT,
                actor_email TEXT,
                created_at TEXT
            );
            """
        )

        # Safe migrations for legacy niftydesk.db schemas
        ensure_column(conn, "users", "phone", "TEXT DEFAULT ''")
        ensure_column(conn, "users", "role", "TEXT DEFAULT 'trader'")
        ensure_column(conn, "users", "subscription_status", "TEXT DEFAULT 'free'")
        ensure_column(conn, "users", "subscription_plan", "TEXT DEFAULT ''")
        ensure_column(conn, "users", "paper_capital", f"REAL DEFAULT {STARTING_CAPITAL}")
        ensure_column(conn, "users", "starting_capital", f"REAL DEFAULT {STARTING_CAPITAL}")
        ensure_column(conn, "users", "created_at", "TEXT")
        ensure_column(conn, "users", "last_login_at", "TEXT")

        ensure_column(conn, "videos", "description", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "category", "TEXT DEFAULT 'Foundations'")
        ensure_column(conn, "videos", "duration", "TEXT DEFAULT '12:00'")
        ensure_column(conn, "videos", "thumbnail", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "video_source", "TEXT DEFAULT ''")
        ensure_column(conn, "videos", "source_type", "TEXT DEFAULT 'lesson'")
        ensure_column(conn, "videos", "created_at", "TEXT")

        ensure_column(conn, "payments", "user_phone", "TEXT DEFAULT ''")
        ensure_column(conn, "payments", "plan_id", "TEXT DEFAULT ''")
        ensure_column(conn, "payments", "note", "TEXT DEFAULT ''")
        ensure_column(conn, "payments", "decided_by", "TEXT DEFAULT ''")
        ensure_column(conn, "payments", "updated_at", "TEXT")

        ensure_column(conn, "notifications", "type", "TEXT DEFAULT 'info'")
        ensure_column(conn, "notifications", "is_read", "INTEGER DEFAULT 0")

        ensure_column(conn, "paper_positions", "strike", "REAL")
        ensure_column(conn, "paper_positions", "stop_loss", "REAL")
        ensure_column(conn, "paper_positions", "target", "REAL")

        ensure_column(conn, "paper_trades", "strike", "REAL")

        # Promote existing OWNER_EMAIL account once if no owner exists yet
        owner_count = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'owner'").fetchone()[0]
        if owner_count == 0:
            existing_owner = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = ?", (OWNER_EMAIL_LOWER,)
            ).fetchone()
            if existing_owner:
                conn.execute(
                    "UPDATE users SET role = 'owner', subscription_status = 'active', subscription_plan = 'Owner Access' WHERE id = ?",
                    (existing_owner["id"],),
                )

        # Seed starter videos ONLY ONCE so deleted videos never reappear
        seeded = conn.execute("SELECT value FROM meta WHERE key = 'videos_seeded'").fetchone()
        if not seeded:
            existing_vid_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
            if existing_vid_count == 0:
                now = utc_now_iso()
                starters = [
                    (
                        "vid-free-01",
                        "Nifty 50 Market Structure & Opening Range Basics",
                        "Understand how the first 15 minutes of NSE cash open set institutional liquidity zones, day-high/day-low breakouts, and clean entry triggers.",
                        "free",
                        "Foundations",
                        "14:22",
                        "thumb_free_1",
                        "",
                        "lesson",
                        now,
                    ),
                    (
                        "vid-free-02",
                        "Position Sizing & 1% Risk Rule for Newcomers",
                        "Exact lot-size formulas for Nifty (25 qty) and BankNifty (15 qty), hard stop-loss placement, and avoiding overtrading in choppy sessions.",
                        "free",
                        "Risk Management",
                        "11:48",
                        "thumb_free_2",
                        "",
                        "lesson",
                        now,
                    ),
                    (
                        "vid-paid-01",
                        "Weekly Expiry Option Chain & Open Interest Playbook",
                        "How smart money writes ATM straddles and shifts OI walls before Thursday expiry. Step-by-step guide to short-covering rallies.",
                        "paid",
                        "Options Mastery",
                        "26:15",
                        "thumb_paid_1",
                        "",
                        "lesson",
                        now,
                    ),
                    (
                        "vid-paid-02",
                        "Institutional Price Action: Liquidity Sweeps & Reversals",
                        "High-probability reversal setups on Nifty 5-minute charts using failed breakouts, order blocks, and volume confirmation.",
                        "paid",
                        "Price Action Pro",
                        "22:08",
                        "thumb_paid_2",
                        "",
                        "lesson",
                        now,
                    ),
                ]
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO videos
                    (id, title, description, tier, category, duration, thumbnail, video_source, source_type, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    starters,
                )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('videos_seeded', '1')"
            )

        conn.commit()
    finally:
        conn.close()


def append_audit(conn: sqlite3.Connection, action: str, detail: str, actor_email: str = "") -> None:
    def append_audit(conn, action: str, detail: str, actor_email: str = ""):
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id TEXT PRIMARY KEY,
                    action TEXT,
                    detail TEXT,
                    actor_email TEXT,
                    created_at TEXT
                )
                """
            )
            conn.execute(
                "INSERT INTO audit_logs (id, action, detail, actor_email, created_at) VALUES (?, ?, ?, ?, ?)",
                (f"aud-{uuid.uuid4().hex[:10]}", action, detail, actor_email, utc_now_iso()),
            )
        except Exception:
            pass
    conn.execute(
        "INSERT INTO audit_logs (id, action, detail, actor_email, created_at) VALUES (?, ?, ?, ?, ?)",
        (f"aud-{uuid.uuid4().hex[:10]}", action, detail, actor_email, utc_now_iso()),
    )


def owner_account_exists() -> bool:
    conn = db_connect()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE LOWER(email) = ? AND role = 'owner'",
            (OWNER_EMAIL_LOWER,),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    conn = db_connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def is_owner_user(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return (
        user.get("role") == "owner"
        and str(user.get("email", "")).strip().lower() == OWNER_EMAIL_LOWER
    )


def is_pro_unlocked(user: dict[str, Any] | None) -> bool:
    if not user:
        return False
    return is_owner_user(user) or user.get("subscription_status") == "active"


def complete_login(user_row: dict[str, Any], event_label: str = "USER_LOGIN") -> None:
    now = utc_now_iso()
    conn = db_connect()
    try:
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, user_row["id"]))
        append_audit(
            conn,
            event_label,
            f"Signed in: {user_row['name']} ({user_row['email']})",
            user_row["email"],
        )
        conn.commit()
    finally:
        conn.close()

    fresh = get_user_by_id(user_row["id"]) or user_row
    st.session_state["user_id"] = fresh["id"]
    st.session_state["user_role"] = fresh["role"]
    st.session_state["last_sub_status"] = fresh.get("subscription_status", "free")
    st.session_state["last_notif_id"] = get_latest_notif_id(fresh["id"])
    st.session_state["nav_page"] = "Home"
    safe_rerun("app")


def get_latest_notif_id(user_id: str) -> str:
    conn = db_connect()
    try:
        row = conn.execute(
            "SELECT id FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        return str(row["id"]) if row else ""
    finally:
        conn.close()


def delete_video_by_id(video_id: str, actor_email: str) -> tuple[bool, str]:
    conn = db_connect()
    try:
        row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
        if not row:
            return False, "Video not found."
        title = row["title"]
        source_type = row["source_type"]
        video_source = row["video_source"] or ""

        conn.execute("DELETE FROM video_views WHERE video_id = ?", (video_id,))
        conn.execute("DELETE FROM video_likes WHERE video_id = ?", (video_id,))
        conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))
        append_audit(conn, "VIDEO_DELETED", f"Deleted video: {title}", actor_email)
        conn.commit()

        if source_type == "upload" and video_source:
            candidate = Path(video_source)
            if not candidate.is_absolute():
                candidate = UPLOADS_DIR / Path(video_source).name
            if is_confined_path(candidate, UPLOADS_DIR) and candidate.is_file():
                try:
                    candidate.unlink()
                except Exception:
                    pass
        return True, f"Deleted '{title}'."
    finally:
        conn.close()


def apply_subscription_decision(payment_id: str, decision: str, actor_name: str, actor_email: str) -> tuple[bool, str]:
    if decision not in {"allowed", "denied"}:
        return False, "Invalid decision."
    conn = db_connect()
    try:
        pay = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if not pay:
            return False, "Payment request not found."
        now = utc_now_iso()
        conn.execute(
            "UPDATE payments SET status = ?, decided_by = ?, updated_at = ? WHERE id = ?",
            (decision, actor_name, now, payment_id),
        )
        new_sub_status = "active" if decision == "allowed" else "denied"
        if decision == "allowed":
            conn.execute(
                "UPDATE users SET subscription_status = ?, subscription_plan = ? WHERE id = ?",
                (new_sub_status, pay["plan_name"], pay["user_id"]),
            )
            title = "Subscription Approved"
            msg = (
                f"{OWNER_NAME} approved your {pay['plan_name']} payment "
                f"(UTR: {pay['utr']}). All Paid Pro videos are now unlocked."
            )
            ntype = "subscription_allowed"
        else:
            conn.execute(
                "UPDATE users SET subscription_status = ? WHERE id = ?",
                (new_sub_status, pay["user_id"]),
            )
            title = "Payment Request Denied"
            msg = (
                f"{OWNER_NAME} could not verify your {pay['plan_name']} payment "
                f"(UTR: {pay['utr']}). Please re-check your UTR or contact {OWNER_PHONE}."
            )
            ntype = "subscription_denied"

        conn.execute(
            """
            INSERT INTO notifications (id, user_id, type, title, message, is_read, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (f"ntf-{uuid.uuid4().hex[:10]}", pay["user_id"], ntype, title, msg, now),
        )
        append_audit(
            conn,
            "PAYMENT_ALLOWED" if decision == "allowed" else "PAYMENT_DENIED",
            f"{pay['user_name']} ({pay['plan_name']}, UTR {pay['utr']}) -> {decision.upper()}",
            actor_email,
        )
        conn.commit()
        return True, f"Marked {pay['user_name']}'s request as {decision.upper()}."
    finally:
        conn.close()


# ==============================================================================
# PAPER TRADING MARKET SIMULATION HELPERS
# ==============================================================================
def ensure_market_state() -> None:
    if "market_spot" not in st.session_state:
        st.session_state["market_spot"] = dict(BASE_PRICES)
    if "market_candles" not in st.session_state:
        st.session_state["market_candles"] = {
            sym: _generate_initial_candles(sym, BASE_PRICES[sym], 48)
            for sym in BASE_PRICES
        }
    if "market_tick" not in st.session_state:
        st.session_state["market_tick"] = 0


def _generate_initial_candles(symbol: str, end_price: float, count: int) -> list[dict[str, Any]]:
    rng = random.Random(42 if symbol == "NIFTY" else 99)
    vol_step = 18.0 if symbol == "NIFTY" else 48.0
    candles: list[dict[str, Any]] = []
    now = dt.datetime.now().replace(second=0, microsecond=0)
    price = end_price - vol_step * 2.5
    for i in range(count):
        ts = now - dt.timedelta(minutes=(count - 1 - i) * 5)
        o = price
        drift = rng.uniform(-vol_step, vol_step * 1.06)
        c = max(100.0, o + drift)
        h = max(o, c) + rng.uniform(2.0, vol_step * 0.7)
        l = min(o, c) - rng.uniform(2.0, vol_step * 0.7)
        v = int(rng.uniform(45000, 180000))
        candles.append({
            "time": ts.strftime("%H:%M"),
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(c, 2),
            "volume": v,
        })
        price = c
    return candles


def step_market_ticks(steps: int = 1) -> None:
    ensure_market_state()
    for _ in range(steps):
        st.session_state["market_tick"] += 1
        for sym in ("NIFTY", "BANKNIFTY"):
            vol = 16.0 if sym == "NIFTY" else 44.0
            candles = st.session_state["market_candles"][sym]
            prev = candles[-1]["close"]
            move = random.gauss(0.4, vol * 0.55)
            new_close = round(max(100.0, prev + move), 2)
            new_high = round(max(prev, new_close) + abs(random.gauss(0, vol * 0.25)), 2)
            new_low = round(min(prev, new_close) - abs(random.gauss(0, vol * 0.25)), 2)
            new_ts = (dt.datetime.now() + dt.timedelta(minutes=st.session_state["market_tick"])).strftime("%H:%M")
            candles.append({
                "time": new_ts,
                "open": round(prev, 2),
                "high": new_high,
                "low": new_low,
                "close": new_close,
                "volume": random.randint(40000, 210000),
            })
            if len(candles) > 64:
                candles.pop(0)
            st.session_state["market_spot"][sym] = new_close


def estimate_option_price(spot: float, strike: float, opt_type: str, symbol: str) -> float:
    base_iv = 115.0 if symbol == "NIFTY" else 285.0
    diff = (spot - strike) if opt_type == "CE" else (strike - spot)
    intrinsic = max(0.0, diff)
    scale = 210.0 if symbol == "NIFTY" else 480.0
    time_value = base_iv * math.exp(-abs(spot - strike) / scale)
    return round(max(1.5, intrinsic + time_value), 2)


def get_position_ltp(pos: dict[str, Any]) -> float:
    sym = pos["symbol"]
    spot = st.session_state["market_spot"].get(sym, BASE_PRICES.get(sym, 24500.0))
    if pos["instrument_type"] == "FUT":
        return round(spot, 2)
    strike = float(pos["strike"] or round(spot / STRIKE_STEPS[sym]) * STRIKE_STEPS[sym])
    return estimate_option_price(spot, strike, pos["instrument_type"], sym)


def build_option_chain_df(symbol: str, spot: float) -> pd.DataFrame:
    step = STRIKE_STEPS[symbol]
    atm = round(spot / step) * step
    rows = []
    for offset in range(-4, 5):
        strike = int(atm + offset * step)
        ce_ltp = estimate_option_price(spot, strike, "CE", symbol)
        pe_ltp = estimate_option_price(spot, strike, "PE", symbol)
        ce_oi = int(1_400_000 + abs(offset - 2) * 320_000 + (strike % 7) * 50_000)
        pe_oi = int(1_350_000 + abs(offset + 2) * 310_000 + (strike % 5) * 60_000)
        iv = round(12.2 + abs(offset) * 0.65, 2)
        rows.append({
            "CE OI": f"{ce_oi:,}",
            "CE IV%": iv,
            "CE LTP": ce_ltp,
            "Strike": strike,
            "PE LTP": pe_ltp,
            "PE IV%": round(iv + 0.35, 2),
            "PE OI": f"{pe_oi:,}",
        })
    return pd.DataFrame(rows)


def build_candlestick_figure(symbol: str, candles: list[dict[str, Any]]) -> go.Figure:
    df = pd.DataFrame(candles)
    df["ema9"] = df["close"].ewm(span=9, adjust=False).mean()
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.74, 0.26],
    )
    fig.add_trace(
        go.Candlestick(
            x=df["time"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name=symbol,
            increasing_line_color="#4ADE80",
            decreasing_line_color="#F87171",
            increasing_fillcolor="rgba(74, 222, 128, 0.72)",
            decreasing_fillcolor="rgba(248, 113, 113, 0.72)",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=df["time"],
            y=df["ema9"],
            mode="lines",
            name="EMA 9",
            line=dict(color="#D4A14A", width=1.8),
        ),
        row=1,
        col=1,
    )
    colors = ["#4ADE80" if c >= o else "#F87171" for o, c in zip(df["open"], df["close"])]
    fig.add_trace(
        go.Bar(
            x=df["time"],
            y=df["volume"],
            name="Volume",
            marker_color=colors,
            opacity=0.55,
        ),
        row=2,
        col=1,
    )
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#11161F",
        plot_bgcolor="#0E131B",
        margin=dict(l=12, r=12, t=20, b=10),
        height=410,
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1.0),
        font=dict(family="IBM Plex Mono, monospace", color="#CBD5E1", size=11),
    )
    fig.update_xaxes(showgrid=True, gridcolor="#1C2432")
    fig.update_yaxes(showgrid=True, gridcolor="#1C2432")
    return fig


# ==============================================================================
# LIVE NOTIFICATION POLLING (NO REFRESH REQUIRED)
# ==============================================================================
def _fragment_decorator(run_every: str):
    if hasattr(st, "fragment"):
        return st.fragment(run_every=run_every)
    if hasattr(st, "experimental_fragment"):
        return st.experimental_fragment(run_every=run_every)

    def identity(fn):
        return fn

    return identity


@_fragment_decorator("4s")
def check_live_updates(user_id: str) -> None:
    should_rerun = False
    toast_msg = ""
    conn = db_connect()
    try:
        u_row = conn.execute(
            "SELECT subscription_status FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        n_row = conn.execute(
            "SELECT id, title, message, type FROM notifications WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        if u_row:
            cur_status = str(u_row["subscription_status"] or "free")
            prev_status = st.session_state.get("last_sub_status", cur_status)
            if cur_status != prev_status:
                st.session_state["last_sub_status"] = cur_status
                should_rerun = True
        if n_row:
            latest_id = str(n_row["id"])
            prev_id = st.session_state.get("last_notif_id", "")
            if latest_id != prev_id:
                st.session_state["last_notif_id"] = latest_id
                if prev_id != "":
                    toast_msg = f"{n_row['title']}: {n_row['message']}"
                    should_rerun = True
    finally:
        conn.close()

    if should_rerun:
        if toast_msg:
            safe_toast(toast_msg, icon="🔔")
        safe_rerun("app")


# ==============================================================================
# VIDEO CARD RENDERER
# ==============================================================================
def render_video_card(
    video: dict[str, Any],
    user: dict[str, Any],
    key_prefix: str,
) -> None:
    vid_id = video["id"]
    is_paid = video["tier"] == "paid"
    unlocked = (not is_paid) or is_pro_unlocked(user)

    conn = db_connect()
    try:
        view_count = conn.execute(
            "SELECT COUNT(*) FROM video_views WHERE video_id = ?", (vid_id,)
        ).fetchone()[0]
        like_count = conn.execute(
            "SELECT COUNT(*) FROM video_likes WHERE video_id = ?", (vid_id,)
        ).fetchone()[0]
        liked_by_me = (
            conn.execute(
                "SELECT 1 FROM video_likes WHERE video_id = ? AND user_id = ?",
                (vid_id, user["id"]),
            ).fetchone()
            is not None
        )
    finally:
        conn.close()

    thumb_uri = get_image_uri(video.get("thumbnail") or "")
    if thumb_uri:
        media_html = f'<img src="{thumb_uri}" class="nd-video-thumb" alt="{html.escape(video["title"])}" />'
    else:
        label = "Pro Access" if is_paid else "Free Lesson"
        media_html = f'<div class="nd-thumb-placeholder">{html.escape(label)} · {html.escape(video.get("category", "Nifty"))}</div>'

    badge_cls = "nd-badge-paid" if is_paid else "nd-badge-free"
    badge_txt = "Paid Pro" if is_paid else "Free"
    lock_txt = " · Locked" if (is_paid and not unlocked) else ""
    desc = html.escape((video.get("description") or "")[:128])
    if len(video.get("description") or "") > 128:
        desc += "..."

    card_html = f"""
    <div class="nd-card">
        {media_html}
        <div class="nd-card-body">
            <div>
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                    <span class="nd-badge {badge_cls}">{badge_txt}{lock_txt}</span>
                    <span class="nd-mono" style="font-size:0.74rem;color:#94A3B8;">{html.escape(video.get("duration", "12:00"))}</span>
                </div>
                <div style="font-family:'Outfit',sans-serif;font-size:1.05rem;font-weight:600;color:#F3F5F8;line-height:1.3;margin-bottom:6px;">
                    {html.escape(video["title"])}
                </div>
                <div style="font-size:0.83rem;color:#94A3B8;line-height:1.45;">
                    {desc}
                </div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;padding-top:10px;border-top:1px solid #1C2432;font-size:0.78rem;color:#94A3B8;">
                <span>{html.escape(video.get("category", "Strategy"))}</span>
                <span class="nd-mono">👁 {view_count} &nbsp;·&nbsp; ❤ {like_count}</span>
            </div>
        </div>
    </div>
    """
    st.markdown(clean_html(card_html), unsafe_allow_html=True)

    b1, b2 = st.columns([2, 1], gap="small")
    with b1:
        if unlocked:
            if st.button("Watch Lesson", key=f"{key_prefix}_watch_{vid_id}", type="primary", use_container_width=True):
                c = db_connect()
                try:
                    c.execute(
                        """
                        INSERT INTO video_views (id, video_id, video_title, user_id, user_name, user_email, viewed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (f"vw-{uuid.uuid4().hex[:10]}", vid_id, video["title"], user["id"], user["name"], user["email"], utc_now_iso()),
                    )
                    c.commit()
                finally:
                    c.close()
                st.session_state["active_video_id"] = vid_id
                st.session_state["nav_page"] = "Video Library"
                safe_rerun("app")
        else:
            if st.button("Unlock with Pro", key=f"{key_prefix}_unlock_{vid_id}", type="primary", use_container_width=True):
                st.session_state["nav_page"] = "Subscribe & Verify"
                safe_rerun("app")
    with b2:
        like_label = "♥ Liked" if liked_by_me else "♡ Like"
        if st.button(like_label, key=f"{key_prefix}_like_{vid_id}", use_container_width=True):
            c = db_connect()
            try:
                exists = c.execute(
                    "SELECT id FROM video_likes WHERE video_id = ? AND user_id = ?",
                    (vid_id, user["id"]),
                ).fetchone()
                if exists:
                    c.execute("DELETE FROM video_likes WHERE id = ?", (exists["id"],))
                else:
                    c.execute(
                        """
                        INSERT INTO video_likes (id, video_id, video_title, user_id, user_name, user_email, liked_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (f"lk-{uuid.uuid4().hex[:10]}", vid_id, video["title"], user["id"], user["name"], user["email"], utc_now_iso()),
                    )
                c.commit()
            finally:
                c.close()
            safe_rerun("app")


# ==============================================================================
# FIRST-SCREEN AUTH GATE (LOG IN | SIGN UP | OWNER SIGN IN)
# ==============================================================================
def render_auth_gate() -> None:
    inject_css(hide_sidebar=True)

    if "auth_mode" not in st.session_state:
        st.session_state["auth_mode"] = "login"

    hero_uri = get_image_uri("hero")
    bg_style = (
        f"background-image: linear-gradient(125deg, rgba(10,13,18,0.88), rgba(17,22,31,0.92)), url('{hero_uri}');"
        "background-size: cover; background-position: center;"
        if hero_uri
        else "background: linear-gradient(135deg, #101622 0%, #161C27 60%, #1E1912 100%);"
    )

    left_spacer, center_col, right_spacer = st.columns([1.05, 1.45, 1.05])
    with center_col:
        st.markdown(
            clean_html(
                f"""
                <div style="border:1px solid #273245;border-radius:18px;padding:24px 26px;margin-top:18px;margin-bottom:18px;{bg_style}">
                    <div class="nd-eyebrow">{html.escape(OWNER_NAME)} Trading Desk · Nifty &amp; BankNifty</div>
                    <h1 style="margin:0 0 6px 0;font-size:2.05rem;line-height:1.15;">{html.escape(APP_NAME)}</h1>
                    <div style="color:#CBD5E1;font-size:0.93rem;line-height:1.5;">
                        Sign in to access your ₹10,00,000 Paper Trading Simulator, Free &amp; Pro Video Library, and live subscription alerts.
                    </div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        # 3-way switcher (NO st.tabs so reruns/errors never reset selection)
        mode = st.session_state["auth_mode"]
        sw1, sw2, sw3 = st.columns(3, gap="small")
        with sw1:
            if st.button(
                "Log In",
                key="auth_switch_login",
                type="primary" if mode == "login" else "secondary",
                use_container_width=True,
            ):
                st.session_state["auth_mode"] = "login"
                safe_rerun("app")
        with sw2:
            if st.button(
                "Sign Up",
                key="auth_switch_signup",
                type="primary" if mode == "signup" else "secondary",
                use_container_width=True,
            ):
                st.session_state["auth_mode"] = "signup"
                safe_rerun("app")
        with sw3:
            if st.button(
                "Owner Sign In",
                key="auth_switch_owner",
                type="primary" if mode == "owner" else "secondary",
                use_container_width=True,
            ):
                st.session_state["auth_mode"] = "owner"
                safe_rerun("app")

        st.markdown('<div style="height:10px;"></div>', unsafe_allow_html=True)

        # ---------------- MODE 1: LOG IN ----------------
        if mode == "login":
            st.markdown(
                clean_html(
                    """
                    <div class="nd-card-pad" style="margin-bottom:12px;">
                        <div style="font-family:'Outfit',sans-serif;font-size:1.25rem;font-weight:600;margin-bottom:4px;">Welcome Back</div>
                        <div class="nd-muted">Log in with your registered email and password.</div>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )
            login_email = st.text_input(
                "Email Address",
                placeholder="you@example.com",
                key="gate_login_email",
            )
            login_password = st.text_input(
                "Password",
                type="password",
                placeholder="Enter your password",
                key="gate_login_password",
            )
            if st.button("Log In to NiftyDesk", key="gate_login_submit", type="primary", use_container_width=True):
                email_clean = (login_email or "").strip().lower()
                if not is_valid_email(email_clean) or not login_password:
                    st.error("Please enter a valid email address and password.")
                else:
                    conn = db_connect()
                    try:
                        row = conn.execute(
                            "SELECT * FROM users WHERE LOWER(email) = ?", (email_clean,)
                        ).fetchone()
                        if not row:
                            st.error("No account found with this email. Please Sign Up first.")
                        else:
                            ok, needs_upgrade = verify_password(login_password, row["password_hash"])
                            if not ok:
                                st.error("Incorrect password. Please try again.")
                            else:
                                if needs_upgrade:
                                    conn.execute(
                                        "UPDATE users SET password_hash = ? WHERE id = ?",
                                        (hash_password(login_password), row["id"]),
                                    )
                                    conn.commit()
                                user_dict = dict(row)
                                complete_login(
                                    user_dict,
                                    "OWNER_LOGIN" if is_owner_user(user_dict) else "USER_LOGIN",
                                )
                    finally:
                        conn.close()

        # ---------------- MODE 2: SIGN UP ----------------
        elif mode == "signup":
            st.markdown(
                clean_html(
                    """
                    <div class="nd-card-pad" style="margin-bottom:12px;">
                        <div style="font-family:'Outfit',sans-serif;font-size:1.25rem;font-weight:600;margin-bottom:4px;">Create Trader Account</div>
                        <div class="nd-muted">Start immediately with ₹10,00,000 virtual margin and free lessons.</div>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )
            su_name = st.text_input("Full Name", placeholder="Your full name", key="gate_signup_name")
            su_email = st.text_input("Email Address", placeholder="you@example.com", key="gate_signup_email")
            su_phone = st.text_input("Mobile / WhatsApp Number", placeholder="+91 98XXXXXXXX", key="gate_signup_phone")
            su_pw = st.text_input("Create Password", type="password", placeholder="Minimum 6 characters", key="gate_signup_password")
            su_pw2 = st.text_input("Confirm Password", type="password", placeholder="Re-enter password", key="gate_signup_confirm")

            if st.button("Create Free Account", key="gate_signup_submit", type="primary", use_container_width=True):
                name_clean = (su_name or "").strip()
                email_clean = (su_email or "").strip().lower()
                phone_clean = (su_phone or "").strip()
                if len(name_clean) < 2:
                    st.error("Please enter your full name (at least 2 characters).")
                elif not is_valid_email(email_clean):
                    st.error("Please enter a valid email address.")
                elif email_clean == OWNER_EMAIL_LOWER:
                    st.error("This email is reserved for the Owner Console. Please switch to 'Owner Sign In'.")
                elif len(re.sub(r"\D", "", phone_clean)) < 7:
                    st.error("Please enter a valid mobile number.")
                elif len(su_pw or "") < 6:
                    st.error("Password must be at least 6 characters long.")
                elif su_pw != su_pw2:
                    st.error("Passwords do not match.")
                else:
                    conn = db_connect()
                    try:
                        dup = conn.execute(
                            "SELECT id FROM users WHERE LOWER(email) = ?", (email_clean,)
                        ).fetchone()
                        if dup:
                            st.error("An account with this email already exists. Please Log In.")
                        else:
                            now = utc_now_iso()
                            uid = f"usr-{uuid.uuid4().hex[:10]}"
                            conn.execute(
                                """
                                INSERT INTO users
                                (id, name, email, phone, password_hash, role, subscription_status, subscription_plan, paper_capital, starting_capital, created_at, last_login_at)
                                VALUES (?, ?, ?, ?, ?, 'trader', 'free', '', ?, ?, ?, ?)
                                """,
                                (uid, name_clean, email_clean, phone_clean, hash_password(su_pw), STARTING_CAPITAL, STARTING_CAPITAL, now, now),
                            )
                            conn.execute(
                                """
                                INSERT INTO notifications (id, user_id, type, title, message, is_read, created_at)
                                VALUES (?, ?, 'info', ?, ?, 0, ?)
                                """,
                                (
                                    f"ntf-{uuid.uuid4().hex[:10]}",
                                    uid,
                                    "Welcome to NiftyDesk",
                                    "Your ₹10,00,000 Paper Trading account and Free Video Hub are ready.",
                                    now,
                                ),
                            )
                            append_audit(
                                conn,
                                "USER_SIGNUP",
                                f"New trader registered: {name_clean} ({email_clean}, {phone_clean})",
                                email_clean,
                            )
                            conn.commit()
                            new_user = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
                            complete_login(new_user, "USER_SIGNUP")
                    finally:
                        conn.close()

        # ---------------- MODE 3: OWNER SIGN IN ----------------
        else:
            has_owner = owner_account_exists()
            if has_owner:
                st.markdown(
                    clean_html(
                        f"""
                        <div class="nd-card-pad" style="margin-bottom:12px;border-color:#D4A14A;">
                            <div class="nd-eyebrow">Restricted Console</div>
                            <div style="font-family:'Outfit',sans-serif;font-size:1.25rem;font-weight:600;margin-bottom:4px;">Owner Sign In</div>
                            <div class="nd-muted">Authorized for <strong style="color:#F3F5F8;">{html.escape(OWNER_EMAIL)}</strong> only. Opens Owner Logs &amp; DB automatically.</div>
                        </div>
                        """
                    ),
                    unsafe_allow_html=True,
                )
                own_email = st.text_input(
                    "Owner Email",
                    value=OWNER_EMAIL,
                    key="gate_owner_email",
                )
                own_pw = st.text_input(
                    "Owner Password",
                    type="password",
                    placeholder="Enter owner password",
                    key="gate_owner_password",
                )
                if st.button("Sign In as Owner", key="gate_owner_submit", type="primary", use_container_width=True):
                    email_clean = (own_email or "").strip().lower()
                    if email_clean != OWNER_EMAIL_LOWER:
                        st.error(f"Only {OWNER_EMAIL} can sign in as Owner.")
                    elif not own_pw:
                        st.error("Please enter the owner password.")
                    else:
                        conn = db_connect()
                        try:
                            row = conn.execute(
                                "SELECT * FROM users WHERE LOWER(email) = ?", (OWNER_EMAIL_LOWER,)
                            ).fetchone()
                            if not row:
                                st.error("Owner account not found yet. Refresh to complete setup.")
                            else:
                                ok, needs_upgrade = verify_password(own_pw, row["password_hash"])
                                secret_pw = str(st.secrets.get("OWNER_PASSWORD", "")).strip()
                                if not ok and secret_pw and own_pw == secret_pw:
                                    ok, needs_upgrade = True, True
                                if not ok:
                                    st.error("Incorrect owner password.")
                                else:
                                    if needs_upgrade or row["role"] != "owner":
                                        conn.execute(
                                            "UPDATE users SET password_hash = ?, role = 'owner', subscription_status = 'active', subscription_plan = 'Owner Access' WHERE id = ?",
                                            (hash_password(own_pw) if needs_upgrade else row["password_hash"], row["id"]),
                                        )
                                        conn.commit()
                                    refreshed = dict(conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone())
                                    complete_login(refreshed, "OWNER_LOGIN")
                        finally:
                            conn.close()
            else:
                st.markdown(
                    clean_html(
                        f"""
                        <div class="nd-card-pad" style="margin-bottom:12px;border-color:#D4A14A;">
                            <div class="nd-eyebrow">One-Time Owner Setup</div>
                            <div style="font-family:'Outfit',sans-serif;font-size:1.25rem;font-weight:600;margin-bottom:4px;">Claim Owner Account</div>
                            <div class="nd-muted">Set a strong password for <strong style="color:#F3F5F8;">{html.escape(OWNER_EMAIL)}</strong> to lock the Owner Logs &amp; DB console.</div>
                        </div>
                        """
                    ),
                    unsafe_allow_html=True,
                )
                own_setup_email = st.text_input("Owner Email", value=OWNER_EMAIL, key="gate_owner_setup_email")
                own_setup_name = st.text_input("Owner Display Name", value=OWNER_NAME, key="gate_owner_setup_name")
                own_setup_pw = st.text_input("Create Owner Password", type="password", placeholder="Minimum 8 characters", key="gate_owner_setup_password")
                own_setup_pw2 = st.text_input("Confirm Owner Password", type="password", placeholder="Re-enter password", key="gate_owner_setup_confirm")
                if st.button("Claim & Sign In as Owner", key="gate_owner_setup_submit", type="primary", use_container_width=True):
                    email_clean = (own_setup_email or "").strip().lower()
                    if email_clean != OWNER_EMAIL_LOWER:
                        st.error(f"Only {OWNER_EMAIL} can claim owner access.")
                    elif len(own_setup_pw or "") < 8:
                        st.error("Owner password must be at least 8 characters.")
                    elif own_setup_pw != own_setup_pw2:
                        st.error("Passwords do not match.")
                    else:
                        conn = db_connect()
                        try:
                            existing = conn.execute(
                                "SELECT id FROM users WHERE LOWER(email) = ?", (OWNER_EMAIL_LOWER,)
                            ).fetchone()
                            now = utc_now_iso()
                            pw_hash = hash_password(own_setup_pw)
                            if existing:
                                uid = existing["id"]
                                conn.execute(
                                    "UPDATE users SET name = ?, password_hash = ?, role = 'owner', subscription_status = 'active', subscription_plan = 'Owner Access', last_login_at = ? WHERE id = ?",
                                    ((own_setup_name or OWNER_NAME).strip(), pw_hash, now, uid),
                                )
                            else:
                                uid = f"usr-owner-{uuid.uuid4().hex[:8]}"
                                conn.execute(
                                    """
                                    INSERT INTO users
                                    (id, name, email, phone, password_hash, role, subscription_status, subscription_plan, paper_capital, starting_capital, created_at, last_login_at)
                                    VALUES (?, ?, ?, ?, ?, 'owner', 'active', 'Owner Access', ?, ?, ?, ?)
                                    """,
                                    (uid, (own_setup_name or OWNER_NAME).strip(), OWNER_EMAIL_LOWER, OWNER_PHONE, pw_hash, STARTING_CAPITAL, STARTING_CAPITAL, now, now),
                                )
                            append_audit(conn, "OWNER_CLAIMED", f"Owner account claimed by {OWNER_EMAIL}", OWNER_EMAIL)
                            conn.commit()
                            owner_row = dict(conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone())
                            complete_login(owner_row, "OWNER_LOGIN")
                        finally:
                            conn.close()

        st.markdown(
            clean_html(
                f"""
                <div style="text-align:center;color:#64748B;font-size:0.78rem;margin-top:16px;">
                    Payments &amp; Support: {html.escape(OWNER_NAME)} · {html.escape(OWNER_PHONE)} · UPI <span class="nd-mono">{html.escape(OWNER_UPI_ID)}</span>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )


# ==============================================================================
# PAGE: HOME
# ==============================================================================
def render_home_page(user: dict[str, Any]) -> None:
    hero_uri = get_image_uri("hero")
    bg_css = (
        f"background-image: linear-gradient(110deg, rgba(10,13,18,0.92) 0%, rgba(15,20,29,0.78) 55%, rgba(10,13,18,0.58) 100%), url('{hero_uri}');"
        "background-size: cover; background-position: center;"
        if hero_uri
        else ""
    )
    st.markdown(
        clean_html(
            f"""
            <div class="nd-hero" style="{bg_css}">
                <div class="nd-eyebrow">{html.escape(OWNER_NAME)} Trading Desk · Nifty 50 &amp; BankNifty</div>
                <h1 style="font-size:2.35rem;line-height:1.12;max-width:680px;margin:0 0 12px 0;">
                    Master Nifty price action with risk-free live simulation.
                </h1>
                <p style="color:#CBD5E1;font-size:1rem;max-width:600px;line-height:1.55;margin:0 0 8px 0;">
                    Practice futures &amp; options with ₹10,00,000 virtual margin, learn from structured Free &amp; Paid Pro lessons, and get instant silent unlock alerts upon verification.
                </p>
            </div>
            """
        ),
        unsafe_allow_html=True,
    )

    c_cta1, c_cta2, _ = st.columns([1.2, 1.2, 2.6], gap="small")
    with c_cta1:
        if st.button("Open Paper Simulator", key="home_cta_sim", type="primary", use_container_width=True):
            st.session_state["nav_page"] = "Paper Simulator"
            safe_rerun("app")
    with c_cta2:
        if st.button("Browse Video Library", key="home_cta_vid", use_container_width=True):
            st.session_state["nav_page"] = "Video Library"
            safe_rerun("app")

    st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)

    conn = db_connect()
    try:
        vid_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        pos_count = conn.execute(
            "SELECT COUNT(*) FROM paper_positions WHERE user_id = ?", (user["id"],)
        ).fetchone()[0]
        featured = [
            dict(r)
            for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC LIMIT 4").fetchall()
        ]
    finally:
        conn.close()

    status_label = (
        "Owner"
        if is_owner_user(user)
        else {"active": "Pro Active", "pending": "Pending", "denied": "Denied"}.get(
            user.get("subscription_status", "free"), "Free Tier"
        )
    )
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    for col, lbl, val in [
        (k1, "Virtual Margin", format_inr(float(user.get("paper_capital", STARTING_CAPITAL)))),
        (k2, "Open Positions", str(pos_count)),
        (k3, "Video Modules", str(vid_count)),
        (k4, "Account Access", status_label),
    ]:
        with col:
            st.markdown(
                clean_html(
                    f"""
                    <div class="nd-kpi">
                        <div class="nd-kpi-label">{lbl}</div>
                        <div class="nd-kpi-val">{html.escape(val)}</div>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )

    st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
    st.markdown("### Featured Lessons")

    if not featured:
        st.info("No lessons published yet.")
    else:
        for i in range(0, len(featured), 2):
            row_items = featured[i : i + 2]
            cols = st.columns(2, gap="large")
            for idx, v in enumerate(row_items):
                with cols[idx]:
                    render_video_card(v, user, key_prefix=f"home_r{i}")
            st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)


# ==============================================================================
# PAGE: PAPER TRADING SIMULATOR
# ==============================================================================
def render_paper_simulator(user: dict[str, Any]) -> None:
    ensure_market_state()
    st.markdown(
        clean_html(
            """
            <div class="nd-eyebrow">Simulated NSE Derivatives Desk</div>
            <h2 style="margin-top:0;">Paper Trading Simulator</h2>
            """
        ),
        unsafe_allow_html=True,
    )

    top_l, top_m, top_r1, top_r2 = st.columns([1.4, 1.8, 1.0, 1.0], gap="small")
    with top_l:
        symbol = st.selectbox("Instrument", ["NIFTY", "BANKNIFTY"], key="sim_symbol")
    with top_r1:
        st.markdown('<div style="height:26px;"></div>', unsafe_allow_html=True)
        if st.button("Next Tick", key="sim_tick_1", type="primary", use_container_width=True):
            step_market_ticks(1)
            safe_rerun("app")
    with top_r2:
        st.markdown('<div style="height:26px;"></div>', unsafe_allow_html=True)
        if st.button("+5 Ticks", key="sim_tick_5", use_container_width=True):
            step_market_ticks(5)
            safe_rerun("app")

    spot = st.session_state["market_spot"][symbol]
    candles = st.session_state["market_candles"][symbol]
    lot_size = LOT_SIZES[symbol]
    step = STRIKE_STEPS[symbol]
    atm_strike = int(round(spot / step) * step)

    conn = db_connect()
    try:
        fresh_u = dict(conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())
        positions = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM paper_positions WHERE user_id = ? ORDER BY opened_at DESC",
                (user["id"],),
            ).fetchall()
        ]
        trades = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM paper_trades WHERE user_id = ? ORDER BY closed_at DESC LIMIT 50",
                (user["id"],),
            ).fetchall()
        ]
    finally:
        conn.close()

    capital = float(fresh_u.get("paper_capital", STARTING_CAPITAL))
    unrealized_total = 0.0
    for p in positions:
        ltp = get_position_ltp(p)
        diff = (ltp - float(p["entry_price"])) if p["side"] == "BUY" else (float(p["entry_price"]) - ltp)
        unrealized_total += diff * int(p["quantity"])
    realized_total = sum(float(t["realized_pnl"]) for t in trades)

    m1, m2, m3, m4 = st.columns(4, gap="medium")
    m1.metric(f"{symbol} Spot", f"{spot:,.2f}")
    m2.metric("Available Margin", format_inr(capital))
    m3.metric("Open P&L", format_inr(unrealized_total, signed=True))
    m4.metric("Realized P&L", format_inr(realized_total, signed=True))

    chart_col, ticket_col = st.columns([2.2, 1.0], gap="large")
    with chart_col:
        st.plotly_chart(build_candlestick_figure(symbol, candles), use_container_width=True)

    with ticket_col:
        st.markdown(
            clean_html(
                f"""
                <div class="nd-card-pad" style="margin-bottom:10px;">
                    <div class="nd-eyebrow">Order Ticket</div>
                    <div style="font-size:0.86rem;color:#CBD5E1;">{symbol} Lot Size: <strong class="nd-mono">{lot_size}</strong></div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        inst_type = st.selectbox("Contract Type", ["FUT", "CE", "PE"], key="sim_inst_type")
        strike_val: float | None = None
        if inst_type in {"CE", "PE"}:
            strikes = [atm_strike + off * step for off in range(-4, 5)]
            strike_val = float(
                st.selectbox("Strike Price", strikes, index=4, key="sim_strike")
            )
        side = st.selectbox("Side", ["BUY", "SELL"], key="sim_side")
        lots = int(st.number_input("Lots", min_value=1, max_value=50, value=1, step=1, key="sim_lots"))
        qty = lots * lot_size
        est_price = spot if inst_type == "FUT" else estimate_option_price(spot, float(strike_val or atm_strike), inst_type, symbol)
        margin_req = round(est_price * qty * (0.20 if inst_type == "FUT" else (1.0 if side == "BUY" else 0.35)), 2)

        st.markdown(
            clean_html(
                f"""
                <div style="background:#0E131B;border:1px solid #232B3A;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:0.83rem;">
                    <div style="display:flex;justify-content:space-between;margin-bottom:4px;"><span style="color:#94A3B8;">Est. Price</span><strong class="nd-mono">₹{est_price:,.2f}</strong></div>
                    <div style="display:flex;justify-content:space-between;margin-bottom:4px;"><span style="color:#94A3B8;">Quantity</span><strong class="nd-mono">{qty}</strong></div>
                    <div style="display:flex;justify-content:space-between;"><span style="color:#94A3B8;">Est. Margin</span><strong class="nd-mono">{format_inr(margin_req)}</strong></div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        if st.button(f"Place {side} Order", key="sim_place_order", type="primary", use_container_width=True):
            if margin_req > capital:
                st.error("Insufficient virtual margin for this order.")
            else:
                conn = db_connect()
                try:
                    conn.execute(
                        """
                        INSERT INTO paper_positions
                        (id, user_id, symbol, instrument_type, strike, side, lots, lot_size, quantity, entry_price, opened_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"pos-{uuid.uuid4().hex[:10]}",
                            user["id"],
                            symbol,
                            inst_type,
                            strike_val,
                            side,
                            lots,
                            lot_size,
                            qty,
                            est_price,
                            utc_now_iso(),
                        ),
                    )
                    conn.execute(
                        "UPDATE users SET paper_capital = ? WHERE id = ?",
                        (round(capital - margin_req, 2), user["id"]),
                    )
                    conn.commit()
                finally:
                    conn.close()
                safe_toast(f"{side} {lots} lot {symbol} {inst_type} placed @ ₹{est_price:,.2f}", icon="✅")
                safe_rerun("app")

        if st.button("Reset ₹10L Capital", key="sim_reset_cap", use_container_width=True):
            conn = db_connect()
            try:
                conn.execute("DELETE FROM paper_positions WHERE user_id = ?", (user["id"],))
                conn.execute("DELETE FROM paper_trades WHERE user_id = ?", (user["id"],))
                conn.execute(
                    "UPDATE users SET paper_capital = ?, starting_capital = ? WHERE id = ?",
                    (STARTING_CAPITAL, STARTING_CAPITAL, user["id"]),
                )
                conn.commit()
            finally:
                conn.close()
            safe_toast("Paper trading account reset to ₹10,00,000.", icon="🔄")
            safe_rerun("app")

    st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)

    # Open Positions
    hp_l, hp_r = st.columns([3, 1])
    with hp_l:
        st.markdown("### Open Positions")
    with hp_r:
        if positions and st.button("Square Off All", key="sim_sq_all", use_container_width=True):
            conn = db_connect()
            try:
                cur_cap = float(conn.execute("SELECT paper_capital FROM users WHERE id = ?", (user["id"],)).fetchone()[0])
                now = utc_now_iso()
                for p in positions:
                    ltp = get_position_ltp(p)
                    pnl = ((ltp - float(p["entry_price"])) if p["side"] == "BUY" else (float(p["entry_price"]) - ltp)) * int(p["quantity"])
                    released = float(p["entry_price"]) * int(p["quantity"]) * (0.20 if p["instrument_type"] == "FUT" else (1.0 if p["side"] == "BUY" else 0.35))
                    cur_cap += released + pnl
                    conn.execute(
                        """
                        INSERT INTO paper_trades
                        (id, user_id, symbol, instrument_type, strike, side, lots, quantity, entry_price, exit_price, realized_pnl, opened_at, closed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (f"trd-{uuid.uuid4().hex[:10]}", user["id"], p["symbol"], p["instrument_type"], p["strike"], p["side"], p["lots"], p["quantity"], p["entry_price"], ltp, round(pnl, 2), p["opened_at"], now),
                    )
                conn.execute("DELETE FROM paper_positions WHERE user_id = ?", (user["id"],))
                conn.execute("UPDATE users SET paper_capital = ? WHERE id = ?", (round(max(0.0, cur_cap), 2), user["id"]))
                conn.commit()
            finally:
                conn.close()
            safe_toast("All open positions squared off.", icon="✅")
            safe_rerun("app")

    if not positions:
        st.info("No open positions. Place a paper order from the ticket above.")
    else:
        for p in positions:
            ltp = get_position_ltp(p)
            pnl = ((ltp - float(p["entry_price"])) if p["side"] == "BUY" else (float(p["entry_price"]) - ltp)) * int(p["quantity"])
            pnl_color = "#4ADE80" if pnl >= 0 else "#F87171"
            label = f"{p['symbol']} {int(p['strike']) if p['strike'] else ''} {p['instrument_type']}".strip()
            pc1, pc2, pc3, pc4, pc5 = st.columns([2.2, 1.0, 1.2, 1.2, 1.0])
            pc1.markdown(f"**{label}** · `{p['side']}` · {p['lots']}L ({p['quantity']} qty)")
            pc2.markdown(f"<span class='nd-mono'>Avg ₹{float(p['entry_price']):,.2f}</span>", unsafe_allow_html=True)
            pc3.markdown(f"<span class='nd-mono'>LTP ₹{ltp:,.2f}</span>", unsafe_allow_html=True)
            pc4.markdown(f"<span class='nd-mono' style='color:{pnl_color};font-weight:600;'>{format_inr(pnl, signed=True)}</span>", unsafe_allow_html=True)
            with pc5:
                if st.button("Square Off", key=f"sim_sq_{p['id']}", use_container_width=True):
                    conn = db_connect()
                    try:
                        cur_cap = float(conn.execute("SELECT paper_capital FROM users WHERE id = ?", (user["id"],)).fetchone()[0])
                        released = float(p["entry_price"]) * int(p["quantity"]) * (0.20 if p["instrument_type"] == "FUT" else (1.0 if p["side"] == "BUY" else 0.35))
                        conn.execute(
                            """
                            INSERT INTO paper_trades
                            (id, user_id, symbol, instrument_type, strike, side, lots, quantity, entry_price, exit_price, realized_pnl, opened_at, closed_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (f"trd-{uuid.uuid4().hex[:10]}", user["id"], p["symbol"], p["instrument_type"], p["strike"], p["side"], p["lots"], p["quantity"], p["entry_price"], ltp, round(pnl, 2), p["opened_at"], utc_now_iso()),
                        )
                        conn.execute("DELETE FROM paper_positions WHERE id = ?", (p["id"],))
                        conn.execute("UPDATE users SET paper_capital = ? WHERE id = ?", (round(max(0.0, cur_cap + released + pnl), 2), user["id"]))
                        conn.commit()
                    finally:
                        conn.close()
                    safe_rerun("app")

    st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)
    st.markdown(f"### Simulated Option Chain — {symbol} (ATM {atm_strike})")
    st.dataframe(build_option_chain_df(symbol, spot), use_container_width=True, hide_index=True)

    st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)
    st.markdown("### Closed Trade History")
    if not trades:
        st.caption("Closed trades will appear here after you square off a position.")
    else:
        tdf = pd.DataFrame([
            {
                "Contract": f"{t['symbol']} {int(t['strike']) if t['strike'] else ''} {t['instrument_type']}".strip(),
                "Side": t["side"],
                "Qty": t["quantity"],
                "Entry": f"₹{float(t['entry_price']):,.2f}",
                "Exit": f"₹{float(t['exit_price']):,.2f}",
                "Realized P&L": format_inr(float(t["realized_pnl"]), signed=True),
                "Closed At": str(t["closed_at"])[:19].replace("T", " "),
            }
            for t in trades
        ])
        st.dataframe(tdf, use_container_width=True, hide_index=True)


# ==============================================================================
# PAGE: VIDEO LIBRARY
# ==============================================================================
def render_video_library(user: dict[str, Any]) -> None:
    st.markdown(
        clean_html(
            """
            <div class="nd-eyebrow">Structured Learning Hub</div>
            <h2 style="margin-top:0;">Video Library</h2>
            <p class="nd-muted" style="margin-top:-6px;">Public view &amp; like counts are shown below. Individual viewer &amp; liker identities are visible strictly to the owner.</p>
            """
        ),
        unsafe_allow_html=True,
    )

    conn = db_connect()
    try:
        all_videos = [
            dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY tier ASC, created_at DESC").fetchall()
        ]
    finally:
        conn.close()

    # Active Player View
    active_vid_id = st.session_state.get("active_video_id")
    if active_vid_id:
        active = next((v for v in all_videos if v["id"] == active_vid_id), None)
        if active and (active["tier"] == "free" or is_pro_unlocked(user)):
            st.markdown(
                clean_html(
                    f"""
                    <div class="nd-card-pad" style="margin-bottom:16px;border-color:#D4A14A;">
                        <div class="nd-eyebrow">Now Watching · {html.escape(active["tier"].upper())} · {html.escape(active.get("category", ""))}</div>
                        <h3 style="margin:0 0 8px 0;">{html.escape(active["title"])}</h3>
                        <p class="nd-muted" style="margin:0;">{html.escape(active.get("description", ""))}</p>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )
            src = (active.get("video_source") or "").strip()
            stype = active.get("source_type", "lesson")
            if stype == "upload" and src:
                candidate = Path(src) if Path(src).is_absolute() else UPLOADS_DIR / Path(src).name
                if is_confined_path(candidate, UPLOADS_DIR) and candidate.is_file():
                    st.video(str(candidate))
                else:
                    st.warning("Uploaded video file is no longer available on disk.")
            elif stype == "youtube" or (src and youtube_embed_url(src)):
                st.video(src)
            elif src and is_safe_http_url(src):
                st.video(src)
            else:
                st.info("Starter lesson walkthrough card. Upload an MP4 or attach a YouTube link in Owner Logs & DB → Upload & Manage Videos to stream video here.")

            if st.button("Close Player", key="vid_close_player"):
                st.session_state["active_video_id"] = None
                safe_rerun("app")
            st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)

    f1, f2 = st.columns([2.2, 1.0], gap="medium")
    with f1:
        search_q = st.text_input("Search Lessons", placeholder="Search Nifty, options, expiry, risk...", key="vid_search")
    with f2:
        tier_filter = st.selectbox("Tier", ["All", "Free", "Paid Pro"], key="vid_tier_filter")

    q = (search_q or "").strip().lower()
    filtered = [
        v for v in all_videos
        if (not q or q in v["title"].lower() or q in (v.get("description") or "").lower() or q in (v.get("category") or "").lower())
        and (tier_filter == "All" or (tier_filter == "Free" and v["tier"] == "free") or (tier_filter == "Paid Pro" and v["tier"] == "paid"))
    ]

    free_vids = [v for v in filtered if v["tier"] == "free"]
    paid_vids = [v for v in filtered if v["tier"] == "paid"]

    if tier_filter in {"All", "Free"}:
        st.markdown("### Free Lessons")
        if not free_vids:
            st.caption("No free lessons match your filter.")
        else:
            for i in range(0, len(free_vids), 2):
                cols = st.columns(2, gap="large")
                for idx, v in enumerate(free_vids[i : i + 2]):
                    with cols[idx]:
                        render_video_card(v, user, key_prefix=f"vid_free_r{i}")
                st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)

    if tier_filter in {"All", "Paid Pro"}:
        st.markdown("### Paid Pro Lessons")
        if not paid_vids:
            st.caption("No Paid Pro lessons match your filter.")
        else:
            for i in range(0, len(paid_vids), 2):
                cols = st.columns(2, gap="large")
                for idx, v in enumerate(paid_vids[i : i + 2]):
                    with cols[idx]:
                        render_video_card(v, user, key_prefix=f"vid_paid_r{i}")
                st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)


# ==============================================================================
# PAGE: SUBSCRIBE & VERIFY (SILENT APPROVAL FLOW — NO WHATSAPP MESSAGE BOX)
# ==============================================================================
def render_subscribe_page(user: dict[str, Any]) -> None:
    st.markdown(
        clean_html(
            """
            <div class="nd-eyebrow">Unlock Paid Pro Modules</div>
            <h2 style="margin-top:0;">Subscribe &amp; Verify</h2>
            <p class="nd-muted" style="margin-top:-6px;">Pay via UPI / GPay, enter your UTR reference below, and receive a live unlock alert automatically when approved — no page refresh needed.</p>
            """
        ),
        unsafe_allow_html=True,
    )

    if is_pro_unlocked(user):
        st.success(f"Your Paid Pro access is ACTIVE ({user.get('subscription_plan') or 'Pro Access'}). All Paid videos are unlocked.")
    elif user.get("subscription_status") == "pending":
        st.warning("Your payment verification is currently pending review. This screen will unlock automatically the moment it is approved.")
    elif user.get("subscription_status") == "denied":
        st.error(f"Your last payment request could not be verified. Please double-check your UTR and resubmit, or reach out to {OWNER_PHONE}.")

    # Plan Cards
    pcols = st.columns(3, gap="medium")
    for idx, (pid, plan) in enumerate(PLANS.items()):
        feats_html = "".join(
            f"<li style='margin-bottom:5px;color:#CBD5E1;font-size:0.84rem;'>{html.escape(f)}</li>"
            for f in plan["features"]
        )
        with pcols[idx]:
            st.markdown(
                clean_html(
                    f"""
                    <div class="nd-card-pad" style="min-height:240px;">
                        <div class="nd-eyebrow">{html.escape(plan['billing'])}</div>
                        <div style="font-family:'Outfit',sans-serif;font-size:1.25rem;font-weight:600;margin-bottom:4px;">{html.escape(plan['name'])}</div>
                        <div class="nd-mono" style="font-size:1.85rem;font-weight:700;color:#D4A14A;margin-bottom:12px;">₹{plan['price']:,}</div>
                        <ul style="padding-left:18px;margin:0;">{feats_html}</ul>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )

    st.markdown('<div style="height:22px;"></div>', unsafe_allow_html=True)

    qr_col, form_col = st.columns([1.05, 1.35], gap="large")
    with qr_col:
        st.markdown(
            clean_html(
                f"""
                <div class="nd-card-pad" style="margin-bottom:12px;">
                    <div class="nd-eyebrow">Official UPI Details</div>
                    <div style="font-size:0.9rem;margin-bottom:6px;"><span style="color:#94A3B8;">Name:</span> <strong>{html.escape(OWNER_NAME)}</strong></div>
                    <div style="font-size:0.9rem;margin-bottom:6px;"><span style="color:#94A3B8;">UPI ID:</span> <strong class="nd-mono" style="color:#D4A14A;">{html.escape(OWNER_UPI_ID)}</strong></div>
                    <div style="font-size:0.9rem;"><span style="color:#94A3B8;">Contact:</span> <strong class="nd-mono">{html.escape(OWNER_PHONE)}</strong></div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        qr_path = find_image_file("qr")
        if qr_path is not None:
            st.image(str(qr_path), caption=f"Scan & Pay — {OWNER_NAME} ({OWNER_UPI_ID})", use_container_width=True)
        else:
            qr_bytes = make_upi_qr_bytes(OWNER_UPI_ID, OWNER_NAME)
            if qr_bytes:
                st.image(qr_bytes, caption=f"Scan & Pay — {OWNER_NAME} ({OWNER_UPI_ID})", use_container_width=True)
            else:
                st.info(f"Upload qr.jpg to your repo root or pay directly to UPI ID: {OWNER_UPI_ID}")

    with form_col:
        st.markdown(
            clean_html(
                """
                <div class="nd-card-pad" style="margin-bottom:12px;">
                    <div class="nd-eyebrow">Silent Verification Request</div>
                    <div style="font-family:'Outfit',sans-serif;font-size:1.2rem;font-weight:600;margin-bottom:4px;">Submit Payment UTR</div>
                    <div class="nd-muted">Your payment reference goes straight into the owner's verification queue. You'll receive a live notification here when approved or denied.</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )
        plan_labels = {pid: f"{p['name']} — ₹{p['price']:,}" for pid, p in PLANS.items()}
        selected_pid = st.selectbox(
            "Selected Plan",
            options=list(PLANS.keys()),
            format_func=lambda x: plan_labels[x],
            key="sub_plan_select",
        )
        sub_phone = st.text_input(
            "Contact Phone",
            value=user.get("phone") or "",
            placeholder="+91 98XXXXXXXX",
            key="sub_phone_input",
        )
        sub_utr = st.text_input(
            "UTR / Transaction Reference No.",
            placeholder="e.g. 436512897450",
            key="sub_utr_input",
        )
        sub_note = st.text_area(
            "Optional Note",
            placeholder="Paid via GPay / PhonePe / Paytm",
            height=78,
            key="sub_note_input",
        )
        if st.button("Submit Payment for Verification", key="sub_submit_btn", type="primary", use_container_width=True):
            utr_clean = (sub_utr or "").strip()
            if len(utr_clean) < 6:
                st.error("Please enter a valid UTR / Transaction Reference (minimum 6 characters).")
            else:
                plan = PLANS[selected_pid]
                now = utc_now_iso()
                conn = db_connect()
                try:
                    if sub_phone.strip():
                        conn.execute(
                            "UPDATE users SET phone = ? WHERE id = ?",
                            (sub_phone.strip(), user["id"]),
                        )
                    conn.execute(
                        """
                        INSERT INTO payments
                        (id, user_id, user_name, user_email, user_phone, plan_id, plan_name, amount, utr, note, status, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                        """,
                        (
                            f"pay-{uuid.uuid4().hex[:10]}",
                            user["id"],
                            user["name"],
                            user["email"],
                            sub_phone.strip() or user.get("phone", ""),
                            plan["id"],
                            plan["name"],
                            plan["price"],
                            utr_clean,
                            (sub_note or "").strip(),
                            now,
                            now,
                        ),
                    )
                    if not is_pro_unlocked(user):
                        conn.execute(
                            "UPDATE users SET subscription_status = 'pending' WHERE id = ?",
                            (user["id"],),
                        )
                    conn.execute(
                        """
                        INSERT INTO notifications (id, user_id, type, title, message, is_read, created_at)
                        VALUES (?, ?, 'subscription_pending', ?, ?, 0, ?)
                        """,
                        (
                            f"ntf-{uuid.uuid4().hex[:10]}",
                            user["id"],
                            "Payment Verification Queued",
                            f"Your {plan['name']} request (UTR: {utr_clean}) was submitted silently to {OWNER_NAME}. You will receive a live alert when approved or denied.",
                            now,
                        ),
                    )
                    append_audit(
                        conn,
                        "PAYMENT_SUBMITTED",
                        f"{user['name']} submitted {plan['name']} (₹{plan['price']}) · UTR {utr_clean}",
                        user["email"],
                    )
                    conn.commit()
                finally:
                    conn.close()
                st.session_state["last_sub_status"] = "pending"
                st.success("Payment submitted silently! Keep this app open to receive your live approval notification automatically.")
                safe_rerun("app")

    st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)
    st.markdown("### Your Payment Requests")
    conn = db_connect()
    try:
        my_pays = [
            dict(r)
            for r in conn.execute(
                "SELECT plan_name, amount, utr, status, created_at, updated_at FROM payments WHERE user_id = ? ORDER BY created_at DESC",
                (user["id"],),
            ).fetchall()
        ]
    finally:
        conn.close()

    if not my_pays:
        st.caption("No payment requests submitted yet.")
    else:
        st.dataframe(
            pd.DataFrame([
                {
                    "Plan": p["plan_name"],
                    "Amount": f"₹{float(p['amount']):,.0f}",
                    "UTR": p["utr"],
                    "Status": str(p["status"]).upper(),
                    "Submitted": str(p["created_at"])[:19].replace("T", " "),
                    "Updated": str(p["updated_at"] or "")[:19].replace("T", " "),
                }
                for p in my_pays
            ]),
            use_container_width=True,
            hide_index=True,
        )


# ==============================================================================
# PAGE: OWNER LOGS & DB (STRICTLY OWNER ONLY)
# ==============================================================================
def render_owner_console(user: dict[str, Any]) -> None:
    if not is_owner_user(user):
        st.error("Access Denied. This console is restricted strictly to the owner.")
        return

    st.markdown(
        clean_html(
            f"""
            <div class="nd-eyebrow">Strictly Restricted · {html.escape(OWNER_EMAIL)}</div>
            <h2 style="margin-top:0;">Owner Logs &amp; Database Console</h2>
            """
        ),
        unsafe_allow_html=True,
    )

    conn = db_connect()
    try:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_subs = conn.execute(
            "SELECT COUNT(*) FROM users WHERE subscription_status = 'active' AND role != 'owner'"
        ).fetchone()[0]
        pending_pays = conn.execute(
            "SELECT COUNT(*) FROM payments WHERE status = 'pending'"
        ).fetchone()[0]
        total_vids = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
        total_views = conn.execute("SELECT COUNT(*) FROM video_views").fetchone()[0]
        total_likes = conn.execute("SELECT COUNT(*) FROM video_likes").fetchone()[0]
    finally:
        conn.close()

    kcols = st.columns(6, gap="small")
    for col, lbl, val in [
        (kcols[0], "Total Users", total_users),
        (kcols[1], "Active Pro", active_subs),
        (kcols[2], "Pending Pay", pending_pays),
        (kcols[3], "Videos", total_vids),
        (kcols[4], "Total Views", total_views),
        (kcols[5], "Total Likes", total_likes),
    ]:
        with col:
            st.markdown(
                clean_html(
                    f"""
                    <div class="nd-kpi" style="padding:12px 12px;">
                        <div class="nd-kpi-label">{lbl}</div>
                        <div class="nd-kpi-val" style="font-size:1.18rem;">{val}</div>
                    </div>
                    """
                ),
                unsafe_allow_html=True,
            )

    st.markdown('<div style="height:16px;"></div>', unsafe_allow_html=True)

    if "owner_tab" not in st.session_state:
        st.session_state["owner_tab"] = "payments"

    tabs = [
        ("payments", "Payment Queue"),
        ("videos", "Upload & Manage Videos"),
        ("engagement", "Who Viewed & Liked"),
        ("users", "Users DB"),
        ("leaderboard", "Paper Leaderboard"),
        ("audit", "Audit Logs & Backup"),
    ]
    tcols = st.columns(len(tabs), gap="small")
    active_tab = st.session_state["owner_tab"]
    for idx, (tid, tlabel) in enumerate(tabs):
        with tcols[idx]:
            if st.button(
                tlabel,
                key=f"own_tab_{tid}",
                type="primary" if active_tab == tid else "secondary",
                use_container_width=True,
            ):
                st.session_state["owner_tab"] = tid
                safe_rerun("app")

    st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)

    # ---------------- TAB 1: PAYMENT QUEUE ----------------
    if active_tab == "payments":
        p_filter = st.selectbox("Filter Requests", ["Pending Only", "All Requests"], key="own_pay_filter")
        conn = db_connect()
        try:
            if p_filter == "Pending Only":
                pays = [dict(r) for r in conn.execute("SELECT * FROM payments WHERE status = 'pending' ORDER BY created_at DESC").fetchall()]
            else:
                pays = [dict(r) for r in conn.execute("SELECT * FROM payments ORDER BY created_at DESC").fetchall()]
        finally:
            conn.close()

        if not pays:
            st.info("No payment requests in this view.")
        else:
            for p in pays:
                bcls = {"pending": "nd-badge-pending", "allowed": "nd-badge-free", "denied": "nd-badge-denied"}.get(p["status"], "nd-badge-pending")
                st.markdown(
                    clean_html(
                        f"""
                        <div class="nd-card-pad" style="margin-bottom:8px;">
                            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                                <strong>{html.escape(p['user_name'] or '')} ({html.escape(p['user_email'] or '')})</strong>
                                <span class="nd-badge {bcls}">{html.escape(str(p['status']).upper())}</span>
                            </div>
                            <div style="font-size:0.86rem;color:#CBD5E1;">
                                Plan: <strong>{html.escape(p['plan_name'] or '')}</strong> ·
                                Amount: <strong class="nd-mono">₹{float(p['amount']):,.0f}</strong> ·
                                UTR: <strong class="nd-mono" style="color:#D4A14A;">{html.escape(p['utr'] or '')}</strong> ·
                                Phone: <span class="nd-mono">{html.escape(p['user_phone'] or '-')}</span>
                            </div>
                            <div style="font-size:0.78rem;color:#64748B;margin-top:4px;">
                                Submitted: {html.escape(str(p['created_at'])[:19].replace('T', ' '))}
                                {(' · Note: ' + html.escape(p['note'])) if p.get('note') else ''}
                            </div>
                        </div>
                        """
                    ),
                    unsafe_allow_html=True,
                )
                a1, a2, _ = st.columns([1, 1, 3])
                with a1:
                    if st.button("Allow Access", key=f"own_allow_{p['id']}", type="primary", use_container_width=True):
                        ok, msg = apply_subscription_decision(p["id"], "allowed", OWNER_NAME, user["email"])
                        if ok:
                            st.success(msg)
                            safe_rerun("app")
                        else:
                            st.error(msg)
                with a2:
                    if st.button("Deny Request", key=f"own_deny_{p['id']}", use_container_width=True):
                        ok, msg = apply_subscription_decision(p["id"], "denied", OWNER_NAME, user["email"])
                        if ok:
                            st.warning(msg)
                            safe_rerun("app")
                        else:
                            st.error(msg)

    # ---------------- TAB 2: UPLOAD & MANAGE VIDEOS ----------------
    elif active_tab == "videos":
        st.markdown("### Publish New Lesson")
        v_title = st.text_input("Video Title", placeholder="e.g. BankNifty Expiry Scalping Strategy", key="own_vid_title")
        vc1, vc2, vc3 = st.columns(3)
        with vc1:
            v_tier = st.selectbox("Tier", ["free", "paid"], key="own_vid_tier")
        with vc2:
            v_cat = st.text_input("Category", value="Nifty Strategy", key="own_vid_cat")
        with vc3:
            v_dur = st.text_input("Duration", value="15:00", key="own_vid_dur")
        v_desc = st.text_area("Description", placeholder="Short summary of what traders will learn...", height=80, key="own_vid_desc")
        v_url = st.text_input("YouTube or Direct Video URL (optional if uploading file)", placeholder="https://www.youtube.com/watch?v=...", key="own_vid_url")
        v_file = st.file_uploader("Or Upload Video File (.mp4, .webm, .mov — max 50 MB)", type=["mp4", "webm", "mov"], key="own_vid_file")
        v_thumb_file = st.file_uploader("Optional Thumbnail Image (.jpg, .png, .webp)", type=["jpg", "jpeg", "png", "webp"], key="own_vid_thumb")

        if st.button("Publish Video Lesson", key="own_vid_publish", type="primary"):
            title_clean = (v_title or "").strip()
            url_clean = (v_url or "").strip()
            if len(title_clean) < 3:
                st.error("Please enter a valid video title (at least 3 characters).")
            elif url_clean and not is_safe_http_url(url_clean):
                st.error("Video URL must start with https:// or http://.")
            else:
                saved_source = url_clean
                source_type = "youtube" if (url_clean and youtube_embed_url(url_clean)) else ("external" if url_clean else "lesson")
                upload_err = ""
                if v_file is not None:
                    ext = Path(v_file.name).suffix.lower()
                    data = v_file.getvalue()
                    if ext not in ALLOWED_VIDEO_EXTS:
                        upload_err = "Unsupported video file type."
                    elif len(data) > MAX_VIDEO_UPLOAD_BYTES:
                        upload_err = "Video file exceeds 50 MB limit."
                    else:
                        fname = f"vid-{uuid.uuid4().hex[:12]}{ext}"
                        target = UPLOADS_DIR / fname
                        if is_confined_path(target, UPLOADS_DIR):
                            target.write_bytes(data)
                            saved_source = fname
                            source_type = "upload"

                thumb_val = "thumb_paid_1" if v_tier == "paid" else "thumb_free_1"
                if v_thumb_file is not None and not upload_err:
                    text = Path(v_thumb_file.name).suffix.lower()
                    tdata = v_thumb_file.getvalue()
                    if text not in ALLOWED_IMAGE_EXTS:
                        upload_err = "Unsupported thumbnail image type."
                    elif len(tdata) > MAX_IMAGE_UPLOAD_BYTES:
                        upload_err = "Thumbnail image exceeds 10 MB limit."
                    else:
                        tname = f"thumb-{uuid.uuid4().hex[:12]}{text}"
                        tpath = UPLOADS_DIR / tname
                        if is_confined_path(tpath, UPLOADS_DIR):
                            tpath.write_bytes(tdata)
                            thumb_val = str(tpath)

                if upload_err:
                    st.error(upload_err)
                else:
                    conn = db_connect()
                    try:
                        conn.execute(
                            """
                            INSERT INTO videos
                            (id, title, description, tier, category, duration, thumbnail, video_source, source_type, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                f"vid-{uuid.uuid4().hex[:8]}",
                                title_clean,
                                (v_desc or "").strip(),
                                v_tier,
                                (v_cat or "Strategy").strip(),
                                (v_dur or "12:00").strip(),
                                thumb_val,
                                saved_source,
                                source_type,
                                utc_now_iso(),
                            ),
                        )
                        append_audit(conn, "VIDEO_UPLOADED", f"Published {v_tier.upper()} lesson: {title_clean}", user["email"])
                        conn.commit()
                    finally:
                        conn.close()
                    st.success(f"Published '{title_clean}'.")
                    safe_rerun("app")

        st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)
        st.markdown("### Manage Existing Videos (Delete Duplicates Here)")
        conn = db_connect()
        try:
            vids = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()]
        finally:
            conn.close()
        if not vids:
            st.info("No videos in database.")
        else:
            for v in vids:
                vc_l, vc_m, vc_r = st.columns([3.2, 1.3, 0.9])
                with vc_l:
                    st.markdown(f"**{v['title']}**  \n<span class='nd-muted'>{v['tier'].upper()} · {v.get('category','')} · {v.get('duration','')} · `{v['id']}`</span>", unsafe_allow_html=True)
                with vc_m:
                    st.caption(f"Source: {v.get('source_type','lesson')}")
                with vc_r:
                    if st.button("Delete", key=f"own_del_vid_{v['id']}", use_container_width=True):
                        ok, msg = delete_video_by_id(v["id"], user["email"])
                        if ok:
                            st.success(msg)
                            safe_rerun("app")
                        else:
                            st.error(msg)

    # ---------------- TAB 3: WHO VIEWED & LIKED ----------------
    elif active_tab == "engagement":
        conn = db_connect()
        try:
            views = [dict(r) for r in conn.execute("SELECT video_title, user_name, user_email, viewed_at FROM video_views ORDER BY viewed_at DESC LIMIT 500").fetchall()]
            likes = [dict(r) for r in conn.execute("SELECT video_title, user_name, user_email, liked_at FROM video_likes ORDER BY liked_at DESC LIMIT 500").fetchall()]
        finally:
            conn.close()

        st.markdown("### Who Viewed Each Video (Owner Only)")
        if views:
            st.dataframe(pd.DataFrame(views), use_container_width=True, hide_index=True)
            st.download_button(
                "Download Views CSV",
                data=rows_to_csv_bytes(views),
                file_name="niftydesk_video_views.csv",
                mime="text/csv",
                key="own_dl_views_csv",
            )
        else:
            st.caption("No video views recorded yet.")

        st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)
        st.markdown("### Who Liked Each Video (Owner Only)")
        if likes:
            st.dataframe(pd.DataFrame(likes), use_container_width=True, hide_index=True)
            st.download_button(
                "Download Likes CSV",
                data=rows_to_csv_bytes(likes),
                file_name="niftydesk_video_likes.csv",
                mime="text/csv",
                key="own_dl_likes_csv",
            )
        else:
            st.caption("No video likes recorded yet.")

    # ---------------- TAB 4: USERS DB ----------------
    elif active_tab == "users":
        u_search = st.text_input("Search Users", placeholder="Filter by name, email, or phone...", key="own_user_search")
        conn = db_connect()
        try:
            users_all = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, name, email, phone, role, subscription_status, subscription_plan, paper_capital, created_at, last_login_at FROM users ORDER BY created_at DESC"
                ).fetchall()
            ]
        finally:
            conn.close()
        uq = (u_search or "").strip().lower()
        users_f = [
            u for u in users_all
            if not uq or uq in u["name"].lower() or uq in u["email"].lower() or uq in (u.get("phone") or "").lower()
        ]
        st.dataframe(pd.DataFrame(users_f), use_container_width=True, hide_index=True)
        if users_all:
            st.download_button(
                "Download Users CSV",
                data=rows_to_csv_bytes(users_all),
                file_name="niftydesk_users.csv",
                mime="text/csv",
                key="own_dl_users_csv",
            )

        st.markdown('<div style="height:14px;"></div>', unsafe_allow_html=True)
        st.markdown("### Manual Subscription Override")
        traders = [u for u in users_all if u["role"] != "owner"]
        if traders:
            sel_uid = st.selectbox(
                "Select Trader",
                options=[t["id"] for t in traders],
                format_func=lambda x: next((f"{t['name']} ({t['email']}) — {t['subscription_status'].upper()}" for t in traders if t["id"] == x), x),
                key="own_manual_uid",
            )
            mc1, mc2, mc3 = st.columns(3)
            for col, label, new_st in [
                (mc1, "Grant Pro", "active"),
                (mc2, "Set Free", "free"),
                (mc3, "Deny Access", "denied"),
            ]:
                with col:
                    if st.button(label, key=f"own_manual_{new_st}", type="primary" if new_st == "active" else "secondary", use_container_width=True):
                        conn = db_connect()
                        try:
                            target = conn.execute("SELECT name, email FROM users WHERE id = ?", (sel_uid,)).fetchone()
                            conn.execute(
                                "UPDATE users SET subscription_status = ?, subscription_plan = ? WHERE id = ?",
                                (new_st, "Owner Granted Pro" if new_st == "active" else "", sel_uid),
                            )
                            title = "Pro Access Activated" if new_st == "active" else ("Access Denied" if new_st == "denied" else "Plan Set to Free")
                            conn.execute(
                                """
                                INSERT INTO notifications (id, user_id, type, title, message, is_read, created_at)
                                VALUES (?, ?, ?, ?, ?, 0, ?)
                                """,
                                (
                                    f"ntf-{uuid.uuid4().hex[:10]}",
                                    sel_uid,
                                    "subscription_allowed" if new_st == "active" else "info",
                                    title,
                                    f"{OWNER_NAME} updated your subscription status to {new_st.upper()}.",
                                    utc_now_iso(),
                                ),
                            )
                            append_audit(conn, "USER_PLAN_UPDATED", f"{target['name']} ({target['email']}) -> {new_st.upper()}", user["email"])
                            conn.commit()
                        finally:
                            conn.close()
                        st.success(f"Updated status to {new_st.upper()}.")
                        safe_rerun("app")
        else:
            st.caption("No trader accounts registered yet.")

    # ---------------- TAB 5: PAPER LEADERBOARD ----------------
    elif active_tab == "leaderboard":
        conn = db_connect()
        try:
            traders = [
                dict(r)
                for r in conn.execute("SELECT id, name, email, paper_capital FROM users WHERE role != 'owner'").fetchall()
            ]
            board = []
            for t in traders:
                pnl = conn.execute(
                    "SELECT COALESCE(SUM(realized_pnl), 0) FROM paper_trades WHERE user_id = ?", (t["id"],)
                ).fetchone()[0]
                t_cnt = conn.execute(
                    "SELECT COUNT(*) FROM paper_trades WHERE user_id = ?", (t["id"],)
                ).fetchone()[0]
                o_cnt = conn.execute(
                    "SELECT COUNT(*) FROM paper_positions WHERE user_id = ?", (t["id"],)
                ).fetchone()[0]
                board.append({
                    "Trader": t["name"],
                    "Email": t["email"],
                    "Realized P&L": round(float(pnl), 2),
                    "Closed Trades": t_cnt,
                    "Open Positions": o_cnt,
                    "Capital": round(float(t["paper_capital"]), 2),
                })
        finally:
            conn.close()
        board.sort(key=lambda x: x["Realized P&L"], reverse=True)
        if board:
            st.dataframe(pd.DataFrame(board), use_container_width=True, hide_index=True)
        else:
            st.info("No trader paper accounts yet.")

    # ---------------- TAB 6: AUDIT LOGS, IMAGE STATUS & BACKUP ----------------
    elif active_tab == "audit":
        st.markdown("### GitHub Image Files Status")
        img_status = []
        for item in REQUIRED_IMAGE_ASSETS:
            found = find_image_file(item["key"])
            img_status.append({
                "Slot": item["key"],
                "Expected File": item["expected"],
                "Status": "FOUND" if found else "MISSING",
                "Matched Path": str(found.relative_to(BASE_DIR)) if found and is_confined_path(found, BASE_DIR) else "-",
            })
        st.dataframe(pd.DataFrame(img_status), use_container_width=True, hide_index=True)

        st.markdown('<div style="height:18px;"></div>', unsafe_allow_html=True)
        st.markdown("### System Audit Log")
        conn = db_connect()
        try:
            logs = [dict(r) for r in conn.execute("SELECT action, detail, actor_email, created_at FROM audit_logs ORDER BY created_at DESC LIMIT 300").fetchall()]
            backup_obj = {
                "exported_at": utc_now_iso(),
                "users": [dict(r) for r in conn.execute("SELECT id, name, email, phone, role, subscription_status, subscription_plan, paper_capital, created_at, last_login_at FROM users").fetchall()],
                "videos": [dict(r) for r in conn.execute("SELECT * FROM videos").fetchall()],
                "video_views": [dict(r) for r in conn.execute("SELECT * FROM video_views").fetchall()],
                "video_likes": [dict(r) for r in conn.execute("SELECT * FROM video_likes").fetchall()],
                "payments": [dict(r) for r in conn.execute("SELECT * FROM payments").fetchall()],
                "notifications": [dict(r) for r in conn.execute("SELECT * FROM notifications").fetchall()],
                "paper_trades": [dict(r) for r in conn.execute("SELECT * FROM paper_trades").fetchall()],
                "audit_logs": logs,
            }
        finally:
            conn.close()

        if logs:
            st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
        else:
            st.caption("No audit events yet.")

        dl1, dl2 = st.columns(2)
        with dl1:
            if logs:
                st.download_button(
                    "Download Audit Logs CSV",
                    data=rows_to_csv_bytes(logs),
                    file_name="niftydesk_audit_logs.csv",
                    mime="text/csv",
                    key="own_dl_audit_csv",
                    use_container_width=True,
                )
        with dl2:
            st.download_button(
                "Download Full JSON DB Backup",
                data=json.dumps(backup_obj, indent=2).encode("utf-8"),
                file_name="niftydesk_backup.json",
                mime="application/json",
                key="own_dl_json_backup",
                use_container_width=True,
            )


# ==============================================================================
# MAIN APP ENTRYPOINT
# ==============================================================================
def main() -> None:
    init_db()

    user_id = st.session_state.get("user_id")
    user = get_user_by_id(user_id) if user_id else None

    # Gate: ALWAYS show Login / Sign Up / Owner Sign In first when signed out
    if not user:
        st.session_state.pop("user_id", None)
        render_auth_gate()
        return

    inject_css(hide_sidebar=False)

    # Background live check for silent Allow / Deny notification (no refresh needed)
    check_live_updates(user["id"])

    # Sidebar Navigation
    with st.sidebar:
        st.markdown(
            clean_html(
                f"""
                <div style="padding:6px 2px 14px 2px;border-bottom:1px solid #1E2633;margin-bottom:14px;">
                    <div style="font-family:'Outfit',sans-serif;font-size:1.55rem;font-weight:700;color:#F3F5F8;line-height:1.1;">{html.escape(APP_NAME)}</div>
                    <div style="font-size:0.78rem;color:#D4A14A;font-weight:500;margin-top:2px;">{html.escape(OWNER_NAME)} Trading Desk</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        badge_cls = "nd-badge-owner" if is_owner_user(user) else (
            "nd-badge-free" if user.get("subscription_status") == "active" else (
                "nd-badge-pending" if user.get("subscription_status") == "pending" else (
                    "nd-badge-denied" if user.get("subscription_status") == "denied" else "nd-badge-paid"
                )
            )
        )
        badge_txt = "OWNER" if is_owner_user(user) else str(user.get("subscription_status", "free")).upper()

        st.markdown(
            clean_html(
                f"""
                <div style="background:#11161F;border:1px solid #232B3A;border-radius:12px;padding:12px;margin-bottom:14px;">
                    <div style="font-weight:600;color:#F3F5F8;font-size:0.92rem;">{html.escape(user['name'])}</div>
                    <div style="font-size:0.76rem;color:#94A3B8;margin:2px 0 8px 0;word-break:break-all;">{html.escape(user['email'])}</div>
                    <span class="nd-badge {badge_cls}">{badge_txt}</span>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

        pages = ["Home", "Paper Simulator", "Video Library", "Subscribe & Verify"]
        if is_owner_user(user):
            pages.append("Owner Logs & DB")

        cur_page = st.session_state.get("nav_page", "Home")
        if cur_page not in pages:
            cur_page = "Home"

        selected_page = st.radio(
            "Navigation",
            options=pages,
            index=pages.index(cur_page),
            key="sidebar_nav_radio",
            label_visibility="collapsed",
        )
        if selected_page != cur_page:
            st.session_state["nav_page"] = selected_page
            safe_rerun("app")

        st.markdown('<hr class="nd-divider" />', unsafe_allow_html=True)

        conn = db_connect()
        try:
            unread_cnt = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                (user["id"],),
            ).fetchone()[0]
        finally:
            conn.close()
        if unread_cnt > 0:
            st.info(f"🔔 {unread_cnt} new alert(s)")
            if st.button("Mark Alerts Read", key="sidebar_mark_read", use_container_width=True):
                c = db_connect()
                try:
                    c.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["id"],))
                    c.commit()
                finally:
                    c.close()
                safe_rerun("app")

        if st.button("Log Out", key="sidebar_logout_btn", use_container_width=True):
            for k in ("user_id", "user_role", "active_video_id", "nav_page", "last_sub_status", "last_notif_id"):
                st.session_state.pop(k, None)
            safe_rerun("app")

    # Show latest unread notification banner at top
    conn = db_connect()
    try:
        latest_unread = conn.execute(
            "SELECT * FROM notifications WHERE user_id = ? AND is_read = 0 ORDER BY created_at DESC LIMIT 1",
            (user["id"],),
        ).fetchone()
    finally:
        conn.close()

    if latest_unread:
        st.markdown(
            clean_html(
                f"""
                <div class="nd-notif-bar">
                    <strong style="color:#D4A14A;">🔔 {html.escape(latest_unread['title'] or 'Alert')}</strong>
                    <div style="font-size:0.88rem;color:#E2E8F0;margin-top:3px;">{html.escape(latest_unread['message'] or '')}</div>
                </div>
                """
            ),
            unsafe_allow_html=True,
        )

    page = st.session_state.get("nav_page", "Home")
    if page == "Home":
        render_home_page(user)
    elif page == "Paper Simulator":
        render_paper_simulator(user)
    elif page == "Video Library":
        render_video_library(user)
    elif page == "Subscribe & Verify":
        render_subscribe_page(user)
    elif page == "Owner Logs & DB":
        render_owner_console(user)
    else:
        render_home_page(user)


if __name__ == "__main__":
    main()
