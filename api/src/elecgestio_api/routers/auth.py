# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/auth: login, current session and logout.

Every access (ok or not) goes to the local table auditoria (recurso «sessio»).
The password is never logged or stored.
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, SecretStr

from elecgestio_api.auth import access_log as al
from elecgestio_api.auth.access_log import AccessLog
from elecgestio_api.auth.authenticator import Authenticator
from elecgestio_api.auth.deps import (
    access_event,
    client_ip,
    current_user,
    get_access_log,
    get_authenticator,
    get_rate_limiter,
    get_sessions,
)
from elecgestio_api.auth.identity import (
    AuthUnavailable,
    InvalidCredentials,
    NotAuthorized,
    normalize_username,
)
from elecgestio_api.auth.ratelimit import LoginRateLimiter
from elecgestio_api.auth.session import SessionManager, SessionUser

logger = logging.getLogger("elecgestio_api.auth")
router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

MSG_BAD_CREDENTIALS = "Usuari o contrasenya incorrectes."
MSG_DENIED = "Accés denegat. El teu usuari no té permís per utilitzar ElecGestió."
MSG_TOO_MANY = "Massa intents fallits. Torna-ho a provar d'aquí a uns minuts."
MSG_UNAVAILABLE = "No es pot validar l'usuari ara mateix. Torna-ho a provar d'aquí a una estona."


class LoginIn(BaseModel):
    usuari: str = Field(min_length=1, max_length=256)
    # SecretStr: never shown in reprs. Validation errors never echo the input (see main.py).
    contrasenya: SecretStr = Field(min_length=1, max_length=256)


class SessioOut(BaseModel):
    usuari: str
    nom: str
    rol: str
    uor: str
    caduca: int


def _out(user: SessionUser) -> SessioOut:
    return SessioOut(
        usuari=user.username, nom=user.display_name, rol=user.role.value, uor=user.uor, caduca=user.exp
    )


def _trace(outcome: str, user: str | None, level: int = logging.INFO) -> None:
    logger.log(level, "login", extra={"operation": "auth.login", "outcome": outcome, "user": user})


@router.post("/login", response_model=SessioOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    authenticator: Authenticator = Depends(get_authenticator),
    sessions: SessionManager = Depends(get_sessions),
    limiter: LoginRateLimiter = Depends(get_rate_limiter),
    accessos: AccessLog = Depends(get_access_log),
) -> SessioOut:
    start = time.monotonic()
    try:
        account: str | None = normalize_username(body.usuari)
    except InvalidCredentials:
        account = None
    keys = [f"ip:{client_ip(request)}"]
    if account:
        keys.append(f"user:{account}")

    def registra(operacion: str, estado: str = "error", **kwargs) -> None:
        ms = int((time.monotonic() - start) * 1000)
        accessos.write(access_event(request, operacion, account, estado=estado, duracion_ms=ms, **kwargs))

    if limiter.is_blocked(*keys):
        _trace("blocked", account, logging.WARNING)
        registra(al.BLOQUEIG, error="massa_intents")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MSG_TOO_MANY)

    try:
        identity = authenticator.authenticate(body.usuari, body.contrasenya.get_secret_value())
    except InvalidCredentials:
        limiter.record_failure(*keys)
        _trace("invalid_credentials", account)
        registra(al.LOGIN_ERROR, error="credencials")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, MSG_BAD_CREDENTIALS) from None
    except NotAuthorized as exc:
        _trace("denied", account)
        registra(al.ACCES_DENEGAT, error=exc.reason)
        raise HTTPException(status.HTTP_403_FORBIDDEN, MSG_DENIED) from None
    except AuthUnavailable as exc:
        logger.error(
            "login backend unavailable",
            extra={"operation": "auth.login", "outcome": "unavailable", "resource": exc.reason[:80]},
        )
        registra(al.LOGIN_ERROR, error=exc.reason)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MSG_UNAVAILABLE) from None

    limiter.reset(f"user:{identity.username}")
    user, token = sessions.new_session(identity)
    sessions.set_cookies(response, user, token)
    _trace("ok", user.username)
    registra(al.LOGIN, estado="ok", uor=user.uor, detalle={"rol": user.role.value})
    return _out(user)


@router.get("/sessio", response_model=SessioOut)
def sessio(user: SessionUser = Depends(current_user)) -> SessioOut:
    return _out(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    user: SessionUser = Depends(current_user),
    sessions: SessionManager = Depends(get_sessions),
    accessos: AccessLog = Depends(get_access_log),
) -> Response:
    sessions.revoke(user)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    sessions.clear_cookies(response)
    logger.info("logout", extra={"operation": "auth.logout", "outcome": "ok", "user": user.username})
    accessos.write(access_event(request, al.LOGOUT, user.username, uor=user.uor))
    return response
