# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Application services: business operations on the database, with audit.

Each function receives a ``Ctx`` (session, user, auditor) and leaves the changes *pending* in
the session; the router commits once at the end, so an operation and its audit rows are applied
together or not at all.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from elecgestio_api.audit import Auditor


@dataclass(frozen=True)
class Ctx:
    db: Session
    usuario: str
    auditor: Auditor
    nom: str = ""  # display name of the user, shown to other operators (mesa reservations)

    def audit(self, accion: str, recurso: str, **fields) -> None:
        self.auditor.write(self.db, self.usuario, accion, recurso, **fields)
