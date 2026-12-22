# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Profile of a user from the roles database (`ADMIN_APPS_DB`).

ElecGestió only reads: another application manages users, roles, UOR and dates. The role is read at
login and again at every session renewal (removing a role takes effect in ≤ 30 min).
"""

from __future__ import annotations

import re
from collections.abc import Callable

from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from elecgestio_api.auth.identity import AuthUnavailable, Role
from elecgestio_api.config import Settings

_IDENT = re.compile(r"^[A-Za-z0-9_]{1,64}$")


def schema(name: str) -> str:
    """A database name can not be a bound parameter: only plain identifiers are accepted."""
    if not _IDENT.match(name):
        raise ValueError(f"Invalid database name: {name!r}")
    return name


class AdminAppsRoles:
    def __init__(self, settings: Settings, session_factory: Callable[[], Session] | None = None) -> None:
        self.db = schema(settings.admin_apps_db)
        self.app = settings.admin_apps_codigo_app
        self.rol_admin = settings.rol_admin
        self.rol_gestio = settings.rol_gestio
        if session_factory is None:
            from elecgestio_api.db.session import new_session

            session_factory = new_session
        self._session = session_factory
        self._sql = text(
            f"""
            SELECT r.codigo AS rol, ru.uor AS uor
            FROM {self.db}.aplicacion a
            JOIN {self.db}.rol_usuario ru ON ru.aplicacion_id = a.id
            JOIN {self.db}.rol r ON r.id = ru.rol_id
            WHERE a.codigo = :app AND a.activo = 1 AND a.permite_login = 1
              AND ru.usuario = :usuario AND ru.activo = 1
              AND (ru.fecha_inicio IS NULL OR ru.fecha_inicio <= CURRENT_DATE)
              AND (ru.fecha_fin IS NULL OR ru.fecha_fin >= CURRENT_DATE)
              AND r.activo = 1 AND r.codigo IN :rols
            """  # noqa: S608 — schema name validated; values are bound parameters
        ).bindparams(bindparam("rols", expanding=True))

    def perfil(self, usuario: str) -> tuple[Role, str] | None:
        """(role, uor) of the user, or None if they have no current admin/editor role."""
        try:
            with self._session() as db:
                rows = db.execute(
                    self._sql,
                    {"app": self.app, "usuario": usuario, "rols": [self.rol_admin, self.rol_gestio]},
                ).all()
        except SQLAlchemyError:
            raise AuthUnavailable("admin_apps_no_disponible") from None
        admin = [r for r in rows if r.rol == self.rol_admin]
        if admin:
            return Role.ADMIN, admin[0].uor or ""
        if rows:
            return Role.GESTIO, rows[0].uor or ""
        return None
