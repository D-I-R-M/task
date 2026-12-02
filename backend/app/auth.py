"""
Sign-in with one shared password.

The password comes from PLANNER_PASSWORD. If that is not set, a random one is
generated at start-up and written to the server log, so the app is never open
by default. Sessions live in memory: run a single server process, and expect to
sign in again after a restart.
"""
from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

COOKIE = "planner_session"
SESSION_SECONDS = 12 * 60 * 60
MAX_FAILURES = 5                  # wrong passwords per client address ...
FAILURE_WINDOW_SECONDS = 5 * 60   # ... within this time
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]   # Vite dev server


def load_password() -> tuple[str, bool]:
    """(password, was it generated here?)"""
    configured = os.environ.get("PLANNER_PASSWORD")
    if configured:
        return configured, False
    return secrets.token_urlsafe(16), True


PASSWORD, PASSWORD_GENERATED = load_password()

_lock = threading.Lock()
_sessions: dict[str, float] = {}         # token -> expiry time
_failures: dict[str, list[float]] = {}   # client address -> times of wrong passwords


def _now() -> float:
    return time.monotonic()


def forget_all() -> None:
    """End every session and clear the failure counts."""
    with _lock:
        _sessions.clear()
        _failures.clear()


def check_origin(request: Request) -> None:
    """Refuse writes sent by another website using the visitor's browser."""
    origin = request.headers.get("origin")
    if request.method in ("GET", "HEAD", "OPTIONS") or origin is None:
        return   # reads change nothing; scripts and curl send no Origin
    own = request.headers.get("host", "").lower()
    if origin not in DEV_ORIGINS and urlsplit(origin).netloc.lower() != own:
        raise HTTPException(403, "Request from another origin refused")


def _signed_in(request: Request) -> bool:
    token = request.cookies.get(COOKIE, "")
    with _lock:
        expires = _sessions.get(token)
    return expires is not None and expires > _now()


def require_login(request: Request) -> None:
    check_origin(request)
    if not _signed_in(request):
        raise HTTPException(401, "Sign in required")


router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


@router.get("/session")
def session_state(request: Request):
    return {"authenticated": _signed_in(request)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    check_origin(request)
    client = request.client.host if request.client else "unknown"
    with _lock:
        now = _now()
        recent = [t for t in _failures.get(client, []) if now - t < FAILURE_WINDOW_SECONDS]
        if len(recent) >= MAX_FAILURES:
            raise HTTPException(429, "Too many wrong passwords. Wait a few minutes and try again.")
        # Constant-time comparison, so response time says nothing about the password.
        if not hmac.compare_digest(body.password.encode(), PASSWORD.encode()):
            _failures[client] = recent + [now]
            raise HTTPException(401, "Wrong password")
        _failures.pop(client, None)
        for token in [t for t, expires in _sessions.items() if expires <= now]:
            del _sessions[token]
        token = secrets.token_urlsafe(32)
        _sessions[token] = now + SESSION_SECONDS
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
                        secure=https, path="/")
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response):
    check_origin(request)
    with _lock:
        _sessions.pop(request.cookies.get(COOKIE, ""), None)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
