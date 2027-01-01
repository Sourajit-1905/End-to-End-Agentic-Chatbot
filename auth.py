"""
Authentication service for End-to-End Agentic Chatbot.

Uses established, audited libraries:
- argon2-cffi: Argon2id password hashing (never stores plaintext passwords)
- PyJWT: Signed, expiring HttpOnly session cookies
- itsdangerous: Signed, expiring email verification & password reset tokens
- smtplib: Standard TLS email delivery with safe local dev console fallback
"""

from __future__ import annotations

import os
import re
import secrets
import smtplib
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, Iterator, Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Cookie, HTTPException, Response, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

# Configuration (loaded from environment / .env — never hardcode secrets)
BASE_DIR = Path(__file__).parent
# On Render, attach a Persistent Disk (e.g. /var/data) and set DATA_DIR=/var/data
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR)))
AUTH_DB_PATH = Path(os.getenv("AUTH_DB_PATH", str(DATA_DIR / "auth.db")))
AUTH_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

_env_secret = os.getenv("AUTH_SECRET_KEY", "").strip()
if not _env_secret:
    # Safe ephemeral fallback for local dev only; set AUTH_SECRET_KEY in .env / Render env vars
    AUTH_SECRET_KEY = secrets.token_urlsafe(48)
    print(
        "[AUTH WARNING] AUTH_SECRET_KEY is not set in environment. "
        "Sessions will reset on server restart. Set AUTH_SECRET_KEY for persistent sessions."
    )
else:
    AUTH_SECRET_KEY = _env_secret

_render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
APP_BASE_URL = os.getenv("APP_BASE_URL", _render_url or "http://localhost:8000").rstrip("/")
COOKIE_NAME = os.getenv("AUTH_COOKIE_NAME", "agentic_session")
COOKIE_SECURE = os.getenv("AUTH_COOKIE_SECURE", "true" if _render_url else "false").lower() == "true"
SESSION_EXPIRE_HOURS = int(os.getenv("AUTH_SESSION_HOURS", "168"))  # 7 days default
VERIFY_EXPIRE_SECONDS = 60 * 60 * 24  # 24 hours
RESET_EXPIRE_SECONDS = 60 * 30  # 30 minutes
REQUIRE_EMAIL_VERIFICATION = os.getenv("REQUIRE_EMAIL_VERIFICATION", "true").lower() == "true"

# SMTP settings (leave SMTP_HOST empty to print links in the server terminal during dev)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@agentic-workspace.local").strip()

ph = PasswordHasher()
_serializer = URLSafeTimedSerializer(AUTH_SECRET_KEY, salt="agentic-auth-tokens")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# Database helpers (isolated in auth.db so LangGraph/metadata tables are untouched)
@contextmanager
def _get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(AUTH_DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_auth_db() -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                is_verified INTEGER NOT NULL DEFAULT 0,
                verify_nonce TEXT NOT NULL,
                reset_nonce TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_threads (
                thread_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_user_threads_user_id ON user_threads(user_id)"
        )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Validation & Password Hashing
def normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


def validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("Password must include at least one letter and one number.")


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


# User CRUD
def get_user_by_id(user_id: str) -> Optional[Dict]:
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def get_user_by_email(email: str) -> Optional[Dict]:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
        ).fetchone()
        return dict(row) if row else None


def create_user(name: str, email: str, password: str) -> Dict:
    clean_name = name.strip()
    if len(clean_name) < 2:
        raise ValueError("Name must be at least 2 characters long.")
    clean_email = normalize_email(email)
    validate_password_strength(password)

    user_id = secrets.token_hex(16)
    now = _now_iso()
    verify_nonce = secrets.token_urlsafe(16)
    reset_nonce = secrets.token_urlsafe(16)
    pw_hash = hash_password(password)

    try:
        with _get_conn() as conn:
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, is_verified, verify_nonce, reset_nonce, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (user_id, clean_name, clean_email, pw_hash, verify_nonce, reset_nonce, now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError("An account with this email already exists.") from exc

    return get_user_by_id(user_id)  # type: ignore[return-value]


def mark_user_verified(user_id: str) -> None:
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET is_verified = 1, verify_nonce = ?, updated_at = ? WHERE id = ?",
            (secrets.token_urlsafe(16), _now_iso(), user_id),
        )


def rotate_verify_nonce(user_id: str) -> str:
    new_nonce = secrets.token_urlsafe(16)
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET verify_nonce = ?, updated_at = ? WHERE id = ?",
            (new_nonce, _now_iso(), user_id),
        )
    return new_nonce


def rotate_reset_nonce(user_id: str) -> str:
    new_nonce = secrets.token_urlsafe(16)
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET reset_nonce = ?, updated_at = ? WHERE id = ?",
            (new_nonce, _now_iso(), user_id),
        )
    return new_nonce


def update_user_password(user_id: str, new_password: str) -> None:
    validate_password_strength(new_password)
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, reset_nonce = ?, updated_at = ? WHERE id = ?",
            (hash_password(new_password), secrets.token_urlsafe(16), _now_iso(), user_id),
        )


# User <-> Thread ownership mapping (strict per-user isolation)
def assign_thread_to_user(thread_id: str, user_id: str) -> None:
    """Bind a newly created thread strictly to user_id. Never overwrites existing owner."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO user_threads (thread_id, user_id, created_at)
            VALUES (?, ?, ?)
            """,
            (thread_id, user_id, _now_iso()),
        )


def get_user_thread_ids(user_id: str) -> set[str]:
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT thread_id FROM user_threads WHERE user_id = ?", (user_id,)
        ).fetchall()
        return {row["thread_id"] for row in rows}


def get_thread_owner(thread_id: str) -> Optional[str]:
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT user_id FROM user_threads WHERE thread_id = ?", (thread_id,)
        ).fetchone()
        return row["user_id"] if row else None


def remove_thread_ownership(thread_id: str) -> None:
    with _get_conn() as conn:
        conn.execute("DELETE FROM user_threads WHERE thread_id = ?", (thread_id,))


# Signed Tokens & Cookies
def create_session_token(user_id: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=SESSION_EXPIRE_HOURS)).timestamp()),
    }
    return jwt.encode(payload, AUTH_SECRET_KEY, algorithm="HS256")


def decode_session_token(token: Optional[str]) -> Optional[Dict]:
    if not token:
        return None
    try:
        return jwt.decode(token, AUTH_SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def set_session_cookie(response: Response, user: Dict) -> None:
    token = create_session_token(user["id"], user["email"])
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_EXPIRE_HOURS * 3600,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=COOKIE_SECURE,
        httponly=True,
    )


def create_email_token(purpose: str, user_id: str, nonce: str) -> str:
    return _serializer.dumps({"purpose": purpose, "uid": user_id, "nonce": nonce})


def verify_email_token(token: str, expected_purpose: str, max_age: int) -> Optional[Dict]:
    try:
        data = _serializer.loads(token, max_age=max_age)
    except (SignatureExpired, BadSignature):
        return None
    if not isinstance(data, dict) or data.get("purpose") != expected_purpose:
        return None
    return data


# Email Delivery (SMTP in production, clean console log in local dev)
def _send_email(to_email: str, subject: str, html_body: str, text_body: str) -> bool:
    if not SMTP_HOST:
        print(f"\n[AUTH DEV EMAIL] To: {to_email}\nSubject: {subject}\n{text_body}\n")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_FROM
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.starttls()
        if SMTP_USER and SMTP_PASS:
            server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)
    return True


def send_verification_email(user: Dict) -> str:
    token = create_email_token("verify", user["id"], user["verify_nonce"])
    link = f"{APP_BASE_URL}/api/auth/verify-email?token={token}"
    subject = "Verify your Agentic AI Workspace email"
    text_body = (
        f"Hi {user['name']},\n\n"
        f"Verify your email address to activate your account:\n{link}\n\n"
        "This link expires in 24 hours."
    )
    html_body = (
        f"<p>Hi {user['name']},</p>"
        f"<p>Verify your email address to activate your <strong>Agentic AI Workspace</strong> account:</p>"
        f'<p><a href="{link}">Verify Email Address</a></p>'
        "<p style='color:#666;font-size:12px;'>This link expires in 24 hours.</p>"
    )
    _send_email(user["email"], subject, html_body, text_body)
    return link


def send_password_reset_email(user: Dict) -> str:
    token = create_email_token("reset", user["id"], user["reset_nonce"])
    link = f"{APP_BASE_URL}/reset-password?token={token}"
    subject = "Reset your Agentic AI Workspace password"
    text_body = (
        f"Hi {user['name']},\n\n"
        f"Reset your password using this link:\n{link}\n\n"
        "This link expires in 30 minutes. If you didn't request this, you can safely ignore this email."
    )
    html_body = (
        f"<p>Hi {user['name']},</p>"
        "<p>Click below to reset your <strong>Agentic AI Workspace</strong> password:</p>"
        f'<p><a href="{link}">Reset Password</a></p>'
        "<p style='color:#666;font-size:12px;'>This link expires in 30 minutes.</p>"
    )
    _send_email(user["email"], subject, html_body, text_body)
    return link


# FastAPI Dependencies
def get_optional_user(session_cookie: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)) -> Optional[Dict]:
    payload = decode_session_token(session_cookie)
    if not payload:
        return None
    user = get_user_by_id(str(payload.get("sub", "")))
    if not user:
        return None
    if REQUIRE_EMAIL_VERIFICATION and not user["is_verified"]:
        return None
    return user


def get_current_user(session_cookie: Optional[str] = Cookie(default=None, alias=COOKIE_NAME)) -> Dict:
    user = get_optional_user(session_cookie)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
        )
    return user


def public_user(user: Dict) -> Dict:
    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "is_verified": bool(user["is_verified"]),
    }