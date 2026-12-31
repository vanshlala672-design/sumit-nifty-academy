"""
Saxena Nifty Desk — Pure Streamlit Single-File Web App
Zero Flask, zero extra pip packages needed (only Python stdlib + streamlit).
Optional: upload your UPI QR screenshot as qr.jpg in the same folder as app.py.
"""

import hashlib
import hmac
import html
import json
import os
import random
import re
import secrets
import sqlite3
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

st.set_page_config(
    page_title="Saxena Nifty Desk — Trading Academy & Paper Simulator",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "nifty_trader.db"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def get_cfg(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.environ.get(key, default).strip()


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


OWNER_EMAIL = get_cfg("OWNER_EMAIL", "vanshlala672@gmail.comgmail.com").lower()
OWNER_NAME = "Sumit Saxena"
OWNER_WHATSAPP = get_cfg("OWNER_WHATSAPP", "9454590377")
OWNER_WHATSAPP_INTL = OWNER_WHATSAPP if OWNER_WHATSAPP.startswith("91") else f"91{OWNER_WHATSAPP}"
OWNER_UPI_ID = get_cfg("OWNER_UPI_ID", "sumitsaxena1450@okicici")
APP_URL = get_cfg("APP_URL", "https://sumit-nifty.streamlit.app/").rstrip("/")
WA_TOKEN = get_cfg("WHATSAPP_TOKEN", "")
WA_PHONE_ID = get_cfg("WHATSAPP_PHONE_ID", "")

PLANS = {
    "monthly": {"id": "monthly", "name": "Monthly Pro", "amount": 999, "days": 30, "desc": "Active intraday learners"},
    "quarterly": {"id": "quarterly", "name": "Quarterly Pro", "amount": 2499, "days": 90, "desc": "Save Rs. 498 over 3 months"},
    "annual": {"id": "annual", "name": "Annual Mentorship", "amount": 7999, "days": 365, "desc": "Full year + all future uploads"},
}

INSTRUMENTS = {
    "NIFTY50-SPOT": {"label": "Nifty 50 Index", "type": "INDEX", "lot": 25, "price": 24685.50, "vol": 9.5},
    "NIFTY-FUT": {"label": "Nifty Futures", "type": "FUT", "lot": 25, "price": 24742.00, "vol": 11.2},
    "NIFTY-24700-CE": {"label": "Nifty 24700 Call (CE)", "type": "CE", "lot": 75, "price": 184.40, "vol": 3.8},
    "NIFTY-24700-PE": {"label": "Nifty 24700 Put (PE)", "type": "PE", "lot": 75, "price": 162.80, "vol": 3.6},
    "NIFTY-24800-CE": {"label": "Nifty 24800 Call (CE)", "type": "CE", "lot": 75, "price": 126.20, "vol": 2.9},
    "NIFTY-24600-PE": {"label": "Nifty 24600 Put (PE)", "type": "PE", "lot": 75, "price": 118.60, "vol": 2.7},
}

CSS = (
    "<style>"
    "@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Outfit:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600&display=swap');"
    ".stApp{background:#090B0E;color:#F2F4F7;font-family:'Plus Jakarta Sans',sans-serif;}"
    "section[data-testid='stSidebar']{background:#0C0F14;border-right:1px solid rgba(255,255,255,0.08);}"
    "h1,h2,h3,h4{font-family:'Outfit',sans-serif!important;color:#F8FAFC!important;}"
    "div[data-testid='stMetric']{background:#10141B;border:1px solid rgba(255,255,255,0.09);border-radius:12px;padding:14px 16px;}"
    "div[data-testid='stMetricValue']{font-family:'IBM Plex Mono',monospace!important;font-variant-numeric:tabular-nums;color:#F8FAFC!important;}"
    ".snd-card{background:#10141B;border:1px solid rgba(255,255,255,0.09);border-radius:14px;padding:18px;margin-bottom:12px;}"
    ".snd-hero{background:linear-gradient(135deg,#0D151D 0%,#0A0F14 55%,#0B1914 100%);border:1px solid rgba(16,185,129,0.22);border-radius:16px;padding:26px;margin-bottom:18px;}"
    ".snd-upi{background:#090B0E;border:1px solid rgba(212,168,83,0.35);border-radius:10px;padding:12px 14px;font-family:'IBM Plex Mono',monospace;color:#F4D99B;text-align:center;font-size:15px;margin:10px 0;}"
    ".snd-free{color:#34D399;font-weight:600;font-size:12px;}"
    ".snd-paid{color:#D4A853;font-weight:600;font-size:12px;}"
    ".snd-btn{display:inline-block;padding:10px 18px;border-radius:8px;background:#10B981;color:#04120C!important;font-weight:600;text-decoration:none!important;font-size:14px;margin-top:6px;}"
    ".snd-btn-sec{display:inline-block;padding:10px 18px;border-radius:8px;border:1px solid rgba(255,255,255,0.2);color:#F8FAFC!important;font-weight:500;text-decoration:none!important;font-size:14px;margin-bottom:12px;}"
    ".stButton>button{border-radius:8px!important;font-weight:600!important;}"
    "</style>"
)
st.markdown(CSS, unsafe_allow_html=True)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected_hex = stored.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL DEFAULT '',
            experience TEXT NOT NULL DEFAULT 'beginner',
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'trader',
            subscription_status TEXT NOT NULL DEFAULT 'none',
            active_plan_name TEXT NOT NULL DEFAULT '',
            subscription_expires_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'info',
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS paper_portfolios (
            user_id INTEGER PRIMARY KEY,
            cash_balance REAL NOT NULL DEFAULT 1000000.0,
            realized_pnl REAL NOT NULL DEFAULT 0.0,
            total_trades INTEGER NOT NULL DEFAULT 0,
            winning_trades INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS paper_positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            lots INTEGER NOT NULL,
            lot_size INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            avg_price REAL NOT NULL,
            UNIQUE(user_id, symbol),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS paper_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            lots INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            pnl REAL NOT NULL DEFAULT 0.0,
            executed_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS subscription_requests (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            user_name TEXT NOT NULL,
            user_email TEXT NOT NULL,
            user_phone TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            plan_name TEXT NOT NULL,
            amount_inr INTEGER NOT NULL,
            utr TEXT NOT NULL,
            approval_token TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            admin_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            tier TEXT NOT NULL CHECK (tier IN ('free', 'paid')),
            category TEXT NOT NULL DEFAULT 'Strategy',
            duration TEXT NOT NULL DEFAULT '12:00',
            video_url TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'url',
            views_count INTEGER NOT NULL DEFAULT 0,
            likes_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS video_views (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            viewed_at TEXT NOT NULL,
            FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS video_likes (
            video_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            liked_at TEXT NOT NULL,
            PRIMARY KEY (video_id, user_id),
            FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )

    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    if conn.execute("SELECT COUNT(*) AS c FROM videos").fetchone()["c"] == 0:
        conn.executemany(
            "INSERT INTO videos (title, description, tier, category, duration, video_url, source_type, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("01. Nifty 50 Opening Range & Structure", "Free foundation guide on reading the first 15-minute Nifty range.", "free", "Foundations", "14:20", "https://www.youtube.com/watch?v=p7HKvqRI_Bo", "url", now),
                ("02. Capital Protection & Lot Sizing Rules", "Risk-per-trade discipline and stop-loss planning for Nifty beginners.", "free", "Risk Control", "11:45", "https://www.youtube.com/watch?v=h8M5f6G2Q_o", "url", now),
                ("03. Expiry Day Gamma & OI Shift Blueprint", "Paid deep-dive into option chain unwinding and directional Nifty expiry setups.", "paid", "Options Strategy", "26:10", "https://www.youtube.com/watch?v=p7HKvqRI_Bo", "url", now),
                ("04. 5-Minute Nifty Pullback Scalping System", "Paid execution checklist covering VWAP pullbacks and trailing stops.", "paid", "Intraday Scalping", "21:35", "https://www.youtube.com/watch?v=h8M5f6G2Q_o", "url", now),
            ],
        )

    env_pw = get_cfg("OWNER_PASSWORD", "")
    if env_pw and not conn.execute("SELECT id FROM users WHERE email = ?", (OWNER_EMAIL,)).fetchone():
        cur = conn.execute(
            "INSERT INTO users (full_name, email, phone, experience, password_hash, role, subscription_status, active_plan_name, created_at) VALUES (?, ?, ?, 'advanced', ?, 'owner', 'active', 'Owner Access', ?)",
            (OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP, hash_password(env_pw), now),
        )
        conn.execute("INSERT OR IGNORE INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (cur.lastrowid, now))

    conn.commit()
    conn.close()


init_db()


def get_owner_exists() -> bool:
    conn = get_db()
    row = conn.execute("SELECT id FROM users WHERE role = 'owner' LIMIT 1").fetchone()
    conn.close()
    return row is not None


def fetch_user(user_id):
    if not user_id:
        return None
    conn = get_db()
    row = conn.execute(
        "SELECT id, full_name, email, phone, experience, role, subscription_status, active_plan_name, subscription_expires_at, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def apply_subscription_decision(req_id: str, decision: str):
    is_allow = decision == "allow"
    conn = get_db()
    row = conn.execute("SELECT * FROM subscription_requests WHERE id = ?", (req_id,)).fetchone()
    if not row:
        conn.close()
        return False, "Subscription request not found."
    plan = PLANS.get(row["plan_id"], PLANS["monthly"])
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    expires = (datetime.utcnow() + timedelta(days=plan["days"])).strftime("%Y-%m-%d") if is_allow else ""
    status_val = "allowed" if is_allow else "denied"
    user_status = "active" if is_allow else "denied"
    title = "Subscription Allowed" if is_allow else "Subscription Denied"
    msg = (
        f"Sumit Saxena approved your {plan['name']} payment (Rs.{row['amount_inr']}). Paid videos are now unlocked!"
        if is_allow
        else f"Request {req_id} (UTR {row['utr']}) was denied. Please check UTR and message WhatsApp {OWNER_WHATSAPP}."
    )
    conn.execute("UPDATE subscription_requests SET status=?, admin_note=?, updated_at=? WHERE id=?", (status_val, msg, now, req_id))
    conn.execute("UPDATE users SET subscription_status=?, active_plan_name=?, subscription_expires_at=? WHERE id=?", (user_status, plan["name"] if is_allow else "", expires, row["user_id"]))
    conn.execute("INSERT INTO notifications (user_id, title, message, kind, is_read, created_at) VALUES (?, ?, ?, ?, 0, ?)", (row["user_id"], title, msg, "allow" if is_allow else "deny", now))
    conn.commit()
    conn.close()
    return True, f"{row['user_name']} ({row['plan_name']}) marked {status_val.upper()}."


def send_whatsapp_cloud_api(req_row: dict) -> bool:
    if not WA_TOKEN or not WA_PHONE_ID:
        return False
    allow_url = f"{https://sumit-nifty.streamlit.app/}/?review={urllib.parse.quote(req_row['id'])}&decision=allow&token={urllib.parse.quote(req_row['approval_token'])}"
    deny_url = f"{https://sumit-nifty.streamlit.app/}/?review={urllib.parse.quote(req_row['id'])}&decision=deny&token={urllib.parse.quote(req_row['approval_token'])}"
    body = (
        f"New Subscription Payment Request\nName: {req_row['user_name']}\nEmail: {req_row['user_email']}\n"
        f"Phone: {req_row['user_phone']}\nPlan: {req_row['plan_name']} (Rs.{req_row['amount_inr']})\n"
        f"UTR: {req_row['utr']}\nRequest ID: {req_row['id']}\n\nAllow: {allow_url}\nDeny: {deny_url}"
    )[:1000]
    payload = {
        "messaging_product": "whatsapp",
        "to": OWNER_WHATSAPP_INTL,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": f"allow:{req_row['id']}", "title": "Allow Access"}},
                    {"type": "reply", "reply": {"id": f"deny:{req_row['id']}", "title": "Deny Request"}},
                ]
            },
        },
    }
    try:
        req = urllib.request.Request(
            f"https://graph.facebook.com/v20.0/{urllib.parse.quote(WA_PHONE_ID)}/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {WA_TOKEN}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def build_svg_chart(values, is_up: bool) -> str:
    color = "#10B981" if is_up else "#EF4444"
    fill = "rgba(16,185,129,0.18)" if is_up else "rgba(239,68,68,0.18)"
    mn, mx = min(values), max(values)
    span = (mx - mn) or 1.0
    w, h = 760, 230
    n = max(1, len(values) - 1)
    pts = [f"{12 + (i / n) * (w - 24):.1f},{18 + (1 - (v - mn) / span) * (h - 36):.1f}" for i, v in enumerate(values)]
    poly = " ".join(pts)
    area = f"12,{h-12} {poly} {w-12},{h-12}"
    return (
        f'<svg viewBox="0 0 {w} {h}" style="width:100%;height:230px;background:#090B0E;'
        f'border:1px solid rgba(255,255,255,0.09);border-radius:12px;">'
        f'<line x1="12" y1="60" x2="{w-12}" y2="60" stroke="rgba(255,255,255,0.05)" />'
        f'<line x1="12" y1="115" x2="{w-12}" y2="115" stroke="rgba(255,255,255,0.05)" />'
        f'<line x1="12" y1="170" x2="{w-12}" y2="170" stroke="rgba(255,255,255,0.05)" />'
        f'<polygon points="{area}" fill="{fill}" />'
        f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2.6" stroke-linejoin="round" />'
        f'</svg>'
    )


def find_qr_image():
    for candidate in (BASE_DIR / "qr.jpg", BASE_DIR / "qr.png", BASE_DIR / "static" / "qr.jpg", BASE_DIR / "static" / "qr.png"):
        if candidate.exists():
            return candidate
    return None


def get_query_params_safe() -> dict:
    try:
        if hasattr(st, "query_params"):
            return {k: str(st.query_params[k]) for k in st.query_params}
    except Exception:
        pass
    return {}


def clear_query_params_safe() -> None:
    try:
        if hasattr(st, "query_params"):
            st.query_params.clear()
    except Exception:
        pass


if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "sim_prices" not in st.session_state:
    st.session_state.sim_prices = {k: v["price"] for k, v in INSTRUMENTS.items()}
if "sim_history" not in st.session_state:
    st.session_state.sim_history = {}
    for k, v in INSTRUMENTS.items():
        pts = [v["price"]]
        for _ in range(28):
            pts.append(round(max(10.0, pts[-1] + (random.random() - 0.48) * v["vol"] * 0.7), 2))
        st.session_state.sim_history[k] = pts
        st.session_state.sim_prices[k] = pts[-1]

qp = get_query_params_safe()
if "review" in qp and "decision" in qp and "token" in qp:
    rev_id = qp.get("review", "")
    rev_dec = qp.get("decision", "").lower()
    rev_tok = qp.get("token", "")
    if rev_dec in ("allow", "deny"):
        conn = get_db()
        r = conn.execute("SELECT approval_token FROM subscription_requests WHERE id=?", (rev_id,)).fetchone()
        conn.close()
        if r and hmac.compare_digest(str(r["approval_token"]), str(rev_tok)):
            ok, msg = apply_subscription_decision(rev_id, rev_dec)
            if ok:
                st.success(f"WhatsApp Owner Action Completed: {msg}")
        else:
            st.error("Invalid or expired approval link token.")
        clear_query_params_safe()

me = fetch_user(st.session_state.user_id)
is_owner = bool(me and me["role"] == "owner")
has_paid = bool(me and (is_owner or me["subscription_status"] == "active"))


def _poll_unread_notifications():
    uid = st.session_state.user_id
    if not uid:
        return
    conn = get_db()
    rows = conn.execute(
        "SELECT id, title, message, kind FROM notifications WHERE user_id = ? AND is_read = 0 ORDER BY id ASC",
        (uid,),
    ).fetchall()
    if not rows:
        conn.close()
        return
    ids = [r["id"] for r in rows]
    placeholders = ",".join(["?"] * len(ids))
    conn.execute(f"UPDATE notifications SET is_read = 1 WHERE id IN ({placeholders})", ids)
    conn.commit()
    conn.close()

    unlock_changed = False
    for r in rows:
        icon = "✅" if r["kind"] == "allow" else "❌" if r["kind"] == "deny" else "🔔"
        if hasattr(st, "toast"):
            st.toast(f"{r['title']}: {r['message']}", icon=icon)
        if r["kind"] == "allow":
            st.success(f"{r['title']} — {r['message']}")
            unlock_changed = True
        elif r["kind"] == "deny":
            st.error(f"{r['title']} — {r['message']}")
            unlock_changed = True
    if unlock_changed:
        st.rerun()


if me:
    if hasattr(st, "fragment"):
        @st.fragment(run_every=3)
        def _live_notif_poller():
            _poll_unread_notifications()
        _live_notif_poller()
    else:
        _poll_unread_notifications()


with st.sidebar:
    st.markdown("## Saxena Nifty Desk")
    st.caption(f"By {OWNER_NAME} · WhatsApp {OWNER_WHATSAPP}")
    st.divider()

    if me:
        st.markdown(f"**{me['full_name']}**")
        st.caption(me["email"])
        status_label = (
            "Owner Access"
            if is_owner
            else f"Active Pro ({me['active_plan_name']})"
            if me["subscription_status"] == "active"
            else "Pending Approval"
            if me["subscription_status"] == "pending"
            else "Denied"
            if me["subscription_status"] == "denied"
            else "Free Plan"
        )
        st.info(f"Status: {status_label}")

        conn = get_db()
        my_notifs = conn.execute("SELECT title, message FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 5", (me["id"],)).fetchall()
        conn.close()
        if my_notifs:
            with st.expander("Notifications History"):
                for nf in my_notifs:
                    st.markdown(f"**{esc(nf['title'])}**  \n{esc(nf['message'])}")

        if st.button("Sign Out", use_container_width=True):
            st.session_state.user_id = None
            st.rerun()
    else:
        if not get_owner_exists():
            with st.expander("First-Time Owner Setup", expanded=True):
                st.caption(f"Set password for owner account `{OWNER_EMAIL}` once.")
                with st.form("owner_setup_form"):
                    opw = st.text_input("Create Owner Password", type="password")
                    if st.form_submit_button("Activate Owner Account", use_container_width=True):
                        if len(opw) < 6:
                            st.error("Use at least 6 characters.")
                        else:
                            now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
                            conn = get_db()
                            cur = conn.execute(
                                "INSERT INTO users (full_name, email, phone, experience, password_hash, role, subscription_status, active_plan_name, created_at) VALUES (?, ?, ?, 'advanced', ?, 'owner', 'active', 'Owner Access', ?)",
                                (OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP, hash_password(opw), now),
                            )
                            conn.execute("INSERT OR IGNORE INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (cur.lastrowid, now))
                            conn.commit()
                            conn.close()
                            st.success("Owner account created! Log in below.")
                            st.rerun()

        auth_tab_login, auth_tab_signup = st.tabs(["Login", "Sign Up"])
        with auth_tab_login:
            with st.form("login_form"):
                l_email = st.text_input("Email", key="l_email")
                l_pass = st.text_input("Password", type="password", key="l_pass")
                if st.form_submit_button("Login", use_container_width=True):
                    conn = get_db()
                    row = conn.execute("SELECT * FROM users WHERE email = ?", (l_email.strip().lower(),)).fetchone()
                    conn.close()
                    if row and verify_password(l_pass, row["password_hash"]):
                        st.session_state.user_id = row["id"]
                        st.rerun()
                    else:
                        st.error("Invalid email or password.")

        with auth_tab_signup:
            with st.form("signup_form"):
                s_name = st.text_input("Full Name", key="s_name")
                s_email = st.text_input("Email", key="s_email")
                s_phone = st.text_input("WhatsApp Number", key="s_phone")
                s_exp = st.selectbox("Experience", ["beginner", "intermediate", "advanced"])
                s_pass = st.text_input("Password (6+ chars)", type="password", key="s_pass")
                if st.form_submit_button("Create Account", use_container_width=True):
                    em = s_email.strip().lower()
                    ph = re.sub(r"[^0-9+\-\s]", "", s_phone)[:20]
                    if not s_name.strip() or not em or "@" not in em or len(s_pass) < 6:
                        st.error("Enter name, valid email, and 6+ character password.")
                    else:
                        conn = get_db()
                        if conn.execute("SELECT id FROM users WHERE email = ?", (em,)).fetchone():
                            st.error("Email already exists. Use Login.")
                            conn.close()
                        else:
                            now = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
                            cur = conn.execute(
                                "INSERT INTO users (full_name, email, phone, experience, password_hash, role, subscription_status, created_at) VALUES (?, ?, ?, ?, ?, 'trader', 'none', ?)",
                                (s_name.strip()[:80], em, ph, s_exp, hash_password(s_pass), now),
                            )
                            uid = cur.lastrowid
                            conn.execute("INSERT INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (uid, now))
                            conn.commit()
                            conn.close()
                            st.session_state.user_id = uid
                            st.rerun()

    st.divider()
    st.markdown(f"**UPI ID:** `{OWNER_UPI_ID}`")
    st.markdown(f"**WhatsApp:** `{OWNER_WHATSAPP}`")

hero_html = (
    f'<div class="snd-hero">'
    f'<div style="color:#D4A853;font-size:12px;font-weight:600;margin-bottom:6px;">Curated by {esc(OWNER_NAME)} · Nifty 50 Trading Academy</div>'
    f'<h1 style="margin:0;font-size:2.1rem;line-height:1.15;">Master Nifty trading before risking real capital.</h1>'
    f'<p style="color:#94A3B8;margin:10px 0 0;max-width:740px;font-size:15px;">'
    f'Practice with Rs. 10,00,000 virtual margin, learn from Free and Paid video modules, and unlock pro lessons via UPI QR &amp; instant WhatsApp Allow/Deny approval.'
    f'</p></div>'
)
st.markdown(hero_html, unsafe_allow_html=True)

tab_labels = ["Paper Simulator", "Video Academy", "Pay Subscription"]
if is_owner:
    tab_labels.append("Owner Desk")
tabs = st.tabs(tab_labels)

with tabs[0]:
    col_h1, col_h2, col_h3 = st.columns([3, 1, 1])
    col_h1.subheader("Nifty 50 Paper Trading Simulator")
    if col_h2.button("Next Market Tick", use_container_width=True):
        for k, v in INSTRUMENTS.items():
            nxt = round(max(10.0, st.session_state.sim_prices[k] + (random.random() - 0.49) * v["vol"]), 2)
            st.session_state.sim_prices[k] = nxt
            st.session_state.sim_history[k] = (st.session_state.sim_history[k] + [nxt])[-36:]
        st.rerun()
    if col_h3.button("Reset Rs. 10L", use_container_width=True):
        if not me:
            st.warning("Login from the left sidebar to reset your account.")
        else:
            conn = get_db()
            conn.execute("DELETE FROM paper_positions WHERE user_id=?", (me["id"],))
            conn.execute("UPDATE paper_portfolios SET cash_balance=1000000, realized_pnl=0, total_trades=0, winning_trades=0, updated_at=? WHERE user_id=?", (datetime.utcnow().strftime("%Y-%m-%d %H:%M"), me["id"]))
            conn.commit()
            conn.close()
            st.rerun()

    port = {"cash_balance": 1000000.0, "realized_pnl": 0.0, "total_trades": 0, "winning_trades": 0}
    positions, orders = [], []
    if me:
        conn = get_db()
        conn.execute("INSERT OR IGNORE INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (me["id"], datetime.utcnow().strftime("%Y-%m-%d %H:%M")))
        conn.commit()
        port = dict(conn.execute("SELECT * FROM paper_portfolios WHERE user_id=?", (me["id"],)).fetchone())
        positions = [dict(r) for r in conn.execute("SELECT * FROM paper_positions WHERE user_id=?", (me["id"],)).fetchall()]
        orders = [dict(r) for r in conn.execute("SELECT symbol, side, lots, quantity, price, pnl, executed_at FROM paper_orders WHERE user_id=? ORDER BY id DESC LIMIT 25", (me["id"],)).fetchall()]
        conn.close()

    unrealized = sum(
        ((st.session_state.sim_prices.get(p["symbol"], p["avg_price"]) - p["avg_price"]) if p["side"] == "LONG" else (p["avg_price"] - st.session_state.sim_prices.get(p["symbol"], p["avg_price"]))) * p["quantity"]
        for p in positions
    )
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Virtual Cash", f"Rs. {port['cash_balance']:,.2f}")
    k2.metric("Unrealized MTM P&L", f"Rs. {unrealized:,.2f}")
    k3.metric("Realized P&L", f"Rs. {port['realized_pnl']:,.2f}")
    k4.metric("Total Trades", str(port["total_trades"]))

    c_chart, c_ticket = st.columns([2, 1])
    with c_chart:
        sym = st.selectbox("Select Nifty Contract", list(INSTRUMENTS.keys()), format_func=lambda k: f"{INSTRUMENTS[k]['label']} ({k})")
        inst = INSTRUMENTS[sym]
        hist_vals = st.session_state.sim_history[sym]
        ltp = st.session_state.sim_prices[sym]
        delta = ltp - hist_vals[0]
        is_up = delta >= 0
        pct = (delta / hist_vals[0] * 100) if hist_vals[0] else 0.0
        st.markdown(
            f'<div style="display:flex;align-items:baseline;gap:14px;margin:4px 0 8px;">'
            f'<span style="font-family:IBM Plex Mono,monospace;font-size:28px;font-weight:600;">{ltp:,.2f}</span>'
            f'<span style="font-family:IBM Plex Mono,monospace;color:{"#10B981" if is_up else "#EF4444"};font-size:14px;">'
            f'{"+" if is_up else ""}{delta:.2f} ({"+" if is_up else ""}{pct:.2f}%)</span></div>',
            unsafe_allow_html=True,
        )
        st.markdown(build_svg_chart(hist_vals, is_up), unsafe_allow_html=True)

    with c_ticket:
        st.markdown("#### Place Market Order")
        side = st.radio("Direction", ["BUY", "SELL"], horizontal=True)
        lots = st.number_input(f"Lots (1 lot = {inst['lot']} qty)", min_value=1, max_value=100, value=1)
        qty = int(lots) * inst["lot"]
        est_val = qty * ltp
        st.caption(f"Quantity: **{qty}** · Est. Margin: **Rs. {est_val:,.2f}**")
        if st.button(f"{side} {int(lots)} Lot(s) Now", type="primary", use_container_width=True):
            if not me:
                st.warning("Login or Sign Up from the left sidebar first.")
            else:
                conn = get_db()
                pos = conn.execute("SELECT * FROM paper_positions WHERE user_id=? AND symbol=?", (me["id"], sym)).fetchone()
                cash, realized, wins, pnl, ok = port["cash_balance"], port["realized_pnl"], port["winning_trades"], 0.0, True
                if side == "BUY":
                    if not pos:
                        if est_val > cash: ok = False
                        else:
                            cash -= est_val
                            conn.execute("INSERT INTO paper_positions (user_id,symbol,side,lots,lot_size,quantity,avg_price) VALUES (?,?,'LONG',?,?,?,?)", (me["id"], sym, int(lots), inst["lot"], qty, ltp))
                    elif pos["side"] == "LONG":
                        if est_val > cash: ok = False
                        else:
                            nq = pos["quantity"] + qty; avg = round((pos["avg_price"] * pos["quantity"] + est_val) / nq, 2); cash -= est_val
                            conn.execute("UPDATE paper_positions SET lots=?,quantity=?,avg_price=? WHERE id=?", (pos["lots"] + int(lots), nq, avg, pos["id"]))
                    else:
                        cq = min(qty, pos["quantity"]); pnl = round((pos["avg_price"] - ltp) * cq, 2); realized += pnl; cash += pos["avg_price"] * cq + pnl
                        if pnl > 0: wins += 1
                        rem = pos["quantity"] - cq
                        if rem <= 0: conn.execute("DELETE FROM paper_positions WHERE id=?", (pos["id"],))
                        else: conn.execute("UPDATE paper_positions SET lots=?,quantity=? WHERE id=?", (max(1, rem // inst["lot"]), rem, pos["id"]))
                else:
                    if not pos:
                        if est_val > cash: ok = False
                        else:
                            cash -= est_val
                            conn.execute("INSERT INTO paper_positions (user_id,symbol,side,lots,lot_size,quantity,avg_price) VALUES (?,?,'SHORT',?,?,?,?)", (me["id"], sym, int(lots), inst["lot"], qty, ltp))
                    elif pos["side"] == "SHORT":
                        if est_val > cash: ok = False
                        else:
                            nq = pos["quantity"] + qty; avg = round((pos["avg_price"] * pos["quantity"] + est_val) / nq, 2); cash -= est_val
                            conn.execute("UPDATE paper_positions SET lots=?,quantity=?,avg_price=? WHERE id=?", (pos["lots"] + int(lots), nq, avg, pos["id"]))
                    else:
                        cq = min(qty, pos["quantity"]); pnl = round((ltp - pos["avg_price"]) * cq, 2); realized += pnl; cash += pos["avg_price"] * cq + pnl
                        if pnl > 0: wins += 1
                        rem = pos["quantity"] - cq
                        if rem <= 0: conn.execute("DELETE FROM paper_positions WHERE id=?", (pos["id"],))
                        else: conn.execute("UPDATE paper_positions SET lots=?,quantity=? WHERE id=?", (max(1, rem // inst["lot"]), rem, pos["id"]))
                if not ok:
                    st.error("Insufficient virtual cash balance.")
                else:
                    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
                    conn.execute("UPDATE paper_portfolios SET cash_balance=?, realized_pnl=?, total_trades=total_trades+1, winning_trades=?, updated_at=? WHERE user_id=?", (max(0.0, round(cash, 2)), round(realized, 2), wins, now, me["id"]))
                    conn.execute("INSERT INTO paper_orders (user_id,symbol,side,lots,quantity,price,pnl,executed_at) VALUES (?,?,?,?,?,?,?,?)", (me["id"], sym, side, int(lots), qty, ltp, pnl, now))
                    conn.commit()
                    st.success(f"Executed {side} {int(lots)}L {sym} @ Rs. {ltp:.2f}")
                conn.close()
                st.rerun()

    st.markdown("#### Open Positions")
    if positions:
        for p in positions:
            cur_ltp = st.session_state.sim_prices.get(p["symbol"], p["avg_price"])
            mpnl = ((cur_ltp - p["avg_price"]) if p["side"] == "LONG" else (p["avg_price"] - cur_ltp)) * p["quantity"]
            pos_html = (
                f'<div class="snd-card" style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;padding:12px 16px;">'
                f'<span><strong>{esc(p["symbol"])}</strong> · {esc(p["side"])} · {p["quantity"]} qty ({p["lots"]}L)</span>'
                f'<span style="font-family:IBM Plex Mono,monospace;">Avg {p["avg_price"]:.2f} · LTP {cur_ltp:.2f} · '
                f'<strong style="color:{"#10B981" if mpnl>=0 else "#EF4444"}">{"+" if mpnl>=0 else ""}Rs. {mpnl:,.2f}</strong></span></div>'
            )
            st.markdown(pos_html, unsafe_allow_html=True)
    else:
        st.caption("No open positions yet.")
    if orders:
        with st.expander(f"Order History ({len(orders)} recent)"):
            st.dataframe(orders, use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader("Trading Video Academy")
    filt = st.radio("Filter Vault", ["All", "Free of Cost", "Paid Subscription"], horizontal=True)
    conn = get_db()
    all_vids = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY id DESC").fetchall()]
    liked_set = {r["video_id"] for r in conn.execute("SELECT video_id FROM video_likes WHERE user_id=?", (me["id"],)).fetchall()} if me else set()
    conn.close()

    shown = [v for v in all_vids if filt == "All" or (filt == "Free of Cost" and v["tier"] == "free") or (filt == "Paid Subscription" and v["tier"] == "paid")]
    if not shown:
        st.info("No videos available in this section.")
    else:
        cols = st.columns(2)
        for idx, v in enumerate(shown):
            locked = v["tier"] == "paid" and not has_paid
            liked = v["id"] in liked_set
            with cols[idx % 2]:
                card_html = (
                    f'<div class="snd-card">'
                    f'<span class="{"snd-free" if v["tier"]=="free" else "snd-paid"}">{"FREE OF COST" if v["tier"]=="free" else "PAID SUBSCRIPTION"}</span>'
                    f'<span style="color:#64748B;font-size:12px;"> · {esc(v["category"])} · {esc(v["duration"])} · {v["views_count"]} views · {v["likes_count"]} likes</span>'
                    f'<h4 style="margin:8px 0 6px;">{esc(v["title"])}</h4>'
                    f'<p style="color:#94A3B8;font-size:13px;margin:0;">{esc(v["description"])}</p></div>'
                )
                st.markdown(card_html, unsafe_allow_html=True)
                b1, b2 = st.columns(2)
                if locked:
                    b1.warning("Locked — Subscribe to unlock")
                else:
                    if b1.button("Watch Lesson", key=f"watch_{v['id']}", use_container_width=True):
                        if me:
                            conn = get_db()
                            conn.execute("INSERT INTO video_views (video_id, user_id, viewed_at) VALUES (?, ?, ?)", (v["id"], me["id"], datetime.utcnow().strftime("%Y-%m-%d %H:%M")))
                            conn.execute("UPDATE videos SET views_count = views_count + 1 WHERE id=?", (v["id"],))
                            conn.commit(); conn.close()
                        st.session_state.playing_video_id = v["id"]
                        st.rerun()
                if b2.button(f"{'♥ Liked' if liked else '♡ Like'} ({v['likes_count']})", key=f"like_{v['id']}", use_container_width=True):
                    if not me:
                        st.warning("Login first to like videos.")
                    else:
                        conn = get_db()
                        if liked:
                            conn.execute("DELETE FROM video_likes WHERE video_id=? AND user_id=?", (v["id"], me["id"]))
                            conn.execute("UPDATE videos SET likes_count = MAX(0, likes_count - 1) WHERE id=?", (v["id"],))
                        else:
                            conn.execute("INSERT INTO video_likes (video_id, user_id, liked_at) VALUES (?, ?, ?)", (v["id"], me["id"], datetime.utcnow().strftime("%Y-%m-%d %H:%M")))
                            conn.execute("UPDATE videos SET likes_count = likes_count + 1 WHERE id=?", (v["id"],))
                        conn.commit(); conn.close(); st.rerun()

    playing_id = st.session_state.get("playing_video_id")
    if playing_id:
        pv = next((x for x in all_vids if x["id"] == playing_id), None)
        if pv and (pv["tier"] == "free" or has_paid):
            st.divider()
            pc1, pc2 = st.columns([5, 1])
            pc1.markdown(f"### Now Playing: {pv['title']}")
            if pc2.button("Close Player"):
                st.session_state.playing_video_id = None
                st.rerun()
            st.video(str(pv["video_url"]))

with tabs[2]:
    st.subheader("Pay Subscription & Instant WhatsApp Verification")
    p_col1, p_col2 = st.columns([1, 1.35])
    with p_col1:
        st.markdown(f"### {OWNER_NAME}")
        qr_path = find_qr_image()
        if qr_path:
            st.image(str(qr_path), caption=f"UPI ID: {OWNER_UPI_ID}", width=270)
        else:
            st.info("Add your QR screenshot as `qr.jpg` in your GitHub repo root to display it right here.")
        st.markdown(f'<div class="snd-upi">UPI ID: {esc(OWNER_UPI_ID)}</div>', unsafe_allow_html=True)

    with p_col2:
        plan_key = st.selectbox("Choose Plan", list(PLANS.keys()), format_func=lambda k: f"{PLANS[k]['name']} — Rs. {PLANS[k]['amount']} ({PLANS[k]['desc']})")
        sel_plan = PLANS[plan_key]
        upi_params = urllib.parse.urlencode({"pa": OWNER_UPI_ID, "pn": OWNER_NAME, "am": sel_plan["amount"], "cu": "INR", "tn": f"Saxena Nifty {sel_plan['name']}"})
        st.markdown(f'<a class="snd-btn-sec" href="upi://pay?{upi_params}">Open Mobile UPI App (Rs. {sel_plan["amount"]})</a>', unsafe_allow_html=True)
        with st.form("pay_sub_form"):
            p_phone = st.text_input("Your WhatsApp / Mobile Number", value=(me["phone"] if me else ""))
            p_utr = st.text_input("UPI UTR / Reference Number (after paying)")
            if st.form_submit_button(f"Pay Subscription & Notify WhatsApp (Rs. {sel_plan['amount']})", type="primary", use_container_width=True):
                if not me:
                    st.error("Please Login or Sign Up from the left sidebar first.")
                else:
                    clean_phone = re.sub(r"[^0-9+\-\s]", "", p_phone)[:20]
                    clean_utr = re.sub(r"[^a-zA-Z0-9\-]", "", p_utr).upper()[:32]
                    if len(clean_phone) < 6 or len(clean_utr) < 4:
                        st.error("Enter a valid mobile number and UTR (4+ chars).")
                    else:
                        req_id, tok, now = f"sub_{secrets.token_hex(5)}", secrets.token_urlsafe(16), datetime.utcnow().strftime("%Y-%m-%d %H:%M")
                        conn = get_db()
                        conn.execute(
                            "INSERT INTO subscription_requests (id,user_id,user_name,user_email,user_phone,plan_id,plan_name,amount_inr,utr,approval_token,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'pending',?,?)",
                            (req_id, me["id"], me["full_name"], me["email"], clean_phone, sel_plan["id"], sel_plan["name"], sel_plan["amount"], clean_utr, tok, now, now),
                        )
                        if me["subscription_status"] != "active":
                            conn.execute("UPDATE users SET subscription_status='pending', phone=? WHERE id=?", (clean_phone, me["id"]))
                        conn.execute("INSERT INTO notifications (user_id,title,message,kind,is_read,created_at) VALUES (?,?,?,'info',1,?)", (me["id"], "Payment Submitted", f"{sel_plan['name']} (Rs.{sel_plan['amount']}) · UTR {clean_utr} sent for owner review.", now))
                        conn.commit()
                        req_row = dict(conn.execute("SELECT * FROM subscription_requests WHERE id=?", (req_id,)).fetchone())
                        conn.close()
                        send_whatsapp_cloud_api(req_row)
                        allow_url = f"{APP_URL}/?review={urllib.parse.quote(req_id)}&decision=allow&token={urllib.parse.quote(tok)}"
                        deny_url = f"{APP_URL}/?review={urllib.parse.quote(req_id)}&decision=deny&token={urllib.parse.quote(tok)}"
                        wa_text = (
                            f"*NEW SUBSCRIPTION PAYMENT REQUEST*\nSaxena Nifty Desk\n\n"
                            f"Trader Name: {me['full_name']}\nEmail: {me['email']}\nMobile: {clean_phone}\n"
                            f"Plan: {sel_plan['name']} (Rs. {sel_plan['amount']})\nUPI ID: {OWNER_UPI_ID}\n"
                            f"UTR / Txn ID: {clean_utr}\nRequest ID: {req_id}\n\n"
                            f"ALLOW ACCESS:\n{allow_url}\n\nDENY REQUEST:\n{deny_url}"
                        )
                        wa_href = f"https://wa.me/{OWNER_WHATSAPP_INTL}?text={urllib.parse.quote(wa_text)}"
                        st.success("Request saved! Tap below to send structured details to Sumit Saxena on WhatsApp.")
                        st.markdown(f'<a class="snd-btn" href="{wa_href}" target="_blank">Send Structured Details to WhatsApp ({esc(OWNER_WHATSAPP)})</a>', unsafe_allow_html=True)

    if me:
        conn = get_db()
        my_reqs = [dict(r) for r in conn.execute("SELECT id, plan_name, amount_inr, utr, status, created_at FROM subscription_requests WHERE user_id=? ORDER BY created_at DESC", (me["id"],)).fetchall()]
        conn.close()
        if my_reqs:
            st.markdown("#### Your Subscription Requests")
            st.dataframe(my_reqs, use_container_width=True, hide_index=True)

if is_owner:
    with tabs[3]:
        st.subheader("Owner Desk — Sumit Saxena")
        conn = get_db()
        all_users = [dict(r) for r in conn.execute("SELECT id, full_name, email, phone, experience, role, subscription_status, active_plan_name, created_at FROM users ORDER BY id DESC").fetchall()]
        all_reqs = [dict(r) for r in conn.execute("SELECT * FROM subscription_requests ORDER BY created_at DESC").fetchall()]
        all_vids = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY id DESC").fetchall()]
        conn.close()

        om1, om2, om3, om4 = st.columns(4)
        om1.metric("Registered Traders", str(len(all_users)))
        om2.metric("Pending Approvals", str(sum(1 for r in all_reqs if r["status"] == "pending")))
        om3.metric("Active Subscribers", str(sum(1 for u in all_users if u["subscription_status"] == "active")))
        om4.metric("Total Views / Likes", f"{sum(v['views_count'] for v in all_vids)} / {sum(v['likes_count'] for v in all_vids)}")

        ot1, ot2, ot3, ot4 = st.tabs(["Approvals (Allow / Deny)", "Registered Traders", "Upload Videos", "Who Viewed / Liked"])
        with ot1:
            if not all_reqs:
                st.info("No payment requests yet.")
            for rq in all_reqs:
                c1, c2, c3 = st.columns([3.5, 1, 1])
                c1.markdown(f"**{rq['user_name']}** ({rq['user_email']}) · `{rq['user_phone']}`  \n{rq['plan_name']} (Rs. {rq['amount_inr']}) · UTR `{rq['utr']}` · Status: **{rq['status'].upper()}**")
                if c2.button("Allow", key=f"allow_{rq['id']}", disabled=(rq["status"] == "allowed"), use_container_width=True):
                    apply_subscription_decision(rq["id"], "allow"); st.rerun()
                if c3.button("Deny", key=f"deny_{rq['id']}", disabled=(rq["status"] == "denied"), use_container_width=True):
                    apply_subscription_decision(rq["id"], "deny"); st.rerun()
                st.divider()
        with ot2:
            st.dataframe(all_users, use_container_width=True, hide_index=True)
        with ot3:
            with st.form("upload_video_form"):
                vt = st.text_input("Video Title")
                v_c1, v_c2, v_c3 = st.columns(3)
                vtier = v_c1.selectbox("Access Part", ["free", "paid"])
                vcat = v_c2.text_input("Category", value="Options Strategy")
                vdur = v_c3.text_input("Duration", value="15:00")
                vurl = st.text_input("YouTube / Direct MP4 URL")
                vfile = st.file_uploader("Or Upload MP4 / WebM Video File", type=["mp4", "webm", "mov", "ogg"])
                vdesc = st.text_area("Description")
                if st.form_submit_button("Publish Video", type="primary"):
                    if not vt.strip() or (not vfile and not vurl.strip()):
                        st.error("Title and either video URL or uploaded file required.")
                    else:
                        final_url, src_type = vurl.strip(), "url"
                        if vfile is not None:
                            dest = UPLOAD_DIR / f"nifty_{secrets.token_hex(6)}{Path(vfile.name).suffix.lower() or '.mp4'}"
                            dest.write_bytes(vfile.getbuffer())
                            final_url, src_type = str(dest), "upload"
                        conn = get_db()
                        conn.execute("INSERT INTO videos (title,description,tier,category,duration,video_url,source_type,created_at) VALUES (?,?,?,?,?,?,?,?)", (vt.strip()[:120], vdesc.strip()[:1000], vtier, vcat.strip()[:50], vdur.strip()[:20], final_url, src_type, datetime.utcnow().strftime("%Y-%m-%d %H:%M")))
                        conn.commit(); conn.close(); st.rerun()
            for v in all_vids:
                vc1, vc2 = st.columns([5, 1])
                vc1.write(f"**{v['title']}** · {v['tier'].upper()} · {v['views_count']} views · {v['likes_count']} likes")
                if vc2.button("Delete", key=f"del_{v['id']}"):
                    conn = get_db(); conn.execute("DELETE FROM videos WHERE id=?", (v["id"],)); conn.commit(); conn.close(); st.rerun()
        with ot4:
            if all_vids:
                pick = st.selectbox("Inspect Video", all_vids, format_func=lambda v: f"{v['title']} ({v['views_count']} views / {v['likes_count']} likes)")
                conn = get_db()
                viewers = [dict(r) for r in conn.execute("SELECT u.full_name, u.email, u.phone, vv.viewed_at FROM video_views vv JOIN users u ON u.id = vv.user_id WHERE vv.video_id=? ORDER BY vv.id DESC LIMIT 200", (pick["id"],)).fetchall()]
                likers = [dict(r) for r in conn.execute("SELECT u.full_name, u.email, u.phone, vl.liked_at FROM video_likes vl JOIN users u ON u.id = vl.user_id WHERE vl.video_id=? ORDER BY vl.liked_at DESC LIMIT 200", (pick["id"],)).fetchall()]
                conn.close()
                ec1, ec2 = st.columns(2)
                with ec1:
                    st.markdown(f"#### Who Viewed ({len(viewers)})")
                    if viewers:
                        st.dataframe(viewers, use_container_width=True, hide_index=True)
                    else:
                        st.caption("No views yet.")
                with ec2:
                    st.markdown(f"#### Who Liked ({len(likers)})")
                    if likers:
                        st.dataframe(likers, use_container_width=True, hide_index=True)
                    else:
                        st.caption("No likes yet.")
