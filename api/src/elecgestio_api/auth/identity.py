# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Who the user is and what profile they have (login and roles).

- The directory (LDAP / Active Directory) only authenticates, through an HTTP login API (`login_api.py`).
- The profile comes from the roles database (`roles.py`): ``ROL_ADMIN`` → administrator,
  ``ROL_GESTIO`` → gestió, any other role → no access.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

# Directory account as stored in rol_usuario.usuario of the roles database: lowercase, no domain.
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class Role(StrEnum):
    GESTIO = "gestio"
    ADMIN = "admin"


@dataclass(frozen=True)
class Identity:
    username: str
    display_name: str
    role: Role
    uor: str = ""


class InvalidCredentials(Exception):
    """Wrong user or password, a username that is not even valid, or any answer that is not a clear yes."""


class NotAuthorized(Exception):
    """Valid credentials, but no current ElecGestió role in the roles database (or only another role)."""

    def __init__(self, reason: str = "sense_rol") -> None:
        super().__init__(reason)
        self.reason = reason


class AuthUnavailable(Exception):
    """The login API or the roles database cannot answer now."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def normalize_username(raw: str) -> str:
    """Accept ``user``, ``user@domain`` or ``DOMAIN\\user``; return the lowercase account."""
    name = (raw or "").strip()
    if "\\" in name:
        name = name.split("\\", 1)[1]
    if "@" in name:
        name = name.split("@", 1)[0]
    name = name.lower()
    if not USERNAME_RE.match(name):
        raise InvalidCredentials
    return name
