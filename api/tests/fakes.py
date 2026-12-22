# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Synthetic login API and roles database for the unit tests.

- `FakeLoginApi`: an httpx.MockTransport that answers like the login API (always 200;
  `auth.status` decides). It decodes the Base64 password only to compare it.
- `FakeRoles`: the profiles that the roles database would return.
- `ListAccessLog`: keeps the access rows in memory instead of the local auditoria table.

All accounts, names and passwords here are invented.
"""

from __future__ import annotations

import base64
import json

import httpx

from elecgestio_api.auth.access_log import Acces
from elecgestio_api.auth.authenticator import Authenticator
from elecgestio_api.auth.identity import AuthUnavailable, Role
from elecgestio_api.auth.login_api import LoginApiClient
from elecgestio_api.config import Settings

PASSWORD = "Prova-Sintetica-9f3K!"  # the tests look for this string (and its Base64) in every output
PASSWORD_B64 = base64.b64encode(PASSWORD.encode()).decode()

# account: display name in the AD
AD_USERS = {
    "gestor1": "Gestor Prova",
    "admin1": "Admin Prova",
    "doble1": "Doble Prova",
    "consulta1": "Consulta Prova",
    "cap1": "Sense Rol",
}

# account: (role, uor) as the roles database would give it. consulta1 and cap1 have no admin/editor role.
PROFILES: dict[str, tuple[Role, str]] = {
    "gestor1": (Role.GESTIO, "U010"),
    "admin1": (Role.ADMIN, "U020"),
    "doble1": (Role.ADMIN, "U030"),  # admin + editor: admin wins (tested in the integration test)
}


class FakeLoginApi:
    """Callable for httpx.MockTransport. `mode` simulates the odd answers of the real service."""

    def __init__(self) -> None:
        self.calls = 0
        self.bodies: list[dict] = []
        self.mode = "normal"  # normal | down | http500 | status_text | no_auth | not_json | redirect | huge

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        body = json.loads(request.content)
        self.bodies.append(body)
        if self.mode == "down":
            raise httpx.ConnectError("connection refused", request=request)
        if self.mode == "http500":
            return httpx.Response(500, text="error")
        if self.mode == "redirect":
            return httpx.Response(302, headers={"location": "http://altre/"})
        if self.mode == "not_json":
            return httpx.Response(200, text="<html>ok</html>")
        if self.mode == "no_auth":
            return httpx.Response(200, json={"resultat": True})
        if self.mode == "huge":
            return httpx.Response(200, json={"auth": {"status": True, "grupos": ["G" * 100] * 20_000}})
        user = body.get("usuario")
        ok = user in AD_USERS and body.get("password") == PASSWORD_B64 and body.get("entorno") == "P"
        if self.mode == "status_text":
            return httpx.Response(200, json={"auth": {"status": "true", "nombre": "X"}})
        if not ok:
            return httpx.Response(
                200, json={"auth": {"status": False, "mensaje": "Credencials invàlides (LDAP 49)"}}
            )
        return httpx.Response(
            200,
            json={
                "auth": {
                    "status": True,
                    "nombre": AD_USERS[user],
                    "email": f"{user}@exemple.invalid",
                    "uor": "AD-UOR",
                    "grupos": ["G_Altres"],
                    "token": "token-que-no-s-ha-de-guardar",
                }
            },
        )


class FakeRoles:
    def __init__(self) -> None:
        self.profiles = dict(PROFILES)
        self.down = False
        self.calls = 0

    def perfil(self, usuario: str):
        self.calls += 1
        if self.down:
            raise AuthUnavailable("admin_apps_no_disponible")
        return self.profiles.get(usuario)


class ListAccessLog:
    def __init__(self) -> None:
        self.rows: list[Acces] = []

    def write(self, acces: Acces) -> None:
        self.rows.append(acces)


def make_settings(**overrides) -> Settings:
    return Settings(**overrides)


def make_authenticator(
    login_api: FakeLoginApi, roles: FakeRoles, settings: Settings | None = None
) -> Authenticator:
    client = LoginApiClient(settings or make_settings(), transport=httpx.MockTransport(login_api))
    return Authenticator(client, roles)  # type: ignore[arg-type]
