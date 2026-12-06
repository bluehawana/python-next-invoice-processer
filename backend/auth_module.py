"""
PIN lock for the invoice site.

The PIN is APP_PIN in backend/.env (never in the repo). A correct PIN gives the browser a signed
session cookie; every API route except the ones in PUBLIC_PATHS needs that cookie. A PIN is short,
so wrong guesses are limited: per address and for the whole site.
"""
import hashlib
import hmac
import os
import secrets
import time

from fastapi import Request
from fastapi.responses import JSONResponse

COOKIE_NAME = "invoice_session"
SESSION_SECONDS = 30 * 24 * 3600
PUBLIC_PATHS = {"/", "/auth/login", "/auth/status", "/auth/logout"}

MAX_FAILS_PER_IP = 5          # wrong PINs from one address ...
IP_LOCK_SECONDS = 15 * 60     # ... lock that address this long
MAX_FAILS_GLOBAL = 30         # wrong PINs from anywhere within GLOBAL_WINDOW lock the login
GLOBAL_WINDOW = 3600

_SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".session_secret")
_ip_fails = {}       # ip -> [count, locked_until]
_global_fails = []   # timestamps of recent wrong PINs


def _pin() -> str:
    pin = os.getenv("APP_PIN", "")
    if not pin:
        # Local runs: uvicorn started by hand does not load .env into the environment
        try:
            from dotenv import dotenv_values
            pin = dotenv_values(os.path.join(os.path.dirname(_SECRET_FILE), ".env")).get("APP_PIN") or ""
        except Exception:
            pin = ""
    return pin.strip()


def _key() -> bytes:
    """Signing key: a random server secret mixed with the PIN, so changing the PIN logs everyone out."""
    if not os.path.exists(_SECRET_FILE):
        fd = os.open(_SECRET_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    with open(_SECRET_FILE) as f:
        secret = f.read().strip()
    return hmac.new(secret.encode(), _pin().encode(), hashlib.sha256).digest()


def _sign(expires: int) -> str:
    return hmac.new(_key(), str(expires).encode(), hashlib.sha256).hexdigest()


def make_token() -> str:
    expires = int(time.time()) + SESSION_SECONDS
    return f"{expires}.{_sign(expires)}"


def token_valid(token: str) -> bool:
    if not token or not _pin():
        return False
    try:
        expires_s, sig = token.split(".", 1)
        expires = int(expires_s)
    except ValueError:
        return False
    return expires > time.time() and hmac.compare_digest(sig, _sign(expires))


def is_authenticated(request: Request) -> bool:
    return token_valid(request.cookies.get(COOKIE_NAME, ""))


def _client_ip(request: Request) -> str:
    # nginx sets X-Real-IP itself, so a visitor cannot fake it
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


def _locked_for(ip: str) -> int:
    """Seconds this address still has to wait, 0 if it may try."""
    now = time.time()
    _global_fails[:] = [t for t in _global_fails if t > now - GLOBAL_WINDOW]
    wait = 0
    if len(_global_fails) >= MAX_FAILS_GLOBAL:
        wait = int(_global_fails[0] + GLOBAL_WINDOW - now) + 1
    entry = _ip_fails.get(ip)
    if entry and entry[1] > now:
        wait = max(wait, int(entry[1] - now) + 1)
    return wait


def _secure(request: Request) -> bool:
    return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"


def login(request: Request, pin: str) -> JSONResponse:
    if not _pin():
        return JSONResponse({"detail": "No PIN configured on the server (APP_PIN)."}, status_code=503)
    ip = _client_ip(request)
    wait = _locked_for(ip)
    if wait:
        return JSONResponse({"detail": "Too many wrong attempts.", "retry_after": wait},
                            status_code=429, headers={"Retry-After": str(wait)})
    if not hmac.compare_digest(str(pin).strip().encode(), _pin().encode()):
        now = time.time()
        _global_fails.append(now)
        entry = _ip_fails.setdefault(ip, [0, 0])
        entry[0] += 1
        left = MAX_FAILS_PER_IP - entry[0]
        if left <= 0:
            _ip_fails[ip] = [0, now + IP_LOCK_SECONDS]
            return JSONResponse({"detail": "Too many wrong attempts.", "retry_after": IP_LOCK_SECONDS},
                                status_code=429, headers={"Retry-After": str(IP_LOCK_SECONDS)})
        print(f"[AUTH] Wrong PIN from {ip} ({left} tries left)")
        return JSONResponse({"detail": "Wrong PIN.", "attempts_left": left}, status_code=401)
    _ip_fails.pop(ip, None)
    resp = JSONResponse({"authenticated": True})
    resp.set_cookie(COOKIE_NAME, make_token(), max_age=SESSION_SECONDS, httponly=True,
                    secure=_secure(request), samesite="lax", path="/")
    return resp


def logout() -> JSONResponse:
    resp = JSONResponse({"authenticated": False})
    resp.delete_cookie(COOKIE_NAME, path="/")
    return resp


async def require_pin(request: Request, call_next):
    """HTTP middleware: everything except PUBLIC_PATHS needs a valid session."""
    if request.method == "OPTIONS" or request.url.path in PUBLIC_PATHS or is_authenticated(request):
        return await call_next(request)
    return JSONResponse({"detail": "PIN required"}, status_code=401)
