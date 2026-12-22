# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
import time

import jwt
import pytest

from elecgestio_api.auth.identity import Identity, Role
from elecgestio_api.auth.ratelimit import LoginRateLimiter
from elecgestio_api.auth.session import InvalidSession, SessionManager
from tests.fakes import make_settings

SECRET = "test-only-secret-0123456789abcdefghijklmnop"
GESTOR = Identity("gestor1", "Gestor Prova", Role.GESTIO, "U010")


@pytest.fixture
def sessions():
    return SessionManager(make_settings(JWT_SECRET=SECRET))


def test_secret_is_mandatory():
    with pytest.raises(RuntimeError):
        SessionManager(make_settings(JWT_SECRET=""))
    with pytest.raises(RuntimeError):
        SessionManager(make_settings(JWT_SECRET="curt"))


def test_token_claims(sessions):
    user, token = sessions.new_session(GESTOR)
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims["sub"] == "gestor1"
    assert claims["rol"] == "gestio"
    assert claims["uor"] == "U010"
    assert {"exp", "iat", "jti", "auth_time", "csrf"} <= claims.keys()
    assert claims["exp"] - claims["iat"] == 30 * 60
    assert sessions.decode(token) == user


def test_tampered_token_is_rejected(sessions):
    _, token = sessions.new_session(GESTOR)
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    claims["rol"] = "admin"
    forged = jwt.encode(claims, "un-altre-secret-0123456789abcdefghijkl", algorithm="HS256")
    with pytest.raises(InvalidSession):
        sessions.decode(forged)
    header, payload, sig = token.split(".")
    with pytest.raises(InvalidSession):
        sessions.decode(f"{header}.{payload}.{sig[:-2]}AA")


def test_alg_none_is_rejected(sessions):
    _, token = sessions.new_session(GESTOR)
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    unsigned = jwt.encode(claims, key=None, algorithm="none")
    with pytest.raises(InvalidSession):
        sessions.decode(unsigned)


def test_expired_token_is_rejected(sessions):
    now = int(time.time())
    claims = {
        "sub": "gestor1",
        "rol": "gestio",
        "iat": now - 3600,
        "exp": now - 1,
        "jti": "x",
        "auth_time": now - 3600,
        "csrf": "c",
    }
    with pytest.raises(InvalidSession):
        sessions.decode(jwt.encode(claims, SECRET, algorithm="HS256"))


def test_unknown_role_is_rejected(sessions):
    now = int(time.time())
    claims = {
        "sub": "gestor1",
        "rol": "superusuari",
        "iat": now,
        "exp": now + 60,
        "jti": "x",
        "auth_time": now,
        "csrf": "c",
    }
    with pytest.raises(InvalidSession):
        sessions.decode(jwt.encode(claims, SECRET, algorithm="HS256"))


def test_revoked_session_is_rejected(sessions):
    user, token = sessions.new_session(GESTOR)
    sessions.revoke(user)
    with pytest.raises(InvalidSession):
        sessions.decode(token)


def test_absolute_cap_after_login(sessions):
    now = int(time.time())
    claims = {
        "sub": "gestor1",
        "rol": "gestio",
        "iat": now,
        "exp": now + 600,
        "jti": "x",
        "auth_time": now - 8 * 3600,
        "csrf": "c",
    }
    with pytest.raises(InvalidSession):
        sessions.decode(jwt.encode(claims, SECRET, algorithm="HS256"))


def test_renewal_keeps_session_and_respects_cap(sessions, monkeypatch):
    user, _ = sessions.new_session(GESTOR)
    assert not sessions.needs_renewal(user)
    later = time.time() + 20 * 60
    monkeypatch.setattr(time, "time", lambda: later)
    assert sessions.needs_renewal(user)
    renewed, token = sessions.renew(user)
    assert renewed.jti == user.jti and renewed.csrf == user.csrf
    assert renewed.exp == int(later) + 30 * 60
    # Near the 8 h cap, exp never goes beyond auth_time + 8 h.
    near_cap = user.auth_time + 8 * 3600 - 60
    monkeypatch.setattr(time, "time", lambda: near_cap)
    capped, _ = sessions.renew(user)
    assert capped.exp == user.auth_time + 8 * 3600


def test_csrf_check(sessions):
    user, _ = sessions.new_session(GESTOR)
    assert sessions.csrf_ok(user, user.csrf)
    assert not sessions.csrf_ok(user, None)
    assert not sessions.csrf_ok(user, "")
    assert not sessions.csrf_ok(user, user.csrf + "x")


def test_rate_limiter_blocks_after_max_and_expires(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    limiter = LoginRateLimiter(5, 300)
    for _ in range(4):
        limiter.record_failure("user:a")
    assert not limiter.is_blocked("user:a")
    limiter.record_failure("user:a")
    assert limiter.is_blocked("user:a", "ip:1.2.3.4")
    assert not limiter.is_blocked("user:b")
    clock[0] += 301
    assert not limiter.is_blocked("user:a")


def test_rate_limiter_reset():
    limiter = LoginRateLimiter(2, 300)
    limiter.record_failure("user:a")
    limiter.record_failure("user:a")
    limiter.reset("user:a")
    assert not limiter.is_blocked("user:a")


def test_rate_limiter_prunes_old_keys(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    limiter = LoginRateLimiter(5, 300)
    monkeypatch.setattr(LoginRateLimiter, "MAX_KEYS", 3)
    for i in range(5):
        limiter.record_failure(f"user:{i}")
    clock[0] = 1000.0
    limiter.record_failure("user:nou")
    assert set(limiter._failures) == {"user:nou"}


def test_renew_can_change_the_role_and_keeps_the_session(sessions):
    user, _ = sessions.new_session(GESTOR)
    renewed, token = sessions.renew(user, role=Role.ADMIN, uor="U099")
    claims = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert claims["rol"] == "admin" and claims["uor"] == "U099"
    assert renewed.jti == user.jti and renewed.auth_time == user.auth_time
