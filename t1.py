"""
Saxena Nifty Desk — Complete Single-File Python Web Application
==============================================================
Run locally:
  1. pip install flask werkzeug
  2. (Optional) Place Sumit Saxena's QR image at: static/qr.jpg
  3. (Optional) Set environment variables:
       export OWNER_EMAIL="Sheetalsriv03@gmail.com"
       export OWNER_PASSWORD="YourStrongOwnerPassword"
       export FLASK_SECRET_KEY="change-this-secret"
       export APP_URL="http://localhost:5000"
       # Optional native WhatsApp Business Cloud API buttons:
       export WHATSAPP_TOKEN="..."
       export WHATSAPP_PHONE_ID="..."
  4. python app.py
  5. Open http://localhost:5000

Features:
  - Connected Login & Sign Up saved in SQLite (visible only to Owner)
  - Nifty 50 Paper Trading Simulator (Rs.10L margin, lot sizes, live chart, positions, orders, P&L)
  - Video Upload & Two-Part Library (Free of Cost & Paid Subscription)
  - UPI Payment Details (Sumit Saxena | sumitsaxena1450@okicici | QR code | WhatsApp 9454590377)
  - Structured WhatsApp request with signed Allow / Deny links (+ optional Cloud API buttons)
  - Real-time SSE notifications WITHOUT refreshing the page when owner clicks Allow or Deny
  - Video views & likes counts (public) + exact WHO viewed / WHO liked list (STRICTLY Owner-only)
"""

import json
import os
import queue
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    render_template_string,
    request,
    send_from_directory,
    session,
    stream_with_context,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "nifty_trader.db"
UPLOAD_DIR = BASE_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)

OWNER_EMAIL = os.environ.get("OWNER_EMAIL", "Sheetalsriv03@gmail.com").strip().lower()
OWNER_NAME = "Sumit Saxena"
OWNER_WHATSAPP = os.environ.get("OWNER_WHATSAPP", "9454590377").strip()
OWNER_WHATSAPP_INTL = f"91{OWNER_WHATSAPP}" if not OWNER_WHATSAPP.startswith("91") else OWNER_WHATSAPP
OWNER_UPI_ID = os.environ.get("OWNER_UPI_ID", "sumitsaxena1450@okicici").strip()
APP_URL = os.environ.get("APP_URL", "http://localhost:5000").rstrip("/")
WA_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
WA_PHONE_ID = os.environ.get("WHATSAPP_PHONE_ID", "")

ALLOWED_EXTS = {"mp4", "webm", "mov", "ogg"}

PLANS = {
    "monthly": {"id": "monthly", "name": "Monthly Pro", "amount": 999, "days": 30},
    "quarterly": {"id": "quarterly", "name": "Quarterly Pro", "amount": 2499, "days": 90},
    "annual": {"id": "annual", "name": "Annual Mentorship", "amount": 7999, "days": 365},
}

INSTRUMENTS = {
    "NIFTY50-SPOT": {"label": "Nifty 50 Index", "type": "INDEX", "lot": 25, "price": 24685.50},
    "NIFTY-FUT": {"label": "Nifty Futures", "type": "FUT", "lot": 25, "price": 24742.00},
    "NIFTY-24700-CE": {"label": "Nifty 24700 CE", "type": "CE", "lot": 75, "price": 184.40},
    "NIFTY-24700-PE": {"label": "Nifty 24700 PE", "type": "PE", "lot": 75, "price": 162.80},
    "NIFTY-24800-CE": {"label": "Nifty 24800 CE", "type": "CE", "lot": 75, "price": 126.20},
    "NIFTY-24600-PE": {"label": "Nifty 24600 PE", "type": "PE", "lot": 75, "price": 118.60},
}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))
app.config["MAX_CONTENT_LENGTH"] = 120 * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# ---------------------------------------------------------------------------
# Real-time Server-Sent Events (SSE) Broker — zero page refresh notifications
# ---------------------------------------------------------------------------
_subscribers_lock = threading.Lock()
_user_queues: dict[int, list[queue.Queue]] = {}


def push_realtime(user_id: int, event_name: str, payload: dict) -> None:
    msg = f"event: {event_name}\ndata: {json.dumps(payload)}\n\n"
    with _subscribers_lock:
        queues = list(_user_queues.get(user_id, []))
    for q in queues:
        try:
            q.put_nowait(msg)
        except queue.Full:
            pass


# ---------------------------------------------------------------------------
# SQLite Database Setup
# ---------------------------------------------------------------------------
def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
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
            starting_balance REAL NOT NULL DEFAULT 1000000.0,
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
            source_type TEXT NOT NULL DEFAULT 'youtube',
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

    now = datetime.utcnow().isoformat()
    owner_row = conn.execute("SELECT id FROM users WHERE email = ?", (OWNER_EMAIL,)).fetchone()
    if not owner_row:
        env_pw = os.environ.get("OWNER_PASSWORD")
        generated = False
        if not env_pw:
            env_pw = secrets.token_urlsafe(12)
            generated = True
        cur = conn.execute(
            """
            INSERT INTO users (full_name, email, phone, experience, password_hash, role, subscription_status, active_plan_name, created_at)
            VALUES (?, ?, ?, 'advanced', ?, 'owner', 'active', 'Owner Access', ?)
            """,
            (OWNER_NAME, OWNER_EMAIL, OWNER_WHATSAPP, generate_password_hash(env_pw), now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)",
            (cur.lastrowid, now),
        )
        if generated:
            print(f"\n[SETUP] Owner account created: {OWNER_EMAIL}")
            print(f"[SETUP] Temporary Owner Password (set OWNER_PASSWORD env to customize): {env_pw}\n")

    vid_count = conn.execute("SELECT COUNT(*) AS c FROM videos").fetchone()["c"]
    if vid_count == 0:
        starter = [
            (
                "01. Nifty 50 Opening Range & Structure",
                "Free foundation guide on reading the first 15-minute Nifty range and avoiding false breakouts.",
                "free",
                "Foundations",
                "14:20",
                "https://www.youtube.com/watch?v=p7HKvqRI_Bo",
                "youtube",
                now,
            ),
            (
                "02. Capital Protection & Lot Sizing Rules",
                "Risk-per-trade discipline and stop-loss planning for Nifty beginners.",
                "free",
                "Risk Control",
                "11:45",
                "https://www.youtube.com/watch?v=h8M5f6G2Q_o",
                "youtube",
                now,
            ),
            (
                "03. Expiry Day Gamma & OI Shift Blueprint",
                "Paid deep-dive into option chain unwinding and directional Nifty expiry setups.",
                "paid",
                "Options Strategy",
                "26:10",
                "https://www.youtube.com/watch?v=p7HKvqRI_Bo",
                "youtube",
                now,
            ),
            (
                "04. 5-Minute Nifty Pullback Scalping System",
                "Paid execution checklist covering VWAP pullbacks and trailing stops.",
                "paid",
                "Intraday Scalping",
                "21:35",
                "https://www.youtube.com/watch?v=h8M5f6G2Q_o",
                "youtube",
                now,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO videos (title, description, tier, category, duration, video_url, source_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            starter,
        )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Helpers & Auth Decorators
# ---------------------------------------------------------------------------
def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute(
        """
        SELECT id, full_name, email, phone, experience, role,
               subscription_status, active_plan_name, subscription_expires_at, created_at
        FROM users WHERE id = ?
        """,
        (uid,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify({"error": "Login required"}), 401
        return fn(*args, **kwargs)
    return wrapper


def owner_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u or u["role"] != "owner":
            return jsonify({"error": "Owner access only"}), 403
        return fn(*args, **kwargs)
    return wrapper


def send_whatsapp_cloud_api(req_row: dict) -> bool:
    if not WA_TOKEN or not WA_PHONE_ID:
        return False
    allow_url = f"{APP_URL}/api/approval/{req_row['id']}/allow?token={urllib.parse.quote(req_row['approval_token'])}"
    deny_url = f"{APP_URL}/api/approval/{req_row['id']}/deny?token={urllib.parse.quote(req_row['approval_token'])}"
    body = (
        f"New Subscription Request\n"
        f"Name: {req_row['user_name']}\n"
        f"Email: {req_row['user_email']}\n"
        f"Phone: {req_row['user_phone']}\n"
        f"Plan: {req_row['plan_name']} (Rs.{req_row['amount_inr']})\n"
        f"UTR: {req_row['utr']}\n"
        f"ID: {req_row['id']}\n\n"
        f"Allow: {allow_url}\nDeny: {deny_url}"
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


def apply_subscription_decision(req_id: str, decision: str, note: str = "") -> tuple[bool, str]:
    is_allow = decision == "allow"
    conn = get_db()
    row = conn.execute("SELECT * FROM subscription_requests WHERE id = ?", (req_id,)).fetchone()
    if not row:
        conn.close()
        return False, "Subscription request not found."
    plan = PLANS.get(row["plan_id"], PLANS["monthly"])
    now = datetime.utcnow().isoformat()
    expires = (datetime.utcnow() + timedelta(days=plan["days"])).isoformat() if is_allow else ""
    status_val = "allowed" if is_allow else "denied"
    user_status = "active" if is_allow else "denied"
    msg = note or (
        f"Sumit Saxena approved your {plan['name']} (Rs.{row['amount_inr']}). Paid videos are now unlocked!"
        if is_allow
        else f"Request {req_id} (UTR {row['utr']}) was denied. Please verify payment on WhatsApp {OWNER_WHATSAPP}."
    )
    title = "Subscription Allowed" if is_allow else "Subscription Denied"

    conn.execute(
        "UPDATE subscription_requests SET status = ?, admin_note = ?, updated_at = ? WHERE id = ?",
        (status_val, msg[:240], now, req_id),
    )
    conn.execute(
        "UPDATE users SET subscription_status = ?, active_plan_name = ?, subscription_expires_at = ? WHERE id = ?",
        (user_status, plan["name"] if is_allow else "", expires, row["user_id"]),
    )
    cur = conn.execute(
        "INSERT INTO notifications (user_id, title, message, kind, created_at) VALUES (?, ?, ?, ?, ?)",
        (row["user_id"], title, msg[:400], "allow" if is_allow else "deny", now),
    )
    notif_id = cur.lastrowid
    conn.commit()
    conn.close()

    # Push instant zero-refresh update to the trader's open browser!
    push_realtime(
        row["user_id"],
        "notification",
        {
            "id": notif_id,
            "title": title,
            "message": msg,
            "kind": "allow" if is_allow else "deny",
            "subscription_status": user_status,
            "active_plan_name": plan["name"] if is_allow else "",
            "created_at": now,
        },
    )
    return True, f"{row['user_name']} -> {status_val.upper()}"


def youtube_embed_url(url: str) -> str:
    try:
        parsed = urllib.parse.urlparse(url)
        if "youtu.be" in parsed.netloc:
            vid = parsed.path.strip("/").split("/")[0]
            if re.match(r"^[a-zA-Z0-9_\-]{6,20}$", vid):
                return f"https://www.youtube.com/embed/{vid}"
        if "youtube.com" in parsed.netloc:
            qs = urllib.parse.parse_qs(parsed.query)
            vid = qs.get("v", [""])[0]
            if re.match(r"^[a-zA-Z0-9_\-]{6,20}$", vid):
                return f"https://www.youtube.com/embed/{vid}"
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Routes — Static & SSE Stream
# ---------------------------------------------------------------------------
@app.route("/uploads/<path:filename>")
def serve_upload(filename: str):
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/static/<path:filename>")
def serve_static(filename: str):
    return send_from_directory(STATIC_DIR, filename)


@app.route("/api/stream")
@login_required
def sse_stream():
    uid = current_user()["id"]
    q: queue.Queue = queue.Queue(maxsize=30)
    with _subscribers_lock:
        _user_queues.setdefault(uid, []).append(q)

    def event_gen():
        yield "event: connected\ndata: {}\n\n"
        try:
            while True:
                try:
                    msg = q.get(timeout=20)
                    yield msg
                except queue.Empty:
                    yield ": keep-alive\n\n"
        finally:
            with _subscribers_lock:
                lst = _user_queues.get(uid, [])
                if q in lst:
                    lst.remove(q)

    return Response(
        stream_with_context(event_gen()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Routes — Auth (Connected Login & Sign Up saved in SQLite)
# ---------------------------------------------------------------------------
@app.route("/api/me")
def api_me():
    return jsonify({"user": current_user(), "upi": OWNER_UPI_ID, "whatsapp": OWNER_WHATSAPP, "owner_name": OWNER_NAME})


@app.route("/api/signup", methods=["POST"])
def api_signup():
    data = request.get_json(silent=True) or {}
    full_name = str(data.get("full_name", "")).strip()[:80]
    email = str(data.get("email", "")).strip().lower()[:120]
    phone = re.sub(r"[^0-9+\-\s]", "", str(data.get("phone", "")))[:20]
    password = str(data.get("password", ""))
    experience = str(data.get("experience", "beginner"))
    if experience not in ("beginner", "intermediate", "advanced"):
        experience = "beginner"

    if not full_name or not email or len(password) < 6:
        return jsonify({"error": "Name, valid email, and password (6+ chars) are required."}), 400
    if email == OWNER_EMAIL:
        return jsonify({"error": "Owner email is reserved. Please use Login."}), 400

    conn = get_db()
    if conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
        conn.close()
        return jsonify({"error": "Email already registered. Switch to Login."}), 409

    now = datetime.utcnow().isoformat()
    cur = conn.execute(
        """
        INSERT INTO users (full_name, email, phone, experience, password_hash, role, subscription_status, created_at)
        VALUES (?, ?, ?, ?, ?, 'trader', 'none', ?)
        """,
        (full_name, email, phone, experience, generate_password_hash(password), now),
    )
    uid = cur.lastrowid
    conn.execute("INSERT INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (uid, now))
    conn.commit()
    conn.close()
    session["user_id"] = uid
    return jsonify({"user": current_user()})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    conn.close()
    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    session["user_id"] = row["id"]
    return jsonify({"user": current_user()})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/notifications")
@login_required
def api_notifications():
    u = current_user()
    conn = get_db()
    rows = conn.execute(
        "SELECT id, title, message, kind, is_read, created_at FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 25",
        (u["id"],),
    ).fetchall()
    conn.close()
    return jsonify({"items": [dict(r) for r in rows]})


# ---------------------------------------------------------------------------
# Routes — Paper Trading Simulator
# ---------------------------------------------------------------------------
@app.route("/api/paper/state")
@login_required
def api_paper_state():
    u = current_user()
    conn = get_db()
    now = datetime.utcnow().isoformat()
    conn.execute("INSERT OR IGNORE INTO paper_portfolios (user_id, updated_at) VALUES (?, ?)", (u["id"], now))
    conn.commit()
    port = dict(conn.execute("SELECT * FROM paper_portfolios WHERE user_id = ?", (u["id"],)).fetchone())
    positions = [dict(r) for r in conn.execute("SELECT * FROM paper_positions WHERE user_id = ?", (u["id"],)).fetchall()]
    orders = [dict(r) for r in conn.execute("SELECT * FROM paper_orders WHERE user_id = ? ORDER BY id DESC LIMIT 30", (u["id"],)).fetchall()]
    conn.close()
    return jsonify({"portfolio": port, "positions": positions, "orders": orders})


@app.route("/api/paper/order", methods=["POST"])
@login_required
def api_paper_order():
    u = current_user()
    data = request.get_json(silent=True) or {}
    symbol = str(data.get("symbol", "")).strip()
    side = str(data.get("side", "")).upper()
    lots = max(1, min(100, int(data.get("lots", 1))))
    price = float(data.get("price", 0))
    if symbol not in INSTRUMENTS or side not in ("BUY", "SELL") or price <= 0:
        return jsonify({"error": "Invalid order parameters."}), 400

    lot_size = INSTRUMENTS[symbol]["lot"]
    qty = lots * lot_size
    value = round(qty * price, 2)
    now = datetime.utcnow().isoformat()

    conn = get_db()
    port = dict(conn.execute("SELECT * FROM paper_portfolios WHERE user_id = ?", (u["id"],)).fetchone())
    pos = conn.execute("SELECT * FROM paper_positions WHERE user_id = ? AND symbol = ?", (u["id"], symbol)).fetchone()
    cash = port["cash_balance"]
    realized = port["realized_pnl"]
    wins = port["winning_trades"]
    pnl = 0.0

    if side == "BUY":
        if not pos:
            if value > cash:
                conn.close()
                return jsonify({"error": "Insufficient virtual cash."}), 400
            cash -= value
            conn.execute(
                "INSERT INTO paper_positions (user_id, symbol, side, lots, lot_size, quantity, avg_price) VALUES (?, ?, 'LONG', ?, ?, ?, ?)",
                (u["id"], symbol, lots, lot_size, qty, price),
            )
        elif pos["side"] == "LONG":
            if value > cash:
                conn.close()
                return jsonify({"error": "Insufficient virtual cash."}), 400
            new_qty = pos["quantity"] + qty
            avg = round((pos["avg_price"] * pos["quantity"] + value) / new_qty, 2)
            cash -= value
            conn.execute("UPDATE paper_positions SET lots=?, quantity=?, avg_price=? WHERE id=?", (pos["lots"] + lots, new_qty, avg, pos["id"]))
        else:
            close_qty = min(qty, pos["quantity"])
            pnl = round((pos["avg_price"] - price) * close_qty, 2)
            realized += pnl
            cash += pos["avg_price"] * close_qty + pnl
            if pnl > 0:
                wins += 1
            rem = pos["quantity"] - close_qty
            if rem <= 0:
                conn.execute("DELETE FROM paper_positions WHERE id=?", (pos["id"],))
            else:
                conn.execute("UPDATE paper_positions SET lots=?, quantity=? WHERE id=?", (max(1, rem // lot_size), rem, pos["id"]))
    else:
        if not pos:
            if value > cash:
                conn.close()
                return jsonify({"error": "Insufficient virtual cash."}), 400
            cash -= value
            conn.execute(
                "INSERT INTO paper_positions (user_id, symbol, side, lots, lot_size, quantity, avg_price) VALUES (?, ?, 'SHORT', ?, ?, ?, ?)",
                (u["id"], symbol, lots, lot_size, qty, price),
            )
        elif pos["side"] == "SHORT":
            if value > cash:
                conn.close()
                return jsonify({"error": "Insufficient virtual cash."}), 400
            new_qty = pos["quantity"] + qty
            avg = round((pos["avg_price"] * pos["quantity"] + value) / new_qty, 2)
            cash -= value
            conn.execute("UPDATE paper_positions SET lots=?, quantity=?, avg_price=? WHERE id=?", (pos["lots"] + lots, new_qty, avg, pos["id"]))
        else:
            close_qty = min(qty, pos["quantity"])
            pnl = round((price - pos["avg_price"]) * close_qty, 2)
            realized += pnl
            cash += pos["avg_price"] * close_qty + pnl
            if pnl > 0:
                wins += 1
            rem = pos["quantity"] - close_qty
            if rem <= 0:
                conn.execute("DELETE FROM paper_positions WHERE id=?", (pos["id"],))
            else:
                conn.execute("UPDATE paper_positions SET lots=?, quantity=? WHERE id=?", (max(1, rem // lot_size), rem, pos["id"]))

    conn.execute(
        "UPDATE paper_portfolios SET cash_balance=?, realized_pnl=?, total_trades=total_trades+1, winning_trades=?, updated_at=? WHERE user_id=?",
        (max(0.0, round(cash, 2)), round(realized, 2), wins, now, u["id"]),
    )
    conn.execute(
        "INSERT INTO paper_orders (user_id, symbol, side, lots, quantity, price, pnl, executed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (u["id"], symbol, side, lots, qty, price, pnl, now),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "pnl": pnl})


@app.route("/api/paper/reset", methods=["POST"])
@login_required
def api_paper_reset():
    u = current_user()
    conn = get_db()
    conn.execute("DELETE FROM paper_positions WHERE user_id = ?", (u["id"],))
    conn.execute(
        "UPDATE paper_portfolios SET cash_balance=1000000, realized_pnl=0, total_trades=0, winning_trades=0, updated_at=? WHERE user_id=?",
        (datetime.utcnow().isoformat(), u["id"]),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Routes — Videos (Free & Paid) + Views/Likes (Owner-only identity privacy)
# ---------------------------------------------------------------------------
@app.route("/api/videos")
def api_videos():
    u = current_user()
    has_paid = bool(u and (u["role"] == "owner" or u["subscription_status"] == "active"))
    conn = get_db()
    rows = conn.execute("SELECT * FROM videos ORDER BY id DESC").fetchall()
    liked_ids = set()
    if u:
        liked_ids = {r["video_id"] for r in conn.execute("SELECT video_id FROM video_likes WHERE user_id=?", (u["id"],)).fetchall()}
    conn.close()

    items = []
    for r in rows:
        d = dict(r)
        locked = d["tier"] == "paid" and not has_paid
        d["locked"] = locked
        d["liked_by_me"] = d["id"] in liked_ids
        d["embed_url"] = youtube_embed_url(d["video_url"]) if not locked else ""
        if locked:
            d["video_url"] = ""
        items.append(d)
    return jsonify({"videos": items})


@app.route("/api/videos/<int:vid>/view", methods=["POST"])
@login_required
def api_video_view(vid: int):
    u = current_user()
    conn = get_db()
    v = conn.execute("SELECT id, tier FROM videos WHERE id = ?", (vid,)).fetchone()
    if not v:
        conn.close()
        abort(404)
    if v["tier"] == "paid" and u["role"] != "owner" and u["subscription_status"] != "active":
        conn.close()
        return jsonify({"error": "Subscription required"}), 403
    conn.execute("INSERT INTO video_views (video_id, user_id, viewed_at) VALUES (?, ?, ?)", (vid, u["id"], datetime.utcnow().isoformat()))
    conn.execute("UPDATE videos SET views_count = views_count + 1 WHERE id = ?", (vid,))
    conn.commit()
    new_count = conn.execute("SELECT views_count FROM videos WHERE id = ?", (vid,)).fetchone()["views_count"]
    conn.close()
    return jsonify({"views_count": new_count})


@app.route("/api/videos/<int:vid>/like", methods=["POST"])
@login_required
def api_video_like(vid: int):
    u = current_user()
    conn = get_db()
    v = conn.execute("SELECT id FROM videos WHERE id = ?", (vid,)).fetchone()
    if not v:
        conn.close()
        abort(404)
    existing = conn.execute("SELECT 1 FROM video_likes WHERE video_id=? AND user_id=?", (vid, u["id"])).fetchone()
    if existing:
        conn.execute("DELETE FROM video_likes WHERE video_id=? AND user_id=?", (vid, u["id"]))
        conn.execute("UPDATE videos SET likes_count = MAX(0, likes_count - 1) WHERE id = ?", (vid,))
        liked = False
    else:
        conn.execute("INSERT INTO video_likes (video_id, user_id, liked_at) VALUES (?, ?, ?)", (vid, u["id"], datetime.utcnow().isoformat()))
        conn.execute("UPDATE videos SET likes_count = likes_count + 1 WHERE id = ?", (vid,))
        liked = True
    conn.commit()
    new_count = conn.execute("SELECT likes_count FROM videos WHERE id = ?", (vid,)).fetchone()["likes_count"]
    conn.close()
    return jsonify({"liked": liked, "likes_count": new_count})


# ---------------------------------------------------------------------------
# Routes — Subscription Payment & WhatsApp Allow / Deny
# ---------------------------------------------------------------------------
@app.route("/api/subscribe", methods=["POST"])
@login_required
def api_subscribe():
    u = current_user()
    data = request.get_json(silent=True) or {}
    plan_id = str(data.get("plan_id", "monthly"))
    phone = re.sub(r"[^0-9+\-\s]", "", str(data.get("phone", u["phone"])))[:20]
    utr = re.sub(r"[^a-zA-Z0-9\-]", "", str(data.get("utr", ""))).upper()[:32]
    if plan_id not in PLANS or len(phone) < 6 or len(utr) < 4:
        return jsonify({"error": "Valid plan, phone number, and UTR (4+ chars) required."}), 400

    plan = PLANS[plan_id]
    req_id = f"sub_{secrets.token_hex(6)}"
    token = secrets.token_urlsafe(18)
    now = datetime.utcnow().isoformat()

    conn = get_db()
    conn.execute(
        """
        INSERT INTO subscription_requests
        (id, user_id, user_name, user_email, user_phone, plan_id, plan_name, amount_inr, utr, approval_token, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
        """,
        (req_id, u["id"], u["full_name"], u["email"], phone, plan["id"], plan["name"], plan["amount"], utr, token, now, now),
    )
    if u["subscription_status"] != "active":
        conn.execute("UPDATE users SET subscription_status='pending', phone=? WHERE id=?", (phone, u["id"]))
    conn.execute(
        "INSERT INTO notifications (user_id, title, message, kind, created_at) VALUES (?, ?, ?, 'info', ?)",
        (u["id"], "Payment Submitted", f"Your {plan['name']} (Rs.{plan['amount']}) request with UTR {utr} is awaiting approval.", now),
    )
    conn.commit()
    req_row = dict(conn.execute("SELECT * FROM subscription_requests WHERE id=?", (req_id,)).fetchone())
    conn.close()

    send_whatsapp_cloud_api(req_row)

    allow_url = f"{APP_URL}/api/approval/{req_id}/allow?token={urllib.parse.quote(token)}"
    deny_url = f"{APP_URL}/api/approval/{req_id}/deny?token={urllib.parse.quote(token)}"
    wa_text = (
        f"*NEW SUBSCRIPTION PAYMENT*\n"
        f"Name: {u['full_name']}\n"
        f"Email: {u['email']}\n"
        f"Mobile: {phone}\n"
        f"Plan: {plan['name']} (Rs.{plan['amount']})\n"
        f"UPI ID: {OWNER_UPI_ID}\n"
        f"UTR: {utr}\n"
        f"Request ID: {req_id}\n\n"
        f"ALLOW:\n{allow_url}\n\n"
        f"DENY:\n{deny_url}"
    )
    wa_link = f"https://wa.me/{OWNER_WHATSAPP_INTL}?text={urllib.parse.quote(wa_text)}"
    return jsonify({"request_id": req_id, "whatsapp_url": wa_link, "allow_url": allow_url, "deny_url": deny_url})


# Direct signed Allow/Deny link tapped right from WhatsApp
@app.route("/api/approval/<req_id>/<decision>")
def api_whatsapp_signed_approval(req_id: str, decision: str):
    if decision not in ("allow", "deny"):
        return "Invalid decision", 400
    token = request.args.get("token", "")
    conn = get_db()
    row = conn.execute("SELECT approval_token FROM subscription_requests WHERE id=?", (req_id,)).fetchone()
    conn.close()
    if not row or not secrets.compare_digest(row["approval_token"], token):
        return "Invalid or expired approval token.", 403
    ok, msg = apply_subscription_decision(req_id, decision)
    color = "#10B981" if decision == "allow" else "#EF4444"
    return (
        f"<body style='background:#090B0E;color:#F2F4F7;font-family:sans-serif;display:grid;place-items:center;height:100vh'>"
        f"<div style='border:1px solid {color};padding:32px;border-radius:14px;text-align:center'>"
        f"<h2 style='color:{color}'>{('ALLOWED' if decision=='allow' else 'DENIED')}</h2>"
        f"<p>{msg}</p><p style='color:#94A3B8;font-size:13px'>Real-time notification pushed to user without refresh.</p>"
        f"<a href='/' style='color:#10B981'>Back to Desk</a></div></body>",
        200 if ok else 404,
    )


# ---------------------------------------------------------------------------
# Routes — Owner-Only Management & Private Viewer/Liker Tracking
# ---------------------------------------------------------------------------
@app.route("/api/owner/overview")
@owner_required
def api_owner_overview():
    conn = get_db()
    users = [
        dict(r)
        for r in conn.execute(
            "SELECT id, full_name, email, phone, experience, role, subscription_status, active_plan_name, created_at FROM users ORDER BY id DESC"
        ).fetchall()
    ]
    reqs = [dict(r) for r in conn.execute("SELECT * FROM subscription_requests ORDER BY created_at DESC").fetchall()]
    videos = [dict(r) for r in conn.execute("SELECT * FROM videos ORDER BY id DESC").fetchall()]
    conn.close()
    return jsonify({"users": users, "requests": reqs, "videos": videos})


@app.route("/api/owner/requests/<req_id>/<decision>", methods=["POST"])
@owner_required
def api_owner_review(req_id: str, decision: str):
    if decision not in ("allow", "deny"):
        return jsonify({"error": "Invalid decision"}), 400
    ok, msg = apply_subscription_decision(req_id, decision)
    return (jsonify({"ok": True, "message": msg}), 200) if ok else (jsonify({"error": msg}), 404)


@app.route("/api/owner/videos", methods=["POST"])
@owner_required
def api_owner_upload_video():
    title = str(request.form.get("title", "")).strip()[:120]
    desc = str(request.form.get("description", "")).strip()[:1000]
    tier = "paid" if request.form.get("tier") == "paid" else "free"
    category = str(request.form.get("category", "Strategy")).strip()[:50]
    duration = str(request.form.get("duration", "12:00")).strip()[:20]
    video_url = str(request.form.get("video_url", "")).strip()[:600]
    source_type = "youtube"

    file = request.files.get("video_file")
    if file and file.filename:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in ALLOWED_EXTS:
            return jsonify({"error": "Only mp4, webm, mov, ogg allowed."}), 400
        fname = secure_filename(f"nifty_{int(time.time())}_{secrets.token_hex(4)}.{ext}")
        file.save(UPLOAD_DIR / fname)
        video_url = f"/uploads/{fname}"
        source_type = "upload"
    elif not video_url:
        return jsonify({"error": "Provide a YouTube/MP4 URL or upload a file."}), 400

    if not title:
        return jsonify({"error": "Video title is required."}), 400

    conn = get_db()
    conn.execute(
        """
        INSERT INTO videos (title, description, tier, category, duration, video_url, source_type, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (title, desc, tier, category, duration, video_url, source_type, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/owner/videos/<int:vid>", methods=["DELETE"])
@owner_required
def api_owner_delete_video(vid: int):
    conn = get_db()
    conn.execute("DELETE FROM videos WHERE id = ?", (vid,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/owner/videos/<int:vid>/engagement")
@owner_required
def api_owner_engagement(vid: int):
    conn = get_db()
    viewers = [
        dict(r)
        for r in conn.execute(
            """
            SELECT u.full_name, u.email, u.phone, vv.viewed_at
            FROM video_views vv JOIN users u ON u.id = vv.user_id
            WHERE vv.video_id = ? ORDER BY vv.id DESC LIMIT 200
            """,
            (vid,),
        ).fetchall()
    ]
    likers = [
        dict(r)
        for r in conn.execute(
            """
            SELECT u.full_name, u.email, u.phone, vl.liked_at
            FROM video_likes vl JOIN users u ON u.id = vl.user_id
            WHERE vl.video_id = ? ORDER BY vl.liked_at DESC LIMIT 200
            """,
            (vid,),
        ).fetchall()
    ]
    conn.close()
    return jsonify({"viewers": viewers, "likers": likers})


# ---------------------------------------------------------------------------
# Embedded High-Built Dark UI (Single-file template)
# ---------------------------------------------------------------------------
HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Saxena Nifty Desk — Python Trading Platform</title>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Outfit:wght@500;600;700&family=Plus+Jakarta+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root{--bg:#090B0E;--card:#10141B;--line:rgba(255,255,255,.10);--text:#F2F4F7;--muted:#94A3B8;--em:#10B981;--gold:#D4A853;--red:#EF4444;}
  *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);font-family:'Plus Jakarta Sans',system-ui,sans-serif;}
  h1,h2,h3{font-family:'Outfit',sans-serif;margin:0} .mono{font-family:'IBM Plex Mono',monospace;font-variant-numeric:tabular-nums}
  header{position:sticky;top:0;z-index:20;background:rgba(9,11,14,.92);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
  .nav-wrap{max-width:1240px;margin:0 auto;padding:0 24px;height:64px;display:flex;align-items:center;justify-content:space-between;gap:24px}
  .brand{font-weight:700;font-size:18px;color:#fff;cursor:pointer;white-space:nowrap}
  nav{display:flex;gap:20px;align-items:center} nav button{background:none;border:0;color:var(--muted);cursor:pointer;font-size:14px;padding:6px 0;white-space:nowrap}
  nav button.active,nav button:hover{color:#fff} nav button.gold{color:var(--gold)}
  .btn{background:var(--em);color:#04120C;border:0;padding:10px 18px;border-radius:8px;font-weight:600;cursor:pointer;font-size:13px;white-space:nowrap}
  .btn.sec{background:transparent;border:1px solid var(--line);color:#fff} .btn.gold{background:var(--gold);color:#120D04}
  .btn.red{background:rgba(239,68,68,.18);border:1px solid rgba(239,68,68,.4);color:#FCA5A5}
  main{max-width:1240px;margin:0 auto;padding:36px 24px 64px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px}
  .grid{display:grid;gap:18px} .g2{grid-template-columns:repeat(2,minmax(0,1fr))} .g3{grid-template-columns:repeat(3,minmax(0,1fr))} .g4{grid-template-columns:repeat(4,minmax(0,1fr))}
  input,select,textarea{width:100%;background:#090B0E;border:1px solid var(--line);color:#fff;padding:10px 12px;border-radius:8px;font-size:14px}
  label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}
  table{width:100%;border-collapse:collapse;font-size:13px} th,td{padding:11px 12px;border-bottom:1px solid rgba(255,255,255,.06);text-align:left}
  th{color:var(--muted);font-weight:500;background:#0C1016}
  .hidden{display:none!important}
  .toast{position:fixed;right:20px;bottom:20px;z-index:50;max-width:380px;background:#0B1C16;border:1px solid var(--em);border-radius:12px;padding:16px;box-shadow:0 20px 50px rgba(0,0,0,.6)}
  .toast.deny{background:#1F1012;border-color:var(--red)}
  .modal-bg{position:fixed;inset:0;z-index:40;background:rgba(0,0,0,.8);display:flex;align-items:center;justify-content:center;padding:16px}
  .modal{width:100%;max-width:440px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px}
  @media(max-width:900px){.g2,.g3,.g4{grid-template-columns:1fr} nav{overflow-x:auto}}
</style>
</head>
<body>
<header>
  <div class="nav-wrap">
    <div class="brand" onclick="showTab('sim')">Saxena Nifty Desk</div>
    <nav>
      <button onclick="showTab('sim')" id="nav-sim" class="active">Simulator</button>
      <button onclick="showTab('videos')" id="nav-videos">Videos</button>
      <button onclick="showTab('sub')" id="nav-sub">Subscription</button>
      <button onclick="showTab('owner')" id="nav-owner" class="gold hidden">Owner Desk</button>
    </nav>
    <button class="btn" id="auth-btn" onclick="openAuth()">Login / Sign Up</button>
  </div>
</header>

<main>
  <!-- PAPER SIMULATOR -->
  <section id="tab-sim">
    <div style="display:flex;justify-content:space-between;align-items:end;flex-wrap:wrap;gap:12px;margin-bottom:20px">
      <div>
        <div style="color:var(--gold);font-size:12px;margin-bottom:4px">Nifty 50 Practice Terminal</div>
        <h2>Paper Trading Simulator</h2>
      </div>
      <button class="btn sec" onclick="resetPaper()">Reset Rs. 10L Margin</button>
    </div>
    <div class="grid g4" style="margin-bottom:18px">
      <div class="card"><label>Virtual Cash</label><div class="mono" style="font-size:22px" id="kpi-cash">Rs. 10,00,000.00</div></div>
      <div class="card"><label>Realized P&L</label><div class="mono" style="font-size:22px" id="kpi-pnl">Rs. 0.00</div></div>
      <div class="card"><label>Total Trades</label><div class="mono" style="font-size:22px" id="kpi-trades">0</div></div>
      <div class="card"><label>Active Plan</label><div style="font-size:18px" id="kpi-plan">Free / Guest</div></div>
    </div>
    <div class="grid g2">
      <div class="card">
        <label>Live Nifty Chart</label>
        <div class="mono" style="font-size:28px;margin:4px 0 12px" id="sim-price">24685.50</div>
        <svg id="sim-chart" viewBox="0 0 600 220" style="width:100%;height:220px;background:#090B0E;border-radius:10px;border:1px solid var(--line)"></svg>
      </div>
      <div class="card">
        <h3 style="margin-bottom:12px">Execute Paper Order</h3>
        <div style="margin-bottom:12px"><label>Contract</label><select id="sim-sym" onchange="updateChart()"></select></div>
        <div class="grid g2" style="margin-bottom:12px">
          <div><label>Side</label><select id="sim-side"><option value="BUY">BUY</option><option value="SELL">SELL</option></select></div>
          <div><label>Lots</label><input type="number" id="sim-lots" value="1" min="1" max="100" /></div>
        </div>
        <button class="btn" style="width:100%;padding:12px" onclick="placeOrder()">Place Market Order</button>
        <p id="sim-msg" style="font-size:12px;color:var(--em);margin-top:10px"></p>
      </div>
    </div>
    <div class="card" style="margin-top:18px;overflow-x:auto">
      <h3 style="margin-bottom:12px">Open Positions</h3>
      <table><thead><tr><th>Symbol</th><th>Side</th><th>Qty</th><th>Avg Price</th><th>LTP</th><th>P&L</th></tr></thead><tbody id="pos-body"></tbody></table>
    </div>
  </section>

  <!-- VIDEOS -->
  <section id="tab-videos" class="hidden">
    <div style="display:flex;justify-content:space-between;align-items:end;flex-wrap:wrap;gap:12px;margin-bottom:20px">
      <div><div style="color:var(--em);font-size:12px;margin-bottom:4px">Free & Paid Vault</div><h2>Trading Video Academy</h2></div>
      <div style="display:flex;gap:8px">
        <button class="btn sec" onclick="loadVideos('all')">All</button>
        <button class="btn sec" onclick="loadVideos('free')">Free</button>
        <button class="btn gold" onclick="loadVideos('paid')">Paid</button>
      </div>
    </div>
    <div class="grid g2" id="videos-grid"></div>
  </section>

  <!-- SUBSCRIPTION -->
  <section id="tab-sub" class="hidden">
    <h2 style="margin-bottom:6px">Pay Subscription</h2>
    <p style="color:var(--muted);font-size:14px;margin-bottom:20px">Scan Sumit Saxena's QR code, enter your UTR, and send structured details to WhatsApp <strong class="mono">{{ whatsapp }}</strong>. Approval pushes live notification without refresh!</p>
    <div class="grid g2">
      <div class="card" style="text-align:center">
        <h3>{{ owner_name }}</h3>
        <img src="/static/qr.jpg" onerror="this.style.display='none'" alt="UPI QR" style="max-width:250px;border-radius:12px;margin:16px auto;border:1px solid var(--line)" />
        <p class="mono" style="font-size:15px">UPI ID: <strong>{{ upi }}</strong></p>
        <button class="btn sec" onclick="navigator.clipboard.writeText('{{ upi }}');this.textContent='Copied UPI ID!'">Copy UPI ID</button>
      </div>
      <div class="card">
        <h3 style="margin-bottom:14px">Submit Payment Proof</h3>
        <div style="margin-bottom:12px"><label>Plan</label><select id="sub-plan"><option value="monthly">Monthly Pro — Rs. 999</option><option value="quarterly">Quarterly Pro — Rs. 2,499</option><option value="annual">Annual Mentorship — Rs. 7,999</option></select></div>
        <div style="margin-bottom:12px"><label>Your WhatsApp Number</label><input id="sub-phone" placeholder="9876543210" /></div>
        <div style="margin-bottom:16px"><label>UPI UTR / Reference Number</label><input id="sub-utr" placeholder="435612987654" /></div>
        <button class="btn" style="width:100%;padding:12px" onclick="submitPayment()">Pay Subscription & Notify WhatsApp</button>
        <div id="wa-box" style="margin-top:16px"></div>
      </div>
    </div>
  </section>

  <!-- OWNER DESK -->
  <section id="tab-owner" class="hidden">
    <h2 style="margin-bottom:16px">Owner Desk — Sumit Saxena</h2>
    <div class="card" style="margin-bottom:18px;overflow-x:auto">
      <h3 style="margin-bottom:12px">Subscription Approvals (Allow / Deny)</h3>
      <table><thead><tr><th>Trader</th><th>Phone</th><th>Plan</th><th>UTR</th><th>Status</th><th>Action</th></tr></thead><tbody id="own-reqs"></tbody></table>
    </div>
    <div class="grid g2" style="margin-bottom:18px">
      <div class="card">
        <h3 style="margin-bottom:12px">Upload Video (Free / Paid)</h3>
        <div style="margin-bottom:10px"><label>Title</label><input id="ov-title" /></div>
        <div class="grid g2" style="margin-bottom:10px">
          <div><label>Tier</label><select id="ov-tier"><option value="free">Free of Cost</option><option value="paid">Paid Subscription</option></select></div>
          <div><label>Duration</label><input id="ov-dur" value="12:00" /></div>
        </div>
        <div style="margin-bottom:10px"><label>YouTube / MP4 URL</label><input id="ov-url" /></div>
        <div style="margin-bottom:10px"><label>Or Upload MP4 File</label><input type="file" id="ov-file" accept="video/*" /></div>
        <div style="margin-bottom:10px"><label>Description</label><textarea id="ov-desc" rows="2"></textarea></div>
        <button class="btn" onclick="uploadVideo()">Publish Video</button>
      </div>
      <div class="card" style="overflow-x:auto">
        <h3 style="margin-bottom:12px">Who Viewed / Liked (Owner Only)</h3>
        <select id="eng-vid" onchange="loadEngagement()"></select>
        <div id="eng-out" style="margin-top:12px;font-size:13px"></div>
      </div>
    </div>
    <div class="card" style="overflow-x:auto">
      <h3 style="margin-bottom:12px">Registered Traders Database</h3>
      <table><thead><tr><th>Name</th><th>Email</th><th>Phone</th><th>Plan Status</th></tr></thead><tbody id="own-users"></tbody></table>
    </div>
  </section>
</main>

<!-- Auth Modal -->
<div class="modal-bg hidden" id="auth-modal">
  <div class="modal">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <h3 id="auth-title">Trader Login</h3>
      <button class="btn sec" onclick="closeAuth()">X</button>
    </div>
    <div style="display:flex;gap:8px;margin-bottom:14px">
      <button class="btn sec" style="flex:1" onclick="setAuthMode('login')">Login</button>
      <button class="btn sec" style="flex:1" onclick="setAuthMode('signup')">Sign Up</button>
    </div>
    <div id="signup-extra" class="hidden">
      <div style="margin-bottom:10px"><label>Full Name</label><input id="a-name" /></div>
      <div style="margin-bottom:10px"><label>WhatsApp Number</label><input id="a-phone" /></div>
    </div>
    <div style="margin-bottom:10px"><label>Email</label><input id="a-email" type="email" /></div>
    <div style="margin-bottom:14px"><label>Password</label><input id="a-pass" type="password" /></div>
    <button class="btn" style="width:100%" onclick="submitAuth()">Continue</button>
    <p id="a-err" style="color:#FCA5A5;font-size:12px;margin-top:8px"></p>
  </div>
</div>

<!-- Video Player Modal -->
<div class="modal-bg hidden" id="player-modal">
  <div class="modal" style="max-width:760px">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
      <h3 id="p-title"></h3><button class="btn sec" onclick="document.getElementById('player-modal').classList.add('hidden');document.getElementById('p-box').innerHTML=''">Close</button>
    </div>
    <div id="p-box"></div>
  </div>
</div>

<div class="toast hidden" id="toast"><strong id="t-title"></strong><p id="t-msg" style="font-size:13px;margin:6px 0 0"></p></div>

<script>
const INSTRUMENTS = {{ instruments_json|safe }};
let me = null, authMode = 'login', es = null, prices = {}, hist = {}, currentVideos = [];
Object.entries(INSTRUMENTS).forEach(([k,v]) => { prices[k] = v.price; hist[k] = [v.price]; });
const sel = document.getElementById('sim-sym');
Object.entries(INSTRUMENTS).forEach(([k,v]) => sel.add(new Option(v.label, k)));

function esc(s){ const d=document.createElement('div'); d.textContent=s==null?'':String(s); return d.innerHTML; }
function showTab(t){
  ['sim','videos','sub','owner'].forEach(x=>{
    document.getElementById('tab-'+x).classList.toggle('hidden', x!==t);
    document.getElementById('nav-'+x).classList.toggle('active', x===t);
  });
  if(t==='videos') loadVideos('all');
  if(t==='owner') loadOwner();
}
function showToast(title, msg, kind='allow'){
  const el=document.getElementById('toast');
  el.className='toast '+(kind==='deny'?'deny':'');
  document.getElementById('t-title').textContent=title;
  document.getElementById('t-msg').textContent=msg;
  setTimeout(()=>el.classList.add('hidden'), 8000);
}
function connectSSE(){
  if(es) es.close();
  if(!me) return;
  es = new EventSource('/api/stream');
  es.addEventListener('notification', e => {
    const d = JSON.parse(e.data);
    showToast(d.title, d.message, d.kind);
    me.subscription_status = d.subscription_status || me.subscription_status;
    me.active_plan_name = d.active_plan_name || me.active_plan_name;
    document.getElementById('kpi-plan').textContent = me.role==='owner'?'Owner':me.subscription_status==='active'?me.active_plan_name:'Free';
    loadVideos('all');
  });
}
async function refreshMe(){
  const r = await fetch('/api/me'); const d = await r.json(); me = d.user;
  document.getElementById('auth-btn').textContent = me ? me.full_name.split(' ')[0]+' (Logout)' : 'Login / Sign Up';
  document.getElementById('nav-owner').classList.toggle('hidden', !(me && me.role==='owner'));
  document.getElementById('kpi-plan').textContent = me ? (me.role==='owner'?'Owner':me.subscription_status==='active'?(me.active_plan_name||'Pro'):me.subscription_status) : 'Guest';
  if(me){ connectSSE(); loadPaper(); }
}
function openAuth(){
  if(me){ fetch('/api/logout',{method:'POST'}).then(()=>{ me=null; if(es) es.close(); refreshMe(); }); return; }
  document.getElementById('auth-modal').classList.remove('hidden');
}
function closeAuth(){ document.getElementById('auth-modal').classList.add('hidden'); }
function setAuthMode(m){
  authMode=m;
  document.getElementById('auth-title').textContent = m==='login'?'Trader Login':'Create Account';
  document.getElementById('signup-extra').classList.toggle('hidden', m!=='signup');
}
async function submitAuth(){
  const body = { email:document.getElementById('a-email').value, password:document.getElementById('a-pass').value, full_name:document.getElementById('a-name').value, phone:document.getElementById('a-phone').value };
  const r = await fetch('/api/'+(authMode==='login'?'login':'signup'), { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
  const d = await r.json();
  if(!r.ok){ document.getElementById('a-err').textContent = d.error; return; }
  closeAuth(); refreshMe();
}
function updateChart(){
  const s = sel.value, arr = hist[s] || [prices[s]];
  document.getElementById('sim-price').textContent = prices[s].toFixed(2);
  const mn = Math.min(...arr), mx = Math.max(...arr), span = (mx-mn)||1;
  const pts = arr.map((v,i)=> `${(i/(Math.max(1,arr.length-1)))*590+5},${205-((v-mn)/span)*180}`).join(' ');
  document.getElementById('sim-chart').innerHTML = `<polyline fill="none" stroke="#10B981" stroke-width="2.5" points="${pts}" />`;
}
setInterval(()=>{
  Object.entries(INSTRUMENTS).forEach(([k,v])=>{
    const step = (Math.random()-0.495)*(v.type==='INDEX'?9:3.2);
    prices[k] = Math.max(10, Number((prices[k]+step).toFixed(2)));
    hist[k] = [...(hist[k]||[]).slice(-35), prices[k]];
  });
  updateChart();
}, 2000);
async function loadPaper(){
  const r = await fetch('/api/paper/state'); if(!r.ok) return; const d = await r.json();
  document.getElementById('kpi-cash').textContent = 'Rs. '+Number(d.portfolio.cash_balance).toLocaleString('en-IN',{minimumFractionDigits:2});
  document.getElementById('kpi-pnl').textContent = 'Rs. '+Number(d.portfolio.realized_pnl).toLocaleString('en-IN',{minimumFractionDigits:2});
  document.getElementById('kpi-trades').textContent = d.portfolio.total_trades;
  document.getElementById('pos-body').innerHTML = d.positions.map(p=>{
    const ltp = prices[p.symbol]||p.avg_price;
    const pnl = (p.side==='LONG'?ltp-p.avg_price:p.avg_price-ltp)*p.quantity;
    return `<tr><td class="mono">${esc(p.symbol)}</td><td>${esc(p.side)}</td><td class="mono">${p.quantity}</td><td class="mono">${p.avg_price.toFixed(2)}</td><td class="mono">${ltp.toFixed(2)}</td><td class="mono" style="color:${pnl>=0?'#10B981':'#EF4444'}">${pnl.toFixed(2)}</td></tr>`;
  }).join('') || '<tr><td colspan="6" style="color:#94A3B8">No open positions</td></tr>';
}
async function placeOrder(){
  if(!me){ openAuth(); return; }
  const r = await fetch('/api/paper/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({symbol:sel.value,side:document.getElementById('sim-side').value,lots:document.getElementById('sim-lots').value,price:prices[sel.value]})});
  const d = await r.json();
  document.getElementById('sim-msg').textContent = r.ok ? 'Order executed! Realized PnL: Rs. '+d.pnl : d.error;
  loadPaper();
}
async function resetPaper(){ if(!me) return openAuth(); await fetch('/api/paper/reset',{method:'POST'}); loadPaper(); }
async function loadVideos(filter){
  const r = await fetch('/api/videos'); const d = await r.json();
  currentVideos = d.videos.filter(v => filter==='all' || v.tier===filter);
  document.getElementById('videos-grid').innerHTML = currentVideos.map(v => `
    <div class="card">
      <div style="font-size:12px;color:${v.tier==='free'?'#10B981':'#D4A853'};margin-bottom:6px">${v.tier==='free'?'Free of Cost':'Paid Subscription'} · ${esc(v.duration)} · ${v.views_count} views · ${v.likes_count} likes</div>
      <h3>${esc(v.title)}</h3>
      <p style="color:#94A3B8;font-size:13px;line-height:1.5">${esc(v.description)}</p>
      <div style="display:flex;gap:10px;margin-top:12px">
        <button class="btn ${v.locked?'gold':''}" onclick="watchVideo(${v.id})">${v.locked?'Unlock Subscription':'Watch Lesson'}</button>
        <button class="btn sec" onclick="likeVideo(${v.id})">${v.liked_by_me?'Liked':'Like'} (${v.likes_count})</button>
      </div>
    </div>`).join('');
}
async function watchVideo(id){
  const v = currentVideos.find(x=>x.id===id); if(!v) return;
  if(v.locked){ showTab('sub'); return; }
  document.getElementById('p-title').textContent = v.title;
  document.getElementById('p-box').innerHTML = v.embed_url ? `<iframe src="${esc(v.embed_url)}" style="width:100%;height:380px;border:0" allowfullscreen></iframe>` : `<video src="${esc(v.video_url)}" controls autoplay style="width:100%"></video>`;
  document.getElementById('player-modal').classList.remove('hidden');
  if(me) await fetch('/api/videos/'+id+'/view',{method:'POST'});
  loadVideos('all');
}
async function likeVideo(id){ if(!me) return openAuth(); await fetch('/api/videos/'+id+'/like',{method:'POST'}); loadVideos('all'); }
async function submitPayment(){
  if(!me) return openAuth();
  const r = await fetch('/api/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({plan_id:document.getElementById('sub-plan').value,phone:document.getElementById('sub-phone').value,utr:document.getElementById('sub-utr').value})});
  const d = await r.json();
  if(!r.ok) return alert(d.error);
  document.getElementById('wa-box').innerHTML = `<a class="btn" href="${esc(d.whatsapp_url)}" target="_blank">Open WhatsApp with Allow / Deny Links</a>`;
}
async function loadOwner(){
  const r = await fetch('/api/owner/overview'); if(!r.ok) return; const d = await r.json();
  document.getElementById('own-reqs').innerHTML = d.requests.map(q=>`
    <tr><td>${esc(q.user_name)}<br><small style="color:#94A3B8">${esc(q.user_email)}</small></td><td class="mono">${esc(q.user_phone)}</td><td>${esc(q.plan_name)} (Rs.${q.amount_inr})</td><td class="mono">${esc(q.utr)}</td><td>${esc(q.status)}</td>
    <td><button class="btn" onclick="reviewReq('${esc(q.id)}','allow')">Allow</button> <button class="btn red" onclick="reviewReq('${esc(q.id)}','deny')">Deny</button></td></tr>`).join('') || '<tr><td colspan="6">No requests yet</td></tr>';
  document.getElementById('own-users').innerHTML = d.users.map(u=>`<tr><td>${esc(u.full_name)}</td><td>${esc(u.email)}</td><td class="mono">${esc(u.phone)}</td><td>${esc(u.subscription_status)}</td></tr>`).join('');
  const ev = document.getElementById('eng-vid');
  ev.innerHTML = d.videos.map(v=>`<option value="${v.id}">${esc(v.title)} (${v.views_count}V/${v.likes_count}L)</option>`).join('');
  if(d.videos.length) loadEngagement();
}
async function reviewReq(id, dec){ await fetch('/api/owner/requests/'+id+'/'+dec,{method:'POST'}); loadOwner(); }
async function uploadVideo(){
  const fd = new FormData();
  fd.append('title', document.getElementById('ov-title').value);
  fd.append('tier', document.getElementById('ov-tier').value);
  fd.append('duration', document.getElementById('ov-dur').value);
  fd.append('video_url', document.getElementById('ov-url').value);
  fd.append('description', document.getElementById('ov-desc').value);
  const f = document.getElementById('ov-file').files[0]; if(f) fd.append('video_file', f);
  const r = await fetch('/api/owner/videos',{method:'POST',body:fd}); const d = await r.json();
  if(!r.ok) return alert(d.error);
  showToast('Published','Video uploaded to academy.'); loadOwner();
}
async function loadEngagement(){
  const id = document.getElementById('eng-vid').value; if(!id) return;
  const r = await fetch('/api/owner/videos/'+id+'/engagement'); const d = await r.json();
  document.getElementById('eng-out').innerHTML =
    `<strong>Viewers (${d.viewers.length}):</strong><br>` + (d.viewers.map(x=>`${esc(x.full_name)} (${esc(x.email)})`).join('<br>') || 'None') +
    `<br><br><strong>Likers (${d.likers.length}):</strong><br>` + (d.likers.map(x=>`${esc(x.full_name)} (${esc(x.email)})`).join('<br>') || 'None');
}
refreshMe(); updateChart();
</script>
</body>
</html>"""


@app.route("/")
def index():
    return render_template_string(
        HTML_TEMPLATE,
        owner_name=OWNER_NAME,
        upi=OWNER_UPI_ID,
        whatsapp=OWNER_WHATSAPP,
        instruments_json=json.dumps(INSTRUMENTS),
    )


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "5000"))
    print(f"Saxena Nifty Desk (Python) running at http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
