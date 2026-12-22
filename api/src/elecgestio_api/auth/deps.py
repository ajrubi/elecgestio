# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""FastAPI dependencies for authentication and authorization (always in the API)."""

from __future__ import annotations

import logging

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.access_log import SESSIO_REVOCADA, Acces, AccessLog
from elecgestio_api.auth.authenticator import Authenticator
from elecgestio_api.auth.identity import AuthUnavailable
from elecgestio_api.auth.ratelimit import LoginRateLimiter
from elecgestio_api.auth.session import (
    CSRF_HEADER,
    SESSION_COOKIE,
    InvalidSession,
    SessionManager,
    SessionUser,
)
from elecgestio_api.config import get_settings
from elecgestio_api.db.models import Convocatoria
from elecgestio_api.db.session import get_session

logger = logging.getLogger("elecgestio_api.auth")

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

MSG_LOGIN_REQUIRED = "Cal iniciar la sessió."
MSG_SESSION_INVALID = "La sessió ha caducat o no és vàlida. Torna a iniciar la sessió."
MSG_CSRF = "La petició no és vàlida (testimoni CSRF). Recarrega la pàgina."
MSG_FORBIDDEN = "Accés denegat."
MSG_NOT_VIGENT = "Només es pot treballar amb la convocatòria vigent."


def get_sessions(request: Request) -> SessionManager:
    return request.app.state.sessions


def get_auditor(request: Request) -> Auditor:
    return request.app.state.auditor


def get_authenticator(request: Request) -> Authenticator:
    return request.app.state.authenticator


def get_access_log(request: Request) -> AccessLog:
    return request.app.state.access_log


def client_ip(request: Request, hops: int | None = None) -> str:
    """Real client address behind the reverse proxies (each appends to X-Forwarded-For)."""
    return client_ip_from_scope(request.scope, hops)


def client_ip_from_scope(scope, hops: int | None = None) -> str:
    if hops is None:
        hops = get_settings().trusted_proxy_hops
    headers = scope.get("headers", [])
    xff = ",".join(v.decode("latin-1") for k, v in headers if k.lower() == b"x-forwarded-for")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if hops > 0 and len(parts) >= hops:
        return parts[-hops]
    client = scope.get("client")
    return client[0] if client else "desconeguda"


def access_event(request: Request, operacion: str, usuario: str | None, **kwargs) -> Acces:
    """An access row with the network data of the request."""
    return Acces(
        operacion=operacion,
        usuario=usuario,
        ip=client_ip(request),
        ip_directa=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        **kwargs,
    )


def get_rate_limiter(request: Request) -> LoginRateLimiter:
    return request.app.state.login_limiter


def current_user(
    request: Request,
    response: Response,
    sessions: SessionManager = Depends(get_sessions),
) -> SessionUser:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, MSG_LOGIN_REQUIRED)
    try:
        user = sessions.decode(token)
    except InvalidSession:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, MSG_SESSION_INVALID) from None
    if request.method in UNSAFE_METHODS and not sessions.csrf_ok(user, request.headers.get(CSRF_HEADER)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, MSG_CSRF)
    if sessions.needs_renewal(user):
        user = _renew(request, response, sessions, user)
    request.state.user = user  # for the query log (consultes.py)
    return user


def _renew(request: Request, response: Response, sessions: SessionManager, user: SessionUser) -> SessionUser:
    """Read the role again in the roles database. No role: revoke. Roles database down: do not renew."""
    try:
        perfil = request.app.state.authenticator.perfil(user.username)
    except AuthUnavailable as exc:
        logger.warning(
            "session not renewed",
            extra={"operation": "auth.renew", "outcome": exc.reason, "user": user.username},
        )
        return user
    if perfil is None:
        sessions.revoke(user)
        logger.info(
            "session revoked", extra={"operation": "auth.renew", "outcome": "revoked", "user": user.username}
        )
        request.app.state.access_log.write(
            access_event(
                request, SESSIO_REVOCADA, user.username, uor=user.uor, detalle={"motiu": "sense_rol"}
            )
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, MSG_SESSION_INVALID)
    role, uor = perfil
    user, token = sessions.renew(user, role=role, uor=uor)
    sessions.set_cookies(response, user, token)
    return user


def require_gestio(user: SessionUser = Depends(current_user)) -> SessionUser:
    """Gestió or administrator (admin can do everything gestió can)."""
    return user


def require_admin(user: SessionUser = Depends(current_user)) -> SessionUser:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, MSG_FORBIDDEN)
    return user


def vigent_convocatoria_id(db: Session) -> int | None:
    return db.scalar(select(Convocatoria.id).where(Convocatoria.vigente.is_(True)))


def require_convocatoria_vigent(
    convocatoria_id: int,
    user: SessionUser = Depends(require_gestio),
    db: Session = Depends(get_session),
) -> int:
    """For /gestio endpoints with a {convocatoria_id}: gestió may only touch the vigent one."""
    if not user.is_admin and vigent_convocatoria_id(db) != convocatoria_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, MSG_NOT_VIGENT)
    return convocatoria_id
