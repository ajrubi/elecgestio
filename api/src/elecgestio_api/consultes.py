# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Query log of the back-office: one row per screen or resource read, in `registre_consultes`.

- Every GET route under /api/v1/gestio and /api/v1/admin declares what it reads with
  ``dependencies=[consulta("mesa", "mesa_id")]`` (a test checks that none is missing).
- `ConsultesMiddleware` writes the row *after* the response is sent, in its own transaction, also for
  denied reads (403/404). Anonymous requests (401) are not logged: there is no user.
- Same user + same path + same filters + same result within CONSULTES_FINESTRA_MIN minutes: one row
  (the polling of a grid does not fill the table). In memory, like the rest of the state
  (single API container).
- Never logged: passwords, tokens, cookies or the response content (only the number of records).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

import anyio
from fastapi import Depends
from sqlalchemy.orm import Session

from elecgestio_api.config import Settings
from elecgestio_api.db.models import RegistreConsulta
from elecgestio_api.logging import correlation_id_var

logger = logging.getLogger("elecgestio_api.consultes")

PREFIXES = ("/api/v1/gestio/", "/api/v1/admin/")
MAX_JSON_BYTES = 5_000_000  # bigger answers are not parsed to count records
LIST_KEYS = ("items", "meses", "files")
MAX_FILTRES = 20
MAX_VALOR = 200


# =================================================================== declaration on each route
def consulta(tipus: str, id_param: str | None = None):
    """Route dependency that declares the type of resource read (and which path parameter is its id)."""

    def _consulta() -> None:
        return None

    _consulta.consulta = (tipus, id_param)  # type: ignore[attr-defined]
    return Depends(_consulta)


def meta_de(route: Any) -> tuple[str, str | None] | None:
    """(tipus, id_param) declared on a route, looking through its dependency tree."""
    pending = list(getattr(getattr(route, "dependant", None), "dependencies", []))
    while pending:
        dep = pending.pop()
        meta = getattr(dep.call, "consulta", None)
        if meta:
            return meta
        pending.extend(dep.dependencies)
    return None


# =================================================================== writer
class RegistreConsultes:
    def __init__(self, settings: Settings, session_factory: Callable[[], Session] | None = None) -> None:
        self.finestra = settings.consultes_finestra_min * 60
        if session_factory is None:
            from elecgestio_api.db.session import new_session

            session_factory = new_session
        self._session = session_factory
        self._vistes: dict[tuple, float] = {}
        self._lock = threading.Lock()
        self._clock = time.monotonic

    def _nova(self, clau: tuple) -> bool:
        now = self._clock()
        with self._lock:
            last = self._vistes.get(clau)
            if last is not None and now - last < self.finestra:
                return False
            self._vistes[clau] = now
            if len(self._vistes) > 20_000:
                self._vistes = {k: v for k, v in self._vistes.items() if now - v < self.finestra}
            return True

    def registra(self, fila: dict[str, Any]) -> bool:
        """Insert the row unless it repeats a recent one. Never raises. True if a row was written."""
        clau = (
            fila["usuario"],
            fila["recurso"],
            json.dumps(fila.get("filtros"), sort_keys=True),
            fila["resultado"],
        )
        if not self._nova(clau):
            return False
        try:
            with self._session() as db, db.begin():
                db.add(RegistreConsulta(**fila))
        except Exception:
            with self._lock:  # try again next time
                self._vistes.pop(clau, None)
            logger.error(
                "query log could not be stored",
                exc_info=True,
                extra={
                    "operation": "registre_consulta",
                    "outcome": "error",
                    "resource": fila["recurso"][:80],
                },
            )
            return False
        return True


# =================================================================== middleware
def _filtres(query_string: bytes) -> dict[str, Any] | None:
    from urllib.parse import parse_qsl

    out: dict[str, Any] = {}
    for k, v in parse_qsl(query_string.decode("latin-1"), keep_blank_values=True):
        if len(out) >= MAX_FILTRES and k not in out:
            break
        v = v[:MAX_VALOR]
        if k in out:
            out[k] = (out[k] if isinstance(out[k], list) else [out[k]]) + [v]
        else:
            out[k] = v
    return out or None


def _compta_json(body: bytes) -> int | None:
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for k in LIST_KEYS:
            if isinstance(data.get(k), list):
                return len(data[k])
    return None


class ConsultesMiddleware:
    """Pure ASGI: passes every message through unchanged and logs after the response is sent."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET" or not scope["path"].startswith(PREFIXES):
            await self.app(scope, receive, send)
            return

        estat = {"status": 0, "tipus": "", "json": bytearray(), "massa": False, "linies": 0}

        async def envia(message) -> None:
            if message["type"] == "http.response.start":
                estat["status"] = message["status"]
                for k, v in message.get("headers", []):
                    if k.lower() == b"content-type":
                        estat["tipus"] = v.decode("latin-1").lower()
            elif message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                if "json" in estat["tipus"] and not estat["massa"]:
                    if len(estat["json"]) + len(chunk) > MAX_JSON_BYTES:
                        estat["massa"] = True
                        estat["json"].clear()
                    else:
                        estat["json"].extend(chunk)
                elif "csv" in estat["tipus"]:
                    estat["linies"] += chunk.count(b"\n")
            await send(message)

        try:
            await self.app(scope, receive, envia)
        except Exception:
            estat["status"] = estat["status"] or 500
            await self._registra(scope, estat)
            raise
        await self._registra(scope, estat)

    @staticmethod
    async def _registra(scope, estat) -> None:
        user = scope.get("state", {}).get("user")
        registre = getattr(scope["app"].state, "registre_consultes", None)
        if user is None or registre is None:
            return
        meta = meta_de(scope.get("route")) or ("desconegut", None)
        tipus, id_param = meta
        n = None
        if estat["status"] < 300:
            if "json" in estat["tipus"] and not estat["massa"]:
                n = _compta_json(bytes(estat["json"]))
            elif "csv" in estat["tipus"]:
                n = max(0, estat["linies"] - 1)  # minus the header
        id_recurso = scope.get("path_params", {}).get(id_param) if id_param else None
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        from elecgestio_api.auth.deps import client_ip_from_scope

        fila = {
            "usuario": user.username[:100],
            "rol": user.role.value,
            "uor": user.uor[:10] or None,
            "tipo": tipus[:40],
            "recurso": scope["path"][:255],
            "id_recurso": None if id_recurso is None else str(id_recurso)[:60],
            "filtros": _filtres(scope.get("query_string", b"")),
            "resultado": estat["status"],
            "n_registros": n,
            "ip": client_ip_from_scope(scope),
            "user_agent": (headers.get(b"user-agent", b"").decode("latin-1")[:300] or None),
            "correlation_id": correlation_id_var.get(),
        }
        await anyio.to_thread.run_sync(registre.registra, fila)
