import hashlib
import hmac
import html
import io
import json
import os
import secrets
import sqlite3
import urllib.parse
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import qrcode
import streamlit as st

# ── Page Config & High-Craft Dark Institutional Styling ──────────────
st.set_page_config(
    page_title="NiftyDesk — Nifty 50 Trading Terminal",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

OWNER_NAME = "Sumit Saxena"
OWNER_UPI_ID = "sumitsaxena1450@okicici"
OWNER_WHATSAPP_DIGITS = "919454590377"
OWNER_WHATSAPP_DISPLAY = "+91 94545 90377"
OWNER_EMAIL = st.secrets.get("OWNER_EMAIL", "vanshlala672@gmail.com").strip().lower()
OWNER_PASSWORD_SECRET = st.secrets.get("111111", "").strip()
PUBLIC_https://sumit-nifty.streamlit.app/ = st.secrets.get("https://sumit-nifty.streamlit.app", "").strip().rstrip("/")

DB_PATH = "niftydesk.db"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

PLANS = {
    "monthly-pro": {"name": "Nifty Pro Monthly", "price": 999, "billing": "Per month"},
    "quarterly-desk": {"name": "Trader Desk Quarterly", "price": 2499, "billing": "3 months"},
    "annual-elite": {"name": "Mentorship Annual", "price": 7999, "billing": "12 months"},
}

st.markdown(
    """
    <style>
      .stApp { background-color: #0A0D12; color: #F1F5F9; }
      [data-testid="stSidebar"] { background-color: #11161F; border-right: 1px solid #232B3A; }
      div[data-testid="stMetric"] {
        background: #11161F;
        border: 1px solid #232B3A;
        padding: 14px 16px;
        border-radius: 10px;
      }
      .nd-card {
        background: #11161F;
        border: 1px solid #232B3A;
        border-radius: 12px;
        padding: 18px;
        margin-bottom: 14px;
      }
      .nd-gold { color: #D4A14A; font-weight: 600; }
      .nd-green { color: #4ADE80; font-weight: 600; }
      .nd-red { color: #F87171; font-weight: 600; }
      .nd-muted { color: #94A3B8; font-size: 0.85rem; }
      .stButton > button[kind="primary"] {
        background-color: #D4A14A;
        color: #0A0D12;
        font-weight: 600;
        border: none;
      }
      .stButton > button[kind="primary"]:hover { background-color: #E0B15E; color: #0A0D12; }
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
    # Seed starter lessons once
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
                "vid-free-02",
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
    conn.close()


init_db()


def log_audit(action: str, detail: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO audit_log (id,action,detail,created_at) VALUES (?,?,?,?)",
        (f"aud-{secrets.token_hex(6)}", action, detail, now_iso()),
    )
    conn.commit()
    conn.close()


def apply_subscription_decision(sub_id: str, decision: str, decided_by: str):
    conn = get_conn()
    sub = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()
    if not sub:
        conn.close()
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
        else f"{OWNER_NAME} could not verify your {sub['plan_name']} payment (UTR: {sub['utr']}). Please contact WhatsApp {OWNER_WHATSAPP_DISPLAY}."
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
    conn.close()
    return dict(sub)


def build_whatsapp_links(sub_row: dict):
    base = PUBLIC_https://sumit-nifty.streamlit.app/ or "https://your-app.streamlit.app"
    allow_url = f"{base}/?decision=allow&req_id={urllib.parse.quote(sub_row['id'])}&token={urllib.parse.quote(sub_row['action_token'])}"
    deny_url = f"{base}/?decision=deny&req_id={urllib.parse.quote(sub_row['id'])}&token={urllib.parse.quote(sub_row['action_token'])}"
    text = "\n".join(
        [
            "*NiftyDesk — Payment Verification Request*",
            "------------------------",
            f"Trader: {sub_row['user_name']}",
            f"Email: {sub_row['user_email']}",
            f"Phone: {sub_row['user_phone'] or 'N/A'}",
            f"Plan: {sub_row['plan_name']}",
            f"Amount: Rs {sub_row['amount']}",
            f"UPI ID: {OWNER_UPI_ID}",
            f"UTR / Ref: {sub_row['utr']}",
            f"Time: {sub_row['created_at'][:19]} UTC",
            "------------------------",
            f"ALLOW (Instant Unlock): {allow_url}",
            "",
            f"DENY (Notify Trader): {deny_url}",
        ]
    )
    wa_url = f"https://wa.me/{OWNER_WHATSAPP_DIGITS}?text={urllib.parse.quote(text)}"
    return wa_url, text, allow_url, deny_url


def make_upi_qr_bytes(amount: int, note: str) -> bytes:
    upi_uri = f"upi://pay?pa={urllib.parse.quote(OWNER_UPI_ID)}&pn={urllib.parse.quote(OWNER_NAME)}&am={amount}&cu=INR&tn={urllib.parse.quote(note)}"
    img = qrcode.make(upi_uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def get_owner_password_hash():
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = 'owner_password_hash'").fetchone()
    conn.close()
    return row["value"] if row else None


def get_paper_account(user_id: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM paper_accounts WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        ts = now_iso()
        conn.execute(
            "INSERT INTO paper_accounts (user_id,capital,positions_json,history_json,updated_at) VALUES (?,?,?,?,?)",
            (user_id, 1000000.0, "[]", "[]", ts),
        )
        conn.commit()
        conn.close()
        return {"capital": 1000000.0, "positions": [], "history": []}
    conn.close()
    return {
        "capital": float(row["capital"]),
        "positions": json.loads(row["positions_json"]),
        "history": json.loads(row["history_json"]),
    }


def save_paper_account(user_id: str, capital: float, positions: list, history: list):
    conn = get_conn()
    conn.execute(
        "UPDATE paper_accounts SET capital = ?, positions_json = ?, history_json = ?, updated_at = ? WHERE user_id = ?",
        (round(capital, 2), json.dumps(positions), json.dumps(history), now_iso(), user_id),
    )
    conn.commit()
    conn.close()


# ── Handle Direct One-Click Allow/Deny Links from WhatsApp ───────────
qp = st.query_params
if "decision" in qp and "req_id" in qp and "token" in qp:
    action_raw = qp.get("decision")
    req_id = qp.get("req_id")
    token = qp.get("token")
    if action_raw in ("allow", "deny"):
        conn = get_conn()
        sub = conn.execute("SELECT * FROM subscriptions WHERE id = ?", (req_id,)).fetchone()
        conn.close()
        if sub and hmac.compare_digest(sub["action_token"], token):
            decision = "allowed" if action_raw == "allow" else "denied"
            apply_subscription_decision(req_id, decision, f"WhatsApp ({OWNER_NAME})")
            st.query_params.clear()
            if decision == "allowed":
                st.success(f"Approved! {sub['user_name']}'s Paid videos are now unlocked live.")
            else:
                st.error(f"Denied! {sub['user_name']} has been notified live.")
            st.stop()
        else:
            st.error("Invalid or expired Allow/Deny token.")
            st.stop()


# ── Session Boot ─────────────────────────────────────────────────────
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "last_notif_id" not in st.session_state:
    st.session_state.last_notif_id = None
if "nifty_candles" not in st.session_state:
    import random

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
    row = conn.execute("SELECT * FROM users WHERE id = ?", (st.session_state.user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


# ── Auth Gate (Connected Login / Sign Up / Owner Access) ─────────────
current_user = fetch_current_user()
if not current_user:
    st.title("NiftyDesk")
    st.caption("Sumit Saxena Trading Academy · Paper Trading Simulator · Free & Paid Videos")
    tab_login, tab_signup, tab_owner = st.tabs(["Log In", "Sign Up", "Owner Setup / Login"])

    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log In", type="primary")
            if submitted:
                conn = get_conn()
                row = conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone()
                if row and verify_password(password, row["password_hash"]):
                    conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), row["id"]))
                    conn.commit()
                    conn.close()
                    st.session_state.user_id = row["id"]
                    log_audit("USER_LOGIN", f"{row['name']} ({row['email']}) logged in.")
                    st.rerun()
                else:
                    conn.close()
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
                    exists = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
                    if exists:
                        conn.close()
                        st.error("This email is already registered. Please log in.")
                    else:
                        uid = f"usr-{secrets.token_hex(6)}"
                        ts = now_iso()
                        conn.execute(
                            "INSERT INTO users (id,name,email,phone,role,password_hash,subscription_status,created_at,last_login_at) VALUES (?,?,?,?,?,?,?,?,?)",
                            (uid, name.strip(), clean_email, phone.strip(), "trader", hash_password(password), "free", ts, ts),
                        )
                        conn.commit()
                        conn.close()
                        st.session_state.user_id = uid
                        log_audit("USER_SIGNUP", f"New trader signed up: {name.strip()} ({clean_email}, {phone.strip()})")
                        st.rerun()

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
                        conn = get_conn()
                        conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('owner_password_hash', ?)", (pw_hash,))
                        ts = now_iso()
                        oid = f"usr-owner-{secrets.token_hex(4)}"
                        conn.execute(
                            "INSERT OR REPLACE INTO users (id,name,email,phone,role,password_hash,subscription_status,subscription_plan,created_at,last_login_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (oid, OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP_DISPLAY, "owner", pw_hash, "active", "Owner Access", ts, ts),
                        )
                        conn.commit()
                        conn.close()
                        st.session_state.user_id = oid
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
                        conn.close()
                        st.rerun()
                    else:
                        st.error("Incorrect owner credentials.")
    st.stop()


# ── Live Auto-Notification Watcher (Updates WITHOUT Manual Refresh) ──
@st.fragment(run_every=3)
def live_notification_watcher():
    u = fetch_current_user()
    if not u:
        return
    conn = get_conn()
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
            elif latest["kind"] == "denied":
                st.error(f"{latest['title']}: {latest['message']}")
                st.toast(latest["title"], icon="❌")
            elif latest["kind"] == "pending":
                st.info(f"{latest['title']}: {latest['message']}")
            st.session_state.last_notif_id = latest["id"]
            if latest["kind"] in ("allowed", "denied"):
                conn.close()
                st.rerun()
    conn.close()


live_notification_watcher()

# ── Sidebar Navigation ───────────────────────────────────────────────
st.sidebar.markdown(f"### NiftyDesk")
st.sidebar.caption(f"{current_user['name']} · {current_user['subscription_status'].upper()}")
nav_items = ["Paper Simulator", "Video Library", "Subscribe & Verify"]
if current_user["role"] == "owner":
    nav_items.append("Owner Logs & DB")
page = st.sidebar.radio("Navigate", nav_items)
if st.sidebar.button("Log Out"):
    st.session_state.user_id = None
    st.session_state.last_notif_id = None
    st.rerun()


# ── PAGE 1: Paper Trading Simulator ──────────────────────────────────
if page == "Paper Simulator":
    import random

    st.title("Nifty 50 Paper Trading Simulator")
    candles = st.session_state.nifty_candles
    if st.button("Simulate Next Market Tick"):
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

    def est_ltp(symbol: str, inst: str, strike: int):
        if inst == "FUT":
            return round(spot + 18.0, 2)
        intr = max(0.0, spot - strike) if inst == "CE" else max(0.0, strike - spot)
        tv = max(8.0, 115.0 * (0.5 ** (abs(spot - strike) / 180.0)))
        return round(intr + tv, 2)

    unrealized = sum(
        (est_ltp(p["symbol"], p["inst"], p.get("strike", atm)) - p["entry"])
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
        sym = f"NIFTY FUT" if inst == "FUT" else f"NIFTY {strike} {inst}"
        ltp = est_ltp(sym, inst, strike)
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

        if st.button("Reset Paper Capital (₹10L)"):
            save_paper_account(current_user["id"], 1000000.0, [], [])
            st.rerun()

    st.subheader("Open Positions")
    if not acct["positions"]:
        st.caption("No open positions. Place a Buy or Sell order above to practice.")
    else:
        for p in acct["positions"]:
            cur_ltp = est_ltp(p["symbol"], p["inst"], p.get("strike", atm))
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
                    {"symbol": p["symbol"], "side": p["side"], "qty": p["qty"], "entry": p["entry"], "exit": cur_ltp, "pnl": pnl, "closed_at": now_iso()},
                )
                save_paper_account(current_user["id"], acct["capital"], acct["positions"], acct["history"])
                st.rerun()

    if acct["history"]:
        st.subheader("Closed Trade History")
        st.dataframe(pd.DataFrame(acct["history"]), use_container_width=True)


# ── PAGE 2: Free & Paid Video Hub ────────────────────────────────────
elif page == "Video Library":
    st.title("Nifty Trading Video Hub")
    tier_filter = st.radio("Filter", ["All", "Free", "Paid Pro"], horizontal=True)
    is_unlocked = current_user["role"] == "owner" or current_user["subscription_status"] == "active"

    conn = get_conn()
    all_videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()]
    for v in all_videos:
        if tier_filter == "Free" and v["tier"] != "free":
            continue
        if tier_filter == "Paid Pro" and v["tier"] != "paid":
            continue
        views = conn.execute("SELECT COUNT(*) FROM video_views WHERE video_id = ?", (v["id"],)).fetchone()[0]
        likes = conn.execute("SELECT COUNT(*) FROM video_likes WHERE video_id = ?", (v["id"],)).fetchone()[0]
        liked = conn.execute(
            "SELECT 1 FROM video_likes WHERE video_id = ? AND user_id = ?",
            (v["id"], current_user["id"]),
        ).fetchone() is not None
        locked = v["tier"] == "paid" and not is_unlocked

        st.markdown(
            f"""<div class="nd-card">
              <div class="nd-muted">{html.escape('PAID PRO' if v['tier']=='paid' else 'FREE LESSON')} · {html.escape(v['category'])} · {html.escape(v['duration'])}</div>
              <h3 style="margin:6px 0 4px 0;">{html.escape(v['title'])}</h3>
              <p class="nd-muted" style="margin:0;">{html.escape(v['description'])}</p>
            </div>""",
            unsafe_allow_html=True,
        )
        c1, c2, c3 = st.columns([1.2, 1.2, 2.5])
        c1.write(f"Views: **{views}**")
        if c2.button(f"{'Unlike' if liked else 'Like'} ({likes})", key=f"lk-{v['id']}"):
            if liked:
                conn.execute("DELETE FROM video_likes WHERE video_id = ? AND user_id = ?", (v["id"], current_user["id"]))
            else:
                conn.execute(
                    "INSERT INTO video_likes (id,video_id,user_id,user_name,user_email,liked_at) VALUES (?,?,?,?,?,?)",
                    (f"lk-{secrets.token_hex(5)}", v["id"], current_user["id"], current_user["name"], current_user["email"], now_iso()),
                )
            conn.commit()
            st.rerun()

        if locked:
            c3.warning("Locked — Activate a Paid Subscription to watch.")
        else:
            if c3.button("Watch Lesson", key=f"wt-{v['id']}", type="primary"):
                conn.execute(
                    "INSERT INTO video_views (id,video_id,user_id,user_name,user_email,viewed_at) VALUES (?,?,?,?,?,?)",
                    (f"vw-{secrets.token_hex(5)}", v["id"], current_user["id"], current_user["name"], current_user["email"], now_iso()),
                )
                conn.commit()
                if v["file_path"] and os.path.exists(v["file_path"]):
                    st.video(v["file_path"])
                elif v["video_url"]:
                    st.video(v["video_url"])
                else:
                    st.info(f"Lesson brief opened: {v['description']} (Owner can attach an MP4 or YouTube URL anytime in Owner Logs.)")
    conn.close()


# ── PAGE 3: Subscription Payment + WhatsApp Allow/Deny ───────────────
elif page == "Subscribe & Verify":
    st.title("Unlock Paid Pro Videos")
    st.caption(f"Pay directly to {OWNER_NAME} · UPI ID: {OWNER_UPI_ID} · WhatsApp: {OWNER_WHATSAPP_DISPLAY}")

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
        st.link_button(f"Pay ₹{plan['price']} via UPI App", upi_url)

    with right:
        with st.form("verify_payment_form"):
            st.subheader("Verify Payment & Notify Owner")
            phone = st.text_input("Your WhatsApp / Phone Number", value=current_user["phone"])
            utr = st.text_input("UPI Transaction ID / UTR Number")
            note = st.text_input("Optional Note")
            submitted = st.form_submit_button("Verify Payment & Notify Owner", type="primary")
            if submitted:
                if len(utr.strip()) < 6:
                    st.error("Please enter a valid UTR / Transaction ID (min 6 characters).")
                else:
                    sub_id = f"sub-{secrets.token_hex(5)}"
                    token = secrets.token_hex(20)
                    ts = now_iso()
                    conn = get_conn()
                    conn.execute("UPDATE users SET phone = ? WHERE id = ?", (phone.strip(), current_user["id"]))
                    conn.execute(
                        "INSERT INTO subscriptions (id,user_id,user_name,user_email,user_phone,plan_id,plan_name,amount,utr,note,status,action_token,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (sub_id, current_user["id"], current_user["name"], current_user["email"], phone.strip(), plan_key, plan["name"], plan["price"], utr.strip(), note.strip(), "pending", token, ts, ts),
                    )
                    if current_user["subscription_status"] != "active":
                        conn.execute("UPDATE users SET subscription_status = 'pending' WHERE id = ?", (current_user["id"],))
                    conn.execute(
                        "INSERT INTO notifications (id,user_id,kind,title,message,is_read,created_at) VALUES (?,?,?,?,?,0,?)",
                        (f"ntf-{secrets.token_hex(5)}", current_user["id"], "pending", "Waiting for Approval", f"UTR {utr.strip()} sent to {OWNER_NAME}. This page updates automatically when Allowed or Denied.", ts),
                    )
                    conn.commit()
                    sub_row = dict(conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,)).fetchone())
                    conn.close()
                    wa_url, wa_msg, _, _ = build_whatsapp_links(sub_row)
                    st.session_state["last_wa_url"] = wa_url
                    st.session_state["last_wa_msg"] = wa_msg
                    log_audit("PAYMENT_SUBMITTED", f"{current_user['name']} submitted {plan['name']} UTR {utr.strip()}")
                    st.success("Sent to Owner Desk! Keep this page open for live Allow/Deny update.")

        if st.session_state.get("last_wa_url"):
            st.text_area("Structured WhatsApp Message Preview", st.session_state["last_wa_msg"], height=190)
            st.link_button(f"Send on WhatsApp ({OWNER_WHATSAPP_DISPLAY})", st.session_state["last_wa_url"], type="primary")


# ── PAGE 4: Owner-Only Database & Logs ───────────────────────────────
elif page == "Owner Logs & DB" and current_user["role"] == "owner":
    st.title("Owner Database & Verification Console")
    conn = get_conn()
    subs = [dict(r) for r in conn.execute("SELECT * FROM subscriptions ORDER BY created_at DESC").fetchall()]
    users = [dict(r) for r in conn.execute("SELECT id,name,email,phone,role,subscription_status,created_at,last_login_at FROM users ORDER BY created_at DESC").fetchall()]
    videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY created_at DESC").fetchall()]
    views_all = [dict(r) for r in conn.execute("SELECT * FROM video_views ORDER BY viewed_at DESC").fetchall()]
    likes_all = [dict(r) for r in conn.execute("SELECT * FROM video_likes ORDER BY liked_at DESC").fetchall()]
    audits = [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY created_at DESC LIMIT 100").fetchall()]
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
            wa_url, _, _, _ = build_whatsapp_links(s)
            c1, c2, c3, c4 = st.columns([2.6, 0.8, 0.8, 1])
            c1.write(f"**{s['user_name']}** ({s['user_email']} · {s['user_phone']}) — {s['plan_name']} ₹{s['amount']} · UTR `{s['utr']}` · **{s['status'].upper()}**")
            if c2.button("Allow", key=f"al-{s['id']}", disabled=s["status"] == "allowed"):
                apply_subscription_decision(s["id"], "allowed", f"Owner Console ({OWNER_NAME})")
                st.rerun()
            if c3.button("Deny", key=f"dn-{s['id']}", disabled=s["status"] == "denied"):
                apply_subscription_decision(s["id"], "denied", f"Owner Console ({OWNER_NAME})")
                st.rerun()
            c4.link_button("WhatsApp", wa_url)

    with t2:
        st.dataframe(pd.DataFrame(users), use_container_width=True)
        export_json = json.dumps({"users": users, "videos": videos, "views": views_all, "likes": likes_all, "audit": audits}, indent=2)
        st.download_button("Export Owner DB (JSON)", export_json, file_name="niftydesk-owner-db.json", mime="application/json")

    with t3:
        if videos:
            vid_choice = st.selectbox("Select Video", videos, format_func=lambda v: f"{v['title']} ({v['tier'].upper()})")
            v_views = [x for x in views_all if x["video_id"] == vid_choice["id"]]
            v_likes = [x for x in likes_all if x["video_id"] == vid_choice["id"]]
            col_v, col_l = st.columns(2)
            col_v.subheader(f"Who Viewed ({len(v_views)})")
            col_v.dataframe(pd.DataFrame(v_views)[["user_name", "user_email", "viewed_at"]] if v_views else pd.DataFrame(), use_container_width=True)
            col_l.subheader(f"Who Liked ({len(v_likes)})")
            col_l.dataframe(pd.DataFrame(v_likes)[["user_name", "user_email", "liked_at"]] if v_likes else pd.DataFrame(), use_container_width=True)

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
                saved_path = ""
                if vfile is not None:
                    ext = os.path.splitext(vfile.name)[1].lower()
                    fname = f"vid-{secrets.token_hex(6)}{ext}"
                    saved_path = os.path.join(UPLOAD_DIR, fname)
                    with open(saved_path, "wb") as f:
                        f.write(vfile.getbuffer())
                conn = get_conn()
                conn.execute(
                    "INSERT INTO videos (id,title,description,tier,category,duration,video_url,file_path,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (f"vid-{secrets.token_hex(5)}", vt.strip(), vd.strip(), vtier, vcat.strip(), vdur.strip(), vurl.strip(), saved_path, now_iso()),
                )
                conn.commit()
                conn.close()
                log_audit("VIDEO_UPLOADED", f"Published {vtier.upper()}: {vt.strip()}")
                st.success(f"Published '{vt.strip()}'!")
                st.rerun()

    with t5:
        st.dataframe(pd.DataFrame(audits), use_container_width=True)
