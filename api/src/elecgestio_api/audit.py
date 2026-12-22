# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Audit trail of data changes: local table `elecgestio.auditoria`.

``Auditor.write(db, ...)`` adds the audit row to the *same* session, so it is committed (or rolled
back) together with the change it describes. Rules: never a password, token or request body.

Accesses (login, logout…) go to this same table with recurso «sessio» (auth/access_log.py) and
back-office reads to `registre_consultes` (consultes.py).
"""

from __future__ import annotations

import logging
from typing import Any, Protocol

from sqlalchemy.orm import Session

from elecgestio_api.db.models import Auditoria
from elecgestio_api.logging import correlation_id_var

logger = logging.getLogger("elecgestio_api.audit")

# Fixed vocabulary for `accion`.
CREATE = "CREAR"
UPDATE = "MODIFICAR"
DELETE = "ESBORRAR"


class AuditSink(Protocol):
    def add(self, row: Auditoria, db: Session | None) -> None: ...


class DbSink:
    """Default sink: MySQL table `auditoria` (the API user only has INSERT/SELECT on it)."""

    def add(self, row: Auditoria, db: Session | None) -> None:
        if db is not None:
            db.add(row)
            return
        from elecgestio_api.db import session as db_session

        with db_session.new_session() as own, own.begin():
            own.add(row)


class Auditor:
    def __init__(self, sink: AuditSink | None = None) -> None:
        self.sink = sink or DbSink()

    @staticmethod
    def _row(
        usuario: str,
        accion: str,
        recurso: str,
        id_recurso: str | None = None,
        convocatoria_id: int | None = None,
        valor_anterior: dict[str, Any] | None = None,
        valor_nuevo: dict[str, Any] | None = None,
        motivo: str | None = None,
    ) -> Auditoria:
        return Auditoria(
            usuario=usuario[:100],
            accion=accion,
            recurso=recurso,
            id_recurso=id_recurso,
            convocatoria_id=convocatoria_id,
            valor_anterior=valor_anterior,
            valor_nuevo=valor_nuevo,
            motivo=motivo,
            correlation_id=correlation_id_var.get(),
        )

    def write(self, db: Session, usuario: str, accion: str, recurso: str, **fields: Any) -> None:
        """Audit a business write inside the caller's transaction."""
        self.sink.add(self._row(usuario, accion, recurso, **fields), db)
