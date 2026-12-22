# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
import json
import logging

from elecgestio_api import main as main_module
from elecgestio_api.logging import JsonFormatter, correlation_id_var

REQUIRED_FIELDS = {
    "ts",
    "level",
    "service",
    "version",
    "env",
    "correlation_id",
    "operation",
    "outcome",
    "duration_ms",
    "message",
}


def _json_lines(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.strip().startswith("{")]


def test_healthz_ok_without_database(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "version": "0.1.0-test"}


def test_readyz_503_when_database_down(client, monkeypatch):
    def boom():
        raise RuntimeError("no db")

    monkeypatch.setattr(main_module.db_session, "ping", boom)
    r = client.get("/readyz")
    assert r.status_code == 503
    assert r.json() == {"status": "unavailable"}


def test_readyz_200_when_database_up(client, monkeypatch):
    monkeypatch.setattr(main_module.db_session, "ping", lambda: None)
    assert client.get("/readyz").status_code == 200


def test_correlation_id_is_propagated(client):
    r = client.get("/healthz", headers={"X-Correlation-ID": "abc-123"})
    assert r.headers["X-Correlation-ID"] == "abc-123"


def test_correlation_id_is_generated_when_missing_or_invalid(client):
    r1 = client.get("/healthz")
    assert len(r1.headers["X-Correlation-ID"]) == 36
    r2 = client.get("/healthz", headers={"X-Correlation-ID": "bad id\nwith newline" * 10})
    assert r2.headers["X-Correlation-ID"] != "bad id"
    assert len(r2.headers["X-Correlation-ID"]) == 36


def test_access_trace_is_json_with_all_fields(monkeypatch):
    import io
    import sys

    from fastapi.testclient import TestClient

    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)  # configure_logging binds the handler to sys.stdout
    with TestClient(main_module.create_app()) as c:
        c.get("/healthz", headers={"X-Correlation-ID": "trace-1"})
    events = [e for e in _json_lines(buf.getvalue()) if e.get("message") == "request"]
    assert events, "no request trace emitted"
    event = events[-1]
    assert REQUIRED_FIELDS <= event.keys()
    assert event["correlation_id"] == "trace-1"
    assert event["operation"] == "GET /healthz"
    assert event["outcome"] == 200
    assert event["service"] == "elecgestio-api"
    assert event["env"] == "test"


def test_formatter_drops_unknown_extra_fields():
    fmt = JsonFormatter("svc", "1.0", "test")
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "msg", None, None)
    record.body = {"password": "secret"}  # must never reach the trace
    record.user = "jdoe"
    token = correlation_id_var.set("c1")
    try:
        event = json.loads(fmt.format(record))
    finally:
        correlation_id_var.reset(token)
    assert "body" not in event
    assert "secret" not in json.dumps(event)
    assert event["user"] == "jdoe"
    assert event["correlation_id"] == "c1"
