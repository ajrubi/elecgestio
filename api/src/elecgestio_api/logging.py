# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""JSON trace convention (Guies de desenvolupament, apartat 13).

One line per event, JSON, to stdout. Minimum fields:
ts, level, service, version, env, correlation_id, operation, outcome, duration_ms, message.

Never log personal data, request bodies, secrets, tokens or passwords: only identifiers.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)

_LEVEL_NAMES = {
    logging.DEBUG: "debug",
    logging.INFO: "info",
    logging.WARNING: "warn",
    logging.ERROR: "error",
    logging.CRITICAL: "error",
}
_PY_LEVELS = {"debug": logging.DEBUG, "info": logging.INFO, "warn": logging.WARNING, "error": logging.ERROR}

# Extra fields a caller may attach with logger.info(msg, extra={...}). Anything else is dropped,
# so an accidental `extra={"body": ...}` can never leak into the trace.
ALLOWED_EXTRA = ("operation", "outcome", "duration_ms", "user", "resource", "resource_id")


class JsonFormatter(logging.Formatter):
    def __init__(self, service: str, version: str, env: str) -> None:
        super().__init__()
        self.service = service
        self.version = version
        self.env = env

    def format(self, record: logging.LogRecord) -> str:
        event = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(timespec="milliseconds"),
            "level": _LEVEL_NAMES.get(record.levelno, "info"),
            "service": self.service,
            "version": self.version,
            "env": self.env,
            "correlation_id": correlation_id_var.get(),
            "operation": getattr(record, "operation", None),
            "outcome": getattr(record, "outcome", None),
            "duration_ms": getattr(record, "duration_ms", None),
            "message": record.getMessage(),
        }
        for key in ALLOWED_EXTRA[3:]:
            value = getattr(record, key, None)
            if value is not None:
                event[key] = value
        if record.exc_info:
            # Exception type only: tracebacks can carry values (e.g. SQL parameters).
            event["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(event, ensure_ascii=False)


def configure_logging(service: str, version: str, env: str, level: str = "info") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service, version, env))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(_PY_LEVELS.get(level, logging.INFO))
    # Uvicorn's own access log would duplicate ours in another format.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = name != "uvicorn.access"
    logging.getLogger("uvicorn.access").disabled = True
