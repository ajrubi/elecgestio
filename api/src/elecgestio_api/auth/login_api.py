# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Client of the HTTP login API that authenticates against the directory (LDAP).

    POST {LOGIN_API_URL}  {"usuario": "<usuari>", "password": "<Base64 UTF-8>", "entorno": LOGIN_API_ENTORN}

- Only a 2xx answer with valid JSON whose ``auth.status`` is exactly the boolean ``true`` lets the user
  in. Anything else (false, "true" as text, missing field, error, timeout) is a failed login: the API
  answers 200 in every case, so the HTTP code does not decide.
- 8 s timeout, no redirects, answers up to 1 MB (the list of groups can take tens of KB).
- Only ``auth.nombre`` is used. Groups, e-mail, UOR, token and expiry are discarded.
- The password (and its Base64) is never logged, stored or put in an error.
"""

from __future__ import annotations

import base64
import json
import logging

import httpx

from elecgestio_api.auth.identity import AuthUnavailable, InvalidCredentials
from elecgestio_api.config import Settings

logger = logging.getLogger("elecgestio_api.auth")

MAX_BYTES = 1_000_000


class LoginApiClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.url = settings.login_api_url
        self.entorno = settings.login_api_entorn
        self.timeout = settings.login_api_timeout
        self._transport = transport

    def verify(self, usuario: str, password: str) -> str:
        """Return the display name if the AD accepts the credentials; raise otherwise."""
        if not self.url:
            raise AuthUnavailable("api_login_no_configurada")
        body = {
            "usuario": usuario,
            "password": base64.b64encode(password.encode("utf-8")).decode("ascii"),
            "entorno": self.entorno,
        }
        try:
            with httpx.Client(
                transport=self._transport, timeout=self.timeout, follow_redirects=False, trust_env=False
            ) as client:
                with client.stream("POST", self.url, json=body) as res:
                    if not 200 <= res.status_code < 300:
                        if res.status_code >= 500:
                            raise AuthUnavailable(f"api_login_http_{res.status_code}")
                        raise InvalidCredentials
                    raw = bytearray()
                    for chunk in res.iter_bytes():
                        raw.extend(chunk)
                        if len(raw) > MAX_BYTES:
                            raise InvalidCredentials
        except httpx.HTTPError as exc:
            raise AuthUnavailable(f"api_login_no_disponible:{type(exc).__name__}") from None
        finally:
            body.clear()  # do not keep the encoded password around

        try:
            data = json.loads(bytes(raw))
            auth = data["auth"]
        except ValueError, KeyError, TypeError:
            raise InvalidCredentials from None
        if not isinstance(auth, dict) or auth.get("status") is not True:
            raise InvalidCredentials
        nombre = auth.get("nombre")
        return nombre.strip()[:200] if isinstance(nombre, str) and nombre.strip() else usuario
