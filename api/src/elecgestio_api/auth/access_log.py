# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Access log in the local table `elecgestio.auditoria`.

One row per access, with `recurso = 'sessio'`: LOGIN, LOGIN_FALLIT, ACCES_DENEGAT, BLOQUEIG, LOGOUT and
SESSIO_REVOCADA. Columns `usuario`, `uor`, `ip`, `user_agent`; the reason of a failure in `motivo`;
`valor_nuevo` has the profile, the direct IP and the duration. Never the password, a token, groups or
e-mail. Writing it never blocks the user: if the database fails, a JSON trace records it instead.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from elecgestio_api.db.models import Auditoria
from elecgestio_api.logging import correlation_id_var

logger = logging.getLogger("elecgestio_api.auth")

RECURS = "sessio"
LOGIN = "LOGIN"
LOGIN_ERROR = "LOGIN_FALLIT"
ACCES_DENEGAT = "ACCES_DENEGAT"
BLOQUEIG = "BLOQUEIG"
LOGOUT = "LOGOUT"
SESSIO_REVOCADA = "SESSIO_REVOCADA"
OPERACIONS = (LOGIN, LOGIN_ERROR, ACCES_DENEGAT, BLOQUEIG, LOGOUT, SESSIO_REVOCADA)
# Operations that mean «it went wrong» (filter «Resultat: error» of the Auditoria screen).
ERRORS = (LOGIN_ERROR, ACCES_DENEGAT, BLOQUEIG)

# `usuario` is NOT NULL: a name that is not even a valid account is never stored as typed.
UNKNOWN_USER = "(invàlid)"


@dataclass
class Acces:
    operacion: str
    usuario: str | None
    estado: str = "ok"
    uor: str | None = None
    ip: str | None = None
    ip_directa: str | None = None
    user_agent: str | None = None
    duracion_ms: int | None = None
    error: str | None = None
    detalle: dict = field(default_factory=dict)


class AccessLog:
    def __init__(self, session_factory: Callable[[], Session] | None = None) -> None:
        if session_factory is None:
            from elecgestio_api.db.session import new_session

            session_factory = new_session
        self._session = session_factory

    @staticmethod
    def row(acces: Acces) -> Auditoria:
        detall = {**acces.detalle, "estat": acces.estado}
        if acces.ip_directa:
            detall["ip_directa"] = acces.ip_directa[:45]
        if acces.duracion_ms is not None:
            detall["duracio_ms"] = acces.duracion_ms
        return Auditoria(
            usuario=(acces.usuario or UNKNOWN_USER)[:100],
            uor=(acces.uor or None) and acces.uor[:10],
            accion=acces.operacion,
            recurso=RECURS,
            valor_nuevo=detall,
            motivo=(acces.error or None) and acces.error[:500],
            correlation_id=correlation_id_var.get(),
            ip=(acces.ip or None) and acces.ip[:45],
            user_agent=(acces.user_agent or None) and acces.user_agent[:300],
        )

    def write(self, acces: Acces) -> None:
        try:
            with self._session() as db, db.begin():
                db.add(self.row(acces))
        except Exception:
            logger.error(
                "access log could not be stored",
                exc_info=True,
                extra={"operation": "auth.access_log", "outcome": "error", "resource": acces.operacion},
            )
