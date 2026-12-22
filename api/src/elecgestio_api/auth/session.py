# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Session: short-lived JWT in an HttpOnly cookie, sliding renewal and CSRF.

- Cookie ``__Host-elecgestio_session``: the JWT (HS256). HttpOnly; Secure; SameSite=Strict; Path=/.
- Cookie ``__Host-elecgestio_csrf``: random token readable by the SPA, which sends it back in the
  ``X-CSRF-Token`` header on every POST/PUT/PATCH/DELETE. It must match the ``csrf`` claim of the
  JWT (signed), so a cookie planted by someone else is useless.
- Claims: sub, rol, nom, uor, iat, exp (30 min), jti (session id, kept across renewals), auth_time
  (login time) and csrf. A session never lives more than SESSION_MAX_HOURS after login.
- Logout revokes the jti (in memory: there is one API container).
"""

from __future__ import annotations

import hmac
import secrets
import threading
import time
from dataclasses import dataclass, replace

import jwt
from fastapi import Response

from elecgestio_api.auth.identity import Identity, Role
from elecgestio_api.config import Settings

SESSION_COOKIE = "__Host-elecgestio_session"
CSRF_COOKIE = "__Host-elecgestio_csrf"
CSRF_HEADER = "X-CSRF-Token"
ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32


class InvalidSession(Exception):
    pass


@dataclass(frozen=True)
class SessionUser:
    username: str
    display_name: str
    role: Role
    jti: str
    csrf: str
    auth_time: int
    exp: int
    uor: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN


class RevocationStore:
    """jti -> expiry of the revoked session. Expired entries are purged on the fly."""

    def __init__(self) -> None:
        self._revoked: dict[str, float] = {}
        self._lock = threading.Lock()

    def revoke(self, jti: str, until: float) -> None:
        with self._lock:
            self._revoked[jti] = until
            now = time.time()
            for key in [k for k, v in self._revoked.items() if v < now]:
                del self._revoked[key]

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            return jti in self._revoked


class SessionManager:
    def __init__(self, settings: Settings, revocations: RevocationStore | None = None) -> None:
        secret = settings.jwt_secret.get_secret_value()
        if len(secret) < MIN_SECRET_LENGTH:
            raise RuntimeError(f"JWT_SECRET must be set and at least {MIN_SECRET_LENGTH} characters long")
        self._secret = secret
        self.ttl = settings.session_minutes * 60
        self.max_age = settings.session_max_hours * 3600
        self.revocations = revocations or RevocationStore()

    # -- tokens --------------------------------------------------------------------------------
    def _encode(self, user: SessionUser, now: int) -> tuple[str, int]:
        exp = min(now + self.ttl, user.auth_time + self.max_age)
        claims = {
            "sub": user.username,
            "rol": user.role.value,
            "nom": user.display_name,
            "uor": user.uor,
            "iat": now,
            "exp": exp,
            "jti": user.jti,
            "auth_time": user.auth_time,
            "csrf": user.csrf,
        }
        return jwt.encode(claims, self._secret, algorithm=ALGORITHM), exp

    def new_session(self, identity: Identity) -> tuple[SessionUser, str]:
        now = int(time.time())
        user = SessionUser(
            username=identity.username,
            display_name=identity.display_name,
            role=identity.role,
            uor=identity.uor,
            jti=secrets.token_urlsafe(16),
            csrf=secrets.token_urlsafe(32),
            auth_time=now,
            exp=0,
        )
        token, exp = self._encode(user, now)
        return _with_exp(user, exp), token

    def decode(self, token: str) -> SessionUser:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                options={"require": ["sub", "rol", "exp", "iat", "jti", "auth_time", "csrf"]},
            )
            role = Role(claims["rol"])
        except jwt.PyJWTError, ValueError, KeyError:
            raise InvalidSession from None
        if self.revocations.is_revoked(claims["jti"]):
            raise InvalidSession
        if int(claims["auth_time"]) + self.max_age <= time.time():
            raise InvalidSession
        return SessionUser(
            username=str(claims["sub"]),
            display_name=str(claims.get("nom") or claims["sub"]),
            role=role,
            jti=str(claims["jti"]),
            csrf=str(claims["csrf"]),
            auth_time=int(claims["auth_time"]),
            exp=int(claims["exp"]),
            uor=str(claims.get("uor") or ""),
        )

    def needs_renewal(self, user: SessionUser) -> bool:
        """Renew when less than half of the lifetime is left (and the absolute cap allows it)."""
        now = time.time()
        return user.exp - now < self.ttl / 2 and user.auth_time + self.max_age > user.exp

    def renew(
        self, user: SessionUser, role: Role | None = None, uor: str | None = None
    ) -> tuple[SessionUser, str]:
        """New token for the same session; the role and UOR come from the roles database again."""
        if role is not None:
            user = replace(user, role=role, uor=user.uor if uor is None else uor)
        token, exp = self._encode(user, int(time.time()))
        return _with_exp(user, exp), token

    def revoke(self, user: SessionUser) -> None:
        self.revocations.revoke(user.jti, user.auth_time + self.max_age)

    @staticmethod
    def csrf_ok(user: SessionUser, header_value: str | None) -> bool:
        return bool(header_value) and hmac.compare_digest(user.csrf, header_value)

    # -- cookies -------------------------------------------------------------------------------
    def set_cookies(self, response: Response, user: SessionUser, token: str) -> None:
        max_age = max(0, user.exp - int(time.time()))
        common = {"max_age": max_age, "path": "/", "secure": True, "samesite": "strict"}
        response.set_cookie(SESSION_COOKIE, token, httponly=True, **common)
        response.set_cookie(CSRF_COOKIE, user.csrf, httponly=False, **common)

    @staticmethod
    def clear_cookies(response: Response) -> None:
        for name, httponly in ((SESSION_COOKIE, True), (CSRF_COOKIE, False)):
            response.delete_cookie(name, path="/", secure=True, httponly=httponly, samesite="strict")


def _with_exp(user: SessionUser, exp: int) -> SessionUser:
    return replace(user, exp=exp)
