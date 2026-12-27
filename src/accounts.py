"""Database-backed accounts, verified email, sessions, and subscription access.

Passwords use Argon2id. Session and one-time bearer tokens are stored as hashes.
Paid plan requests never activate paid access while payments are disconnected.
"""
import base64
import hashlib
import hmac
import os
import secrets
import smtplib
import sqlite3
import ssl
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[1]
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(24))
SCHEMA_LOCK = threading.Lock()
INITIALIZED = set()
SESSION_SECONDS = 7 * 24 * 3600
VERIFY_SECONDS = 24 * 3600
RESET_SECONDS = 30 * 60


def env_bool(name, default=False):
    return os.getenv(name, str(default)).lower() in {"1", "true", "yes", "on"}


def development():
    return os.getenv("ASLOOB_ENV", "development").lower() == "development"


def public_url():
    return os.getenv("ASLOOB_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")


def secure_cookie():
    return not development() or public_url().startswith("https://")


def cookie_name(kind):
    return ("__Host-" if secure_cookie() else "") + "asloob_" + kind


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def account_db_path():
    return Path(os.getenv("ASLOOB_WORKSPACE", str(ROOT / "data/workspace"))) / "accounts.sqlite3"


def now():
    return int(time.time())


@contextmanager
def account_db():
    path = account_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    with SCHEMA_LOCK:
        if str(path) not in INITIALIZED:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL, password_hash TEXT, email_verified INTEGER NOT NULL DEFAULT 0,
                    google_sub TEXT UNIQUE, plan_id TEXT NOT NULL DEFAULT 'free',
                    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    csrf_hash TEXT NOT NULL, expires INTEGER NOT NULL, created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS one_time_tokens (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    purpose TEXT NOT NULL, expires INTEGER NOT NULL, created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS tokens_by_user ON one_time_tokens(user_id,purpose);
                CREATE TABLE IF NOT EXISTS rate_hits (key TEXT NOT NULL, occurred INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS rate_hits_lookup ON rate_hits(key,occurred);
                CREATE TABLE IF NOT EXISTS oauth_states (
                    state_hash TEXT PRIMARY KEY, browser_hash TEXT NOT NULL, expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS usage_events (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    period TEXT NOT NULL, status TEXT NOT NULL,
                    file_size INTEGER NOT NULL, created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS usage_by_user ON usage_events(user_id,period,status);
                CREATE TABLE IF NOT EXISTS plan_requests (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    plan_id TEXT NOT NULL, status TEXT NOT NULL, created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)
            conn.commit()
            INITIALIZED.add(str(path))
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _json(data, status_code=200):
    return JSONResponse(data, status_code=status_code, headers={
        "Cache-Control": "no-store", "Pragma": "no-cache", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    })


def _set_cookie(response, kind, value, age=SESSION_SECONDS, same_site="lax"):
    response.set_cookie(cookie_name(kind), value, max_age=age, httponly=True,
                        secure=secure_cookie(), samesite=same_site, path="/")


def _delete_cookie(response, kind):
    response.delete_cookie(cookie_name(kind), path="/", secure=secure_cookie(), httponly=True, samesite="lax")


def normalize_email(value):
    try:
        address = validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        raise HTTPException(422, "Enter a valid email address.")
    if env_bool("ASLOOB_GMAIL_ONLY") and address.rsplit("@", 1)[-1] not in {"gmail.com", "googlemail.com"}:
        raise HTTPException(422, "Please use a Gmail address for this workspace.")
    return address


def _clean_name(value):
    name = value.strip()
    if not name or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "Enter your name without control characters.")
    return name


def _public_user(row):
    return {"id": row["id"], "name": row["name"], "email": row["email"],
            "email_verified": bool(row["email_verified"]), "plan_id": row["plan_id"],
            "has_password": bool(row["password_hash"]), "google_connected": bool(row["google_sub"])}


def _session(request):
    raw = request.cookies.get(cookie_name("session"))
    if not raw or len(raw) > 200:
        return None
    with account_db() as conn:
        return conn.execute("""SELECT users.*,sessions.csrf_hash,sessions.expires,
            sessions.token_hash AS session_hash FROM sessions JOIN users ON users.id=sessions.user_id
            WHERE sessions.token_hash=? AND sessions.expires>?""", (digest(raw), now())).fetchone()


def current_user(request: Request):
    row = _session(request)
    return _public_user(row) if row is not None else None


def require_user(request: Request):
    user = current_user(request)
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


def require_verified_user(request: Request):
    user = require_user(request)
    if not user["email_verified"]:
        raise HTTPException(403, "Verify your email address before using this feature.")
    return user


def _origin(url):
    parsed = urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def check_csrf(request: Request):
    origin = request.headers.get("origin")
    allowed = {_origin(public_url())}
    if development():
        allowed.update({"http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1:8765", "http://localhost:8765", "http://127.0.0.1:5173", "http://localhost:5173"})
    if origin and _origin(origin) not in allowed:
        raise HTTPException(403, "This request did not originate from the application.")
    header = request.headers.get("x-csrf-token", "")
    cookie = request.cookies.get(cookie_name("csrf"), "")
    if len(header) < 32 or len(header) > 200 or not hmac.compare_digest(header, cookie):
        raise HTTPException(403, "Refresh the page and try again (CSRF verification failed).")
    row = _session(request)
    if row is not None and not hmac.compare_digest(digest(header), row["csrf_hash"]):
        raise HTTPException(403, "Refresh the page and try again (session verification failed).")


def _csrf_response(request, user=None):
    row = _session(request)
    token = request.cookies.get(cookie_name("csrf"), "")
    valid = 32 <= len(token) <= 200
    if row is not None:
        valid = valid and hmac.compare_digest(digest(token), row["csrf_hash"])
    if not valid:
        token = secrets.token_urlsafe(32)
        if row is not None:
            with account_db() as conn:
                conn.execute("UPDATE sessions SET csrf_hash=? WHERE token_hash=?", (digest(token), row["session_hash"]))
    response = _json({"csrf_token": token, **({"user": user} if user is not None else {})})
    _set_cookie(response, "csrf", token, same_site="strict")
    return response


def _new_session(request, user_id, extra=None, status_code=200):
    session_token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with account_db() as conn:
        previous = request.cookies.get(cookie_name("session"))
        if previous:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (digest(previous),))
        conn.execute("INSERT INTO sessions VALUES (?,?,?,?,?)", (digest(session_token), user_id, digest(csrf), now() + SESSION_SECONDS, now()))
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    response = _json({"user": _public_user(user), "csrf_token": csrf, **(extra or {})}, status_code)
    _set_cookie(response, "session", session_token)
    _set_cookie(response, "csrf", csrf, same_site="strict")
    return response


def _rate_limit(request, action, email="", limit=10, window=900):
    ip = request.client.host if request.client else "unknown"
    key = digest(f"{action}:{ip}:{email}")
    with account_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM rate_hits WHERE occurred<?", (now() - 86400,))
        count = conn.execute("SELECT count(*) FROM rate_hits WHERE key=? AND occurred>?", (key, now() - window)).fetchone()[0]
        if count >= limit:
            raise HTTPException(429, "Too many attempts. Please wait and try again.", headers={"Retry-After": str(window)})
        conn.execute("INSERT INTO rate_hits VALUES (?,?)", (key, now()))


def email_enabled():
    host = os.getenv("SMTP_HOST", "127.0.0.1" if development() else "")
    if not development() and os.getenv('ASLOOB_PC_RELAY_KEY_FILE'):
        if host.lower() in {'127.0.0.1', 'localhost', '::1', 'mailpit', 'asloob-mailpit-1'}:
            return False  # The local test inbox cannot verify public visitors' email addresses.
    return bool(host and os.getenv("SMTP_FROM", "Asloob <noreply@asloob.local>"))


def send_email(recipient, subject, body):
    if not email_enabled():
        raise RuntimeError("Email delivery is not configured")
    host = os.getenv("SMTP_HOST", "127.0.0.1" if development() else "")
    port = int(os.getenv("SMTP_PORT", "1025" if development() else "587"))
    sender = os.getenv("SMTP_FROM", "Asloob <noreply@asloob.local>")
    if any(c in sender for c in "\r\n") or not parseaddr(sender)[1]:
        raise RuntimeError("Invalid SMTP sender")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, recipient, subject
    message.set_content(body)
    use_ssl = env_bool("SMTP_SSL")
    use_tls = env_bool("SMTP_STARTTLS", not development())
    if not development() and not (use_ssl or use_tls):
        raise RuntimeError("Production SMTP requires TLS")
    smtp_class = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
    kwargs = {"context": ssl.create_default_context()} if use_ssl else {}
    with smtp_class(host, port, timeout=15, **kwargs) as smtp:
        if use_tls and not use_ssl:
            smtp.starttls(context=ssl.create_default_context())
        username, password = os.getenv("SMTP_USERNAME", ""), os.getenv("SMTP_PASSWORD", "")
        if username:
            smtp.login(username, password)
        smtp.send_message(message)


def _send_token(user, purpose):
    token = secrets.token_urlsafe(32)
    seconds = VERIFY_SECONDS if purpose == "verify" else RESET_SECONDS
    route = "verify-email" if purpose == "verify" else "reset-password"
    subject = "Verify your Asloob email" if purpose == "verify" else "Reset your Asloob password"
    link = f"{public_url()}/#{route}?token={token}"
    body = (f"Hello {user['name']},\n\n{subject} using this link:\n{link}\n\n"
            f"This link expires in {'24 hours' if purpose == 'verify' else '30 minutes'} and can be used once.\n"
            "If you did not request this, ignore this email.\n\nAsloob")
    with account_db() as conn:
        conn.execute("DELETE FROM one_time_tokens WHERE user_id=? AND purpose=?", (user["id"], purpose))
        conn.execute("INSERT INTO one_time_tokens VALUES (?,?,?,?,?)", (digest(token), user["id"], purpose, now() + seconds, now()))
    try:
        send_email(user["email"], subject, body)
        return True
    except (OSError, smtplib.SMTPException, RuntimeError):
        with account_db() as conn:
            conn.execute("DELETE FROM one_time_tokens WHERE token_hash=?", (digest(token),))
        return False


def _consume_token(conn, raw, purpose):
    if not 32 <= len(raw) <= 200:
        raise HTTPException(400, "This link is invalid or has expired. Request a new link.")
    row = conn.execute("SELECT * FROM one_time_tokens WHERE token_hash=? AND purpose=? AND expires>?", (digest(raw), purpose, now())).fetchone()
    if row is None:
        raise HTTPException(400, "This link is invalid or has expired. Request a new link.")
    conn.execute("DELETE FROM one_time_tokens WHERE token_hash=?", (digest(raw),))
    return row


def plans():
    currency = os.getenv("ASLOOB_CURRENCY", "USD").upper()
    return [
        {"id": "free", "name": "Free", "amount_cents": 0, "currency": currency, "monthly_documents": 5, "max_file_mb": 25,
         "features": ["5 PDF analyses per month", "Full exact reference collection", "Separate semantic review", "Private saved reports"], "available_for_checkout": True},
        {"id": "pro", "name": "Pro", "amount_cents": int(os.getenv("ASLOOB_PRO_PRICE_CENTS", "1900")), "currency": currency, "monthly_documents": 100, "max_file_mb": 25,
         "features": ["100 PDF analyses per month", "Full exact reference collection", "Separate semantic review", "Private saved reports", "JSON report exports"], "available_for_checkout": False},
        {"id": "team", "name": "Team", "amount_cents": int(os.getenv("ASLOOB_TEAM_PRICE_CENTS", "4900")), "currency": currency, "monthly_documents": 500, "max_file_mb": 25,
         "features": ["500 PDF analyses per month", "Full exact reference collection", "Separate semantic review", "Private saved reports", "JSON report exports"], "available_for_checkout": False},
    ]


def _plan(plan_id):
    return next((plan for plan in plans() if plan["id"] == plan_id), None)


def _period():
    current = datetime.now(timezone.utc)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return current.strftime("%Y-%m"), start.isoformat(), end.isoformat()


def billing_for_user(user_id):
    period, start, end = _period()
    with account_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if user is None:
            raise HTTPException(401, "Sign in to continue.")
        plan = _plan(user["plan_id"]) or _plan("free")
        used = conn.execute("SELECT count(*) FROM usage_events WHERE user_id=? AND period=? AND status IN ('reserved','completed')", (user_id, period)).fetchone()[0]
        pending = conn.execute("SELECT id,plan_id,status,created_at FROM plan_requests WHERE user_id=? AND status='pending' ORDER BY created_at DESC LIMIT 1", (user_id,)).fetchone()
    return {"plan": plan, "usage": {"used": used, "limit": plan["monthly_documents"], "remaining": max(0, plan["monthly_documents"] - used), "period_start": start, "period_end": end},
            "pending_request": dict(pending) if pending else None, "payments_enabled": False}


def reserve_usage(user_id, job_id, file_size):
    period, _, _ = _period()
    with account_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if user is None or not user["email_verified"]:
            raise HTTPException(403, "Verify your email before analyzing a document.")
        plan = _plan(user["plan_id"]) or _plan("free")
        if file_size <= 0 or file_size > plan["max_file_mb"] * 1024 * 1024:
            raise HTTPException(413, f"Your plan allows PDFs up to {plan['max_file_mb']} MB.")
        existing = conn.execute("SELECT * FROM usage_events WHERE id=?", (job_id,)).fetchone()
        if existing:
            if existing["user_id"] == user_id and existing["status"] in {"reserved", "completed"}:
                return
            raise HTTPException(409, "This analysis reference has already been used.")
        used = conn.execute("SELECT count(*) FROM usage_events WHERE user_id=? AND period=? AND status IN ('reserved','completed')", (user_id, period)).fetchone()[0]
        if used >= plan["monthly_documents"]:
            raise HTTPException(429, "You have used this month's analysis allowance. Review your plan and renewal date.")
        conn.execute("INSERT INTO usage_events VALUES (?,?,?,?,?,?)", (job_id, user_id, period, "reserved", file_size, now()))


def finish_usage(job_id, succeeded):
    with account_db() as conn:
        conn.execute("UPDATE usage_events SET status=? WHERE id=? AND status='reserved'", ("completed" if succeeded else "released", job_id))


def reconcile_usage(completed_job_ids):
    """Reconcile reservations once at startup before accepting any requests.

    The local background-worker deployment must use one Uvicorn worker. A
    committed completed report counts; interrupted and orphaned jobs release
    their allowance, including synchronous jobs without a durable report.
    """
    completed = set(completed_job_ids)
    with account_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        reserved = [row["id"] for row in conn.execute("SELECT id FROM usage_events WHERE status='reserved'")]
        conn.executemany("UPDATE usage_events SET status=? WHERE id=? AND status='reserved'",
                         (("completed" if job_id in completed else "released", job_id) for job_id in reserved))
    recovered = sum(job_id in completed for job_id in reserved)
    return {"completed": recovered, "released": len(reserved) - recovered}


def _oauth_secret():
    configured = os.getenv("ASLOOB_AUTH_SECRET", "")
    if configured:
        return configured.encode()
    with account_db() as conn:
        conn.execute("INSERT OR IGNORE INTO settings VALUES ('oauth_secret',?)", (secrets.token_urlsafe(48),))
        return conn.execute("SELECT value FROM settings WHERE key='oauth_secret'").fetchone()[0].encode()


def _oauth_value(state, purpose):
    return base64.urlsafe_b64encode(hmac.new(_oauth_secret(), (purpose + ':' + state).encode(), hashlib.sha256).digest()).decode().rstrip('=')


def google_enabled():
    return bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))


async def _exchange_google_code(code, verifier):
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": public_url() + "/api/auth/google/callback", "grant_type": "authorization_code", "code_verifier": verifier,
        })
        response.raise_for_status()
        return response.json()


def _verify_google_identity_token(encoded):
    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2.id_token import verify_oauth2_token
        return verify_oauth2_token(encoded, GoogleRequest(), os.environ["GOOGLE_CLIENT_ID"])
    except Exception:
        raise ValueError("Google identity could not be verified") from None


def _trusted_google_claims(claims, nonce):
    client_id = os.environ["GOOGLE_CLIENT_ID"]
    audience = claims.get("aud")
    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ValueError("Invalid issuer")
    if not (audience == client_id or isinstance(audience, list) and client_id in audience):
        raise ValueError("Invalid audience")
    if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != client_id:
        raise ValueError("Invalid authorized party")
    if not claims.get("sub") or float(claims.get("exp", 0)) <= now():
        raise ValueError("Expired or invalid identity")
    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise ValueError("Invalid nonce")
    if claims.get("email_verified") is not True:
        raise ValueError("Unverified identity email")
    email = normalize_email(claims.get("email", ""))
    authoritative = email.endswith("@gmail.com") or bool(claims.get("hd"))
    return email, authoritative


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignupInput(StrictInput):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)


class LoginInput(StrictInput):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class EmailInput(StrictInput):
    email: str | None = Field(default=None, max_length=254)


class TokenInput(StrictInput):
    token: str = Field(min_length=1, max_length=200)


class ResetInput(TokenInput):
    password: str = Field(min_length=12, max_length=128)


class ProfileInput(StrictInput):
    name: str = Field(min_length=1, max_length=80)


class PlanInput(StrictInput):
    plan_id: str = Field(min_length=1, max_length=30)


def register_accounts(app):
    if not development():
        if not public_url().startswith("https://"):
            raise RuntimeError("ASLOOB_PUBLIC_URL must use HTTPS in production")
        if len(os.getenv("ASLOOB_AUTH_SECRET", "")) < 32:
            raise RuntimeError("Set ASLOOB_AUTH_SECRET to a random secret of at least 32 characters in production")
    with account_db() as conn:
        conn.execute("DELETE FROM sessions WHERE expires<?", (now(),))
        conn.execute("DELETE FROM one_time_tokens WHERE expires<?", (now(),))
        conn.execute("DELETE FROM oauth_states WHERE expires<?", (now(),))
    router = APIRouter(prefix="/api")

    @router.get("/auth/config")
    def auth_config():
        return _json({"google_enabled": google_enabled(), "email_enabled": email_enabled(), "development": development(), "payments_enabled": False,
                      "max_upload_mb": 4 if os.getenv('ASLOOB_PC_RELAY_KEY_FILE') else 25,
                      "gmail_only": env_bool("ASLOOB_GMAIL_ONLY"), "minimum_password_length": 12,
                      "mailbox_url": os.getenv("ASLOOB_DEV_MAILBOX_URL", "http://127.0.0.1:8025") if development() else None})

    @router.get("/auth/csrf")
    def csrf(request: Request):
        return _csrf_response(request)

    @router.get("/auth/me")
    def me(request: Request):
        return _csrf_response(request, require_user(request))

    @router.post("/auth/signup", status_code=201)
    def signup(data: SignupInput, request: Request):
        check_csrf(request)
        email = normalize_email(data.email)
        _rate_limit(request, "signup", limit=10, window=3600)
        if not email_enabled():
            raise HTTPException(503, "Email verification is not configured. Please contact the site owner.")
        user_id = uuid.uuid4().hex
        password_hash = HASHER.hash(data.password)
        try:
            with account_db() as conn:
                conn.execute("INSERT INTO users (id,email,name,password_hash,created_at,updated_at) VALUES (?,?,?,?,?,?)", (user_id, email, _clean_name(data.name), password_hash, now(), now()))
                user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Unable to create this account. If you registered before, sign in or reset your password.")
        sent = _send_token(user, "verify")
        return _new_session(request, user_id, {"verification_sent": sent, "message": "Check your inbox to verify your email." if sent else "Your account was created, but verification email could not be delivered. Try resending it shortly."}, 201)

    @router.post("/auth/login")
    def login(data: LoginInput, request: Request):
        check_csrf(request)
        email = normalize_email(data.email)
        _rate_limit(request, "login_ip", limit=30, window=900)
        _rate_limit(request, "login", email=email, limit=10, window=900)
        with account_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        try:
            HASHER.verify(user["password_hash"] if user is not None and user["password_hash"] else DUMMY_HASH, data.password)
            valid = user is not None and bool(user["password_hash"])
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            valid = False
        if not valid:
            raise HTTPException(401, "The email or password is incorrect.")
        if HASHER.check_needs_rehash(user["password_hash"]):
            with account_db() as conn:
                conn.execute("UPDATE users SET password_hash=? WHERE id=?", (HASHER.hash(data.password), user["id"]))
        return _new_session(request, user["id"])

    @router.post("/auth/logout")
    def logout(request: Request):
        check_csrf(request)
        raw = request.cookies.get(cookie_name("session"))
        if raw:
            with account_db() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash=?", (digest(raw),))
        response = _json({"ok": True})
        _delete_cookie(response, "session")
        _delete_cookie(response, "csrf")
        return response

    @router.post("/auth/verify-email")
    def verify_email(data: TokenInput, request: Request):
        check_csrf(request)
        _rate_limit(request, "verify", limit=20, window=900)
        with account_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            token = _consume_token(conn, data.token, "verify")
            conn.execute("UPDATE users SET email_verified=1,updated_at=? WHERE id=?", (now(), token["user_id"]))
            conn.execute("DELETE FROM one_time_tokens WHERE user_id=? AND purpose='verify'", (token["user_id"],))
        return _json({"verified": True, "message": "Your email address is verified. You can now use your workspace.", "user": current_user(request)})

    @router.post("/auth/resend-verification")
    def resend(data: EmailInput, request: Request):
        check_csrf(request)
        account = current_user(request)
        email = normalize_email(data.email) if data.email else account["email"] if account else None
        _rate_limit(request, "resend_ip", limit=10, window=3600)
        _rate_limit(request, "resend", email=email or "", limit=3, window=900)
        if email:
            with account_db() as conn:
                user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if user is not None and not user["email_verified"]:
                _send_token(user, "verify")
        return _json({"message": "If the address needs verification, a new link has been sent. Check your inbox and spam folder."})

    @router.post("/auth/forgot-password")
    def forgot(data: EmailInput, request: Request):
        check_csrf(request)
        email = normalize_email(data.email) if data.email else ""
        _rate_limit(request, "forgot_ip", limit=15, window=900)
        _rate_limit(request, "forgot", email=email, limit=3, window=900)
        with account_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user is not None:
            _send_token(user, "reset")
        return _json({"message": "If an account exists for that address, password reset instructions have been sent."})

    @router.post("/auth/reset-password")
    def reset(data: ResetInput, request: Request):
        check_csrf(request)
        _rate_limit(request, "reset", limit=10, window=900)
        password_hash = HASHER.hash(data.password)
        with account_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            token = _consume_token(conn, data.token, "reset")
            conn.execute("UPDATE users SET password_hash=?,email_verified=1,updated_at=? WHERE id=?", (password_hash, now(), token["user_id"]))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (token["user_id"],))
            conn.execute("DELETE FROM one_time_tokens WHERE user_id=?", (token["user_id"],))
        response = _json({"message": "Your password has been updated. Sign in with your new password."})
        _delete_cookie(response, "session")
        _delete_cookie(response, "csrf")
        return response

    @router.patch("/account/profile")
    def profile(data: ProfileInput, request: Request):
        check_csrf(request)
        user = require_user(request)
        with account_db() as conn:
            conn.execute("UPDATE users SET name=?,updated_at=? WHERE id=?", (_clean_name(data.name), now(), user["id"]))
            row = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        return _json({"user": _public_user(row)})

    @router.get("/plans")
    def list_plans():
        return _json({"plans": plans(), "payments_enabled": False, "pricing_status": "planned"})

    @router.get("/billing")
    def billing(request: Request):
        return _json(billing_for_user(require_verified_user(request)["id"]))

    @router.post("/billing/checkout")
    def checkout(data: PlanInput, request: Request):
        check_csrf(request)
        user = require_verified_user(request)
        selected = _plan(data.plan_id)
        if selected is None:
            raise HTTPException(422, "Choose a valid plan.")
        if selected["id"] == "free":
            return _json({"status": "active", "message": "Your Free plan is already active.", "plan_id": user["plan_id"], "payments_enabled": False})
        _rate_limit(request, "checkout", email=user["id"], limit=10, window=3600)
        with account_db() as conn:
            previous = conn.execute("SELECT id FROM plan_requests WHERE user_id=? AND status='pending' ORDER BY created_at DESC LIMIT 1", (user["id"],)).fetchone()
            request_id = previous["id"] if previous else uuid.uuid4().hex
            if previous:
                conn.execute("UPDATE plan_requests SET plan_id=?,created_at=? WHERE id=?", (selected["id"], now(), request_id))
            else:
                conn.execute("INSERT INTO plan_requests VALUES (?,?,?,?,?)", (request_id, user["id"], selected["id"], "pending", now()))
        return _json({"status": "pending", "request_id": request_id, "plan_id": selected["id"], "payments_enabled": False,
                      "message": "Your plan request is saved. Payments are not connected yet; no charge was made and your current plan remains active."})

    @router.get("/auth/google/start")
    def google_start(request: Request):
        if not google_enabled():
            raise HTTPException(503, "Google sign-in is not configured yet. Use email sign-in.")
        _rate_limit(request, "google", limit=20, window=900)
        state, browser = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        verifier, nonce = _oauth_value(state, "pkce"), _oauth_value(state, "nonce")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        with account_db() as conn:
            conn.execute("INSERT INTO oauth_states VALUES (?,?,?)", (digest(state), digest(browser), now() + 600))
        query = urlencode({"client_id": os.environ["GOOGLE_CLIENT_ID"], "redirect_uri": public_url() + "/api/auth/google/callback",
                           "response_type": "code", "scope": "openid email profile", "state": state, "nonce": nonce,
                           "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"})
        response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + query, status_code=302, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        _set_cookie(response, "oauth", browser, age=600)
        return response

    @router.get("/auth/google/callback")
    async def google_callback(request: Request):
        def failed():
            response = RedirectResponse(public_url() + "/#login?error=google_signin_failed", status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
            _delete_cookie(response, "oauth")
            return response
        if not google_enabled():
            return failed()
        state, code = request.query_params.get("state", ""), request.query_params.get("code", "")
        browser = request.cookies.get(cookie_name("oauth"), "")
        if not 32 <= len(state) <= 200 or not browser or not code or request.query_params.get("error"):
            return failed()
        with account_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM oauth_states WHERE state_hash=? AND browser_hash=? AND expires>?", (digest(state), digest(browser), now())).fetchone()
            if row is None:
                return failed()
            conn.execute("DELETE FROM oauth_states WHERE state_hash=?", (digest(state),))
        try:
            tokens = await _exchange_google_code(code, _oauth_value(state, "pkce"))
            claims = await run_in_threadpool(_verify_google_identity_token, tokens["id_token"])
            email, authoritative = _trusted_google_claims(claims, _oauth_value(state, "nonce"))
            with account_db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                user = conn.execute("SELECT * FROM users WHERE google_sub=?", (claims["sub"],)).fetchone()
                if user is None:
                    user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                    if user and user["google_sub"] and user["google_sub"] != claims["sub"]:
                        raise ValueError("Conflicting Google identity")
                    if user:
                        # A Google account with a third-party email is not an
                        # authoritative proof of current mailbox ownership.
                        if not authoritative and user["email_verified"]:
                            raise ValueError("Sign in with the existing account and verify this identity first")
                        # A Google-authoritative email must not inherit an attacker's
                        # password or sessions from an unverified pre-created account.
                        if not user["email_verified"]:
                            conn.execute("UPDATE users SET password_hash=NULL WHERE id=?", (user["id"],))
                            conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
                        conn.execute("UPDATE users SET google_sub=?,email_verified=max(email_verified,?),updated_at=? WHERE id=?", (claims["sub"], int(authoritative), now(), user["id"]))
                        user_id = user["id"]
                    else:
                        user_id = uuid.uuid4().hex
                        name = str(claims.get("name") or email.split("@")[0])[:80]
                        conn.execute("INSERT INTO users (id,email,name,email_verified,google_sub,created_at,updated_at) VALUES (?,?,?,?,?,?,?)", (user_id, email, _clean_name(name), int(authoritative), claims["sub"], now(), now()))
                else:
                    user_id = user["id"]
                user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not user["email_verified"]:
                await run_in_threadpool(_send_token, user, "verify")
            response = _new_session(request, user_id)
            response.status_code = 303
            response.headers["location"] = public_url() + ("/#dashboard" if user["email_verified"] else "/#verify-email")
            response.body = b""
            response.headers["content-length"] = "0"
            _delete_cookie(response, "oauth")
            return response
        except (ValueError, KeyError, TypeError, httpx.HTTPError, sqlite3.IntegrityError, HTTPException):
            return failed()

    app.include_router(router)
