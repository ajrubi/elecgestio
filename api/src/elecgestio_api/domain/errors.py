# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Business-rule errors. Routers translate them into HTTP responses (main.py).

Messages are shown to the administrator as they are: in Catalan, and never with personal data.
"""


class DomainError(Exception):
    """Base class. `status` is the HTTP code the API answers with."""

    status = 422

    def __init__(self, message: str, *, detail: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail or {}


class InvalidData(DomainError):
    """The request is well formed but breaks a rule (422)."""

    status = 422


class NotFound(DomainError):
    status = 404


class Conflict(DomainError):
    """The current state of the data does not allow the operation (409)."""

    status = 409


class ConfirmationRequired(DomainError):
    """The operation is allowed but needs an explicit confirmation from the user (409).

    `detail["confirmacio"]` names the flag the client has to send to go ahead.
    """

    status = 409
