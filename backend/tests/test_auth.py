"""Everything that reads or changes data needs a signed-in session."""
import re

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app

from .conftest import PASSWORD

PUBLIC = {"/api/login", "/api/logout", "/api/session"}


@pytest.fixture()
def anon(records):
    auth.forget_all()
    with TestClient(app) as c:
        yield c
    auth.forget_all()


def _login(c, password=PASSWORD):
    return c.post("/api/login", json={"password": password})


def _protected_routes():
    for path, methods in app.openapi()["paths"].items():
        if path not in PUBLIC:
            for method in methods:
                yield method.upper(), path.replace("{asset_id}", "1")


def test_every_data_route_requires_login(anon):
    routes = list(_protected_routes())
    assert ("POST", "/api/reset") in routes and len(routes) >= 9
    for method, path in routes:
        r = anon.request(method, path, json={})
        assert r.status_code in (401, 422), (method, path, r.status_code)
        if method == "GET" or path == "/api/reset":
            assert r.status_code == 401, (method, path)


def test_writes_without_login_change_nothing(anon):
    _login(anon)
    anon.post("/api/reset")
    before = anon.get("/api/assets/1").json()
    stranger = TestClient(app)
    body = {"date": "2026-11-20", "score": 5}
    assert stranger.post("/api/assets/1/inspections", json=body).status_code == 401
    assert stranger.post("/api/reset").status_code == 401
    assert anon.get("/api/assets/1").json() == before


def test_login_sets_a_protected_cookie_and_logout_ends_the_session(anon):
    assert anon.get("/api/session").json() == {"authenticated": False}
    r = _login(anon)
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "secure" not in cookie
    assert anon.get("/api/session").json() == {"authenticated": True}
    assert anon.get("/api/assets").status_code == 200

    token = anon.cookies[auth.COOKIE]
    assert anon.post("/api/logout").status_code == 200
    replay = TestClient(app, cookies={auth.COOKIE: token})
    assert replay.get("/api/assets").status_code == 401   # revoked on the server, not just forgotten


def test_cookie_is_secure_behind_https(anon):
    r = anon.post("/api/login", json={"password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
    assert re.search(r";\s*secure", r.headers["set-cookie"], re.I)


@pytest.mark.parametrize("password", ["wrong", "", "पासवर्ड"])
def test_wrong_password_rejected(anon, password):
    assert _login(anon, password).status_code in (401, 422)
    assert anon.get("/api/assets").status_code == 401


def test_repeated_failures_are_throttled(anon, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(auth, "_now", lambda: clock[0])
    for _ in range(auth.MAX_FAILURES):
        assert _login(anon, "wrong").status_code == 401
    assert _login(anon).status_code == 429          # even the right password has to wait
    clock[0] += auth.FAILURE_WINDOW_SECONDS + 1
    assert _login(anon).status_code == 200


def test_session_expires(anon, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(auth, "_now", lambda: clock[0])
    _login(anon)
    clock[0] += auth.SESSION_SECONDS + 1
    assert anon.get("/api/assets").status_code == 401


def test_cross_origin_writes_are_refused_even_with_a_session(anon):
    _login(anon)
    for origin in ("https://evil.example", "http://testserver:9999", "null"):
        assert anon.post("/api/reset", headers={"Origin": origin}).status_code == 403
    for origin in ("http://testserver", "http://localhost:5173"):   # own page, Vite dev server
        assert anon.post("/api/reset", headers={"Origin": origin}).status_code == 200


def test_password_comes_from_environment_or_is_generated(monkeypatch):
    monkeypatch.setenv("PLANNER_PASSWORD", "from-the-environment")
    assert auth.load_password() == ("from-the-environment", False)
    for value in ("", None):
        if value is None:
            monkeypatch.delenv("PLANNER_PASSWORD")
        else:
            monkeypatch.setenv("PLANNER_PASSWORD", value)
        first, generated = auth.load_password()
        assert generated and len(first) >= 16 and first != auth.load_password()[0]
