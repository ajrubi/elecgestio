# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""ElecGestió API entry point."""

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.access_log import AccessLog
from elecgestio_api.auth.authenticator import Authenticator
from elecgestio_api.auth.login_api import LoginApiClient
from elecgestio_api.auth.ratelimit import LoginRateLimiter
from elecgestio_api.auth.roles import AdminAppsRoles
from elecgestio_api.auth.session import SessionManager
from elecgestio_api.config import get_settings
from elecgestio_api.consultes import ConsultesMiddleware, RegistreConsultes
from elecgestio_api.db import session as db_session
from elecgestio_api.domain.errors import DomainError
from elecgestio_api.logging import configure_logging, correlation_id_var
from elecgestio_api.routers import admin as admin_router
from elecgestio_api.routers import (
    admin_cataleg,
    admin_convocatories,
    admin_equivalencies,
    admin_migracio,
    gestio_escrutini,
    gestio_participacio,
)
from elecgestio_api.routers import auth as auth_router
from elecgestio_api.routers import public as public_router

logger = logging.getLogger("elecgestio_api")

CORRELATION_HEADER = "X-Correlation-ID"
# Accept only safe, bounded correlation ids from the client; otherwise generate one.
_CORRELATION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.service_name, settings.app_version, settings.app_env, settings.log_level)

    app = FastAPI(
        title="ElecGestió API",
        version=settings.app_version,
        # OpenAPI is exposed to administrators only: GET /api/v1/admin/openapi.json.
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # Fails at start-up if JWT_SECRET is missing or too short (never a default secret).
    app.state.sessions = SessionManager(settings)
    # The directory only authenticates (login API); roles come from the roles database;
    # the access log is local.
    app.state.authenticator = Authenticator(LoginApiClient(settings), AdminAppsRoles(settings))
    app.state.access_log = AccessLog()
    app.state.login_limiter = LoginRateLimiter(settings.login_max_failures, settings.login_window_seconds)
    app.state.auditor = Auditor()
    app.state.public_limiter = LoginRateLimiter(settings.public_max_requests_minute, 60)

    app.include_router(auth_router.router)
    app.include_router(admin_router.router)
    app.include_router(admin_cataleg.router)
    app.include_router(admin_convocatories.router)
    app.include_router(admin_equivalencies.router)
    app.include_router(admin_migracio.router)
    app.include_router(gestio_participacio.router)
    app.include_router(gestio_escrutini.router)
    app.include_router(public_router.router)

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        logger.info(
            "business rule",
            extra={"operation": f"{request.method} {request.url.path}", "outcome": exc.status},
        )
        return JSONResponse({"detail": exc.message, "info": exc.detail}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the submitted values (they could be a password): only where and what.
        errors = [
            {"loc": list(e.get("loc", ())), "type": e.get("type"), "msg": e.get("msg")} for e in exc.errors()
        ]
        return JSONResponse({"detail": errors}, status_code=422)

    # Query log of the back-office. Added before the correlation middleware so that it runs
    # inside it and sees the correlation id.
    app.state.registre_consultes = RegistreConsultes(settings)
    app.add_middleware(ConsultesMiddleware)

    @app.middleware("http")
    async def correlation_and_trace(request: Request, call_next):
        incoming = request.headers.get(CORRELATION_HEADER, "")
        cid = incoming if _CORRELATION_RE.match(incoming) else str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        start = time.perf_counter()
        status = 500
        try:
            response: Response = await call_next(request)
            status = response.status_code
            response.headers[CORRELATION_HEADER] = cid
            return response
        finally:
            route = request.scope.get("route")
            operation = f"{request.method} {getattr(route, 'path', request.url.path)}"
            logger.info(
                "request",
                extra={
                    "operation": operation,
                    "outcome": status,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            correlation_id_var.reset(token)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict:
        """Liveness: does not touch the database."""
        return {"status": "ok", "version": settings.app_version}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> JSONResponse:
        """Readiness: the database answers."""
        try:
            db_session.ping()
        except Exception:
            logger.warning("database not reachable", extra={"operation": "readyz", "outcome": 503})
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return JSONResponse({"status": "ok"})

    return app


app = create_app()
