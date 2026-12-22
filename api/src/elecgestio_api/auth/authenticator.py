# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Login flow: normalise → login API (LDAP) → profile in the roles database."""

from __future__ import annotations

from elecgestio_api.auth.identity import Identity, NotAuthorized, Role, normalize_username
from elecgestio_api.auth.login_api import LoginApiClient
from elecgestio_api.auth.roles import AdminAppsRoles


class Authenticator:
    def __init__(self, login: LoginApiClient, roles: AdminAppsRoles) -> None:
        self.login = login
        self.roles = roles

    def authenticate(self, raw_user: str, password: str) -> Identity:
        """Raise InvalidCredentials, NotAuthorized or AuthUnavailable; never echo the password."""
        username = normalize_username(raw_user)
        nombre = self.login.verify(username, password)
        perfil = self.roles.perfil(username)
        if perfil is None:
            raise NotAuthorized("sense_rol")
        role, uor = perfil
        return Identity(username=username, display_name=nombre, role=role, uor=uor)

    def perfil(self, username: str) -> tuple[Role, str] | None:
        """Current profile (used at every session renewal)."""
        return self.roles.perfil(username)
