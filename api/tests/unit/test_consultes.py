# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Query log of the back-office: every GET route declares it; rows, dedup and failures."""

import re

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from elecgestio_api.auth import deps
from elecgestio_api.auth.session import CSRF_COOKIE, SESSION_COOKIE
from elecgestio_api.config import Settings
from elecgestio_api.consultes import PREFIXES, RegistreConsultes, consulta
from elecgestio_api.db.session import get_session
from elecgestio_api.main import create_app
from tests.fakes import PASSWORD, FakeLoginApi, FakeRoles, ListAccessLog, make_authenticator
from tests.unit.test_auth_api import FakeDb, login


def _get_paths():
    """GET paths of the back-office from the OpenAPI table (path params = 1), plus the hidden ones."""
    paths = [
        re.sub(r"\{[^}]+\}", "1", p)
        for p, ops in create_app().openapi()["paths"].items()
        if "get" in ops and p.startswith(PREFIXES)
    ]
    return paths + ["/api/v1/admin/openapi.json"]


def test_there_are_back_office_get_routes():
    assert len(_get_paths()) > 15


@pytest.mark.parametrize("path", _get_paths())
def test_every_back_office_get_route_declares_its_query(app, path):
    """Real request as admin: whatever the answer (even a 500 without database), a typed row is logged."""
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        login(c, "admin1")
        c.get(path)
    (r,) = rows(app)
    assert r.recurso == path
    assert r.tipo != "desconegut", f"{path} needs dependencies=[consulta(...)]"


class ListRegistre(RegistreConsultes):
    """The real dedup logic, storing in a list instead of MySQL."""

    def __init__(self, fail=False):
        rows = self.rows = []
        self.fail = fail

        class _S:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def begin(s):
                return s

            def add(s, row):
                if self.fail:
                    raise RuntimeError("bd caiguda")
                rows.append(row)

        super().__init__(Settings(), session_factory=_S)
        self.now = 1000.0
        self._clock = lambda: self.now


@pytest.fixture
def app():
    application = create_app()
    application.state.login_api = FakeLoginApi()
    application.state.roles = FakeRoles()
    application.state.authenticator = make_authenticator(application.state.login_api, application.state.roles)
    application.state.access_log = ListAccessLog()
    application.state.registre_consultes = ListRegistre()
    application.dependency_overrides[get_session] = lambda: FakeDb()

    @application.get("/api/v1/gestio/prova/{mesa_id}", dependencies=[consulta("mesa", "mesa_id")])
    def prova(mesa_id: int, _u=Depends(deps.require_gestio)):
        return {"meses": [1, 2, 3]}

    @application.get("/api/v1/admin/prova", dependencies=[consulta("cataleg"), Depends(deps.require_admin)])
    def prova_admin():
        return [1, 2]

    return application


@pytest.fixture
def client(app):
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def rows(app):
    return app.state.registre_consultes.rows


def test_reading_a_mesa_creates_one_row_and_refreshes_do_not(client, app):
    login(client)
    assert (
        client.get(
            "/api/v1/gestio/prova/7?districte=1",
            headers={"user-agent": "Prova/1", "X-Forwarded-For": "192.0.2.1, 198.51.100.2"},
        ).status_code
        == 200
    )
    (r,) = rows(app)
    assert (r.usuario, r.rol, r.uor, r.tipo, r.id_recurso) == ("gestor1", "gestio", "U010", "mesa", "7")
    assert r.recurso == "/api/v1/gestio/prova/7" and r.filtros == {"districte": "1"}
    assert (r.resultado, r.n_registros, r.ip, r.user_agent) == (200, 3, "192.0.2.1", "Prova/1")
    for _ in range(3):
        client.get("/api/v1/gestio/prova/7?districte=1")
    assert len(rows(app)) == 1
    client.get("/api/v1/gestio/prova/7?districte=2")  # other filters: other row
    assert len(rows(app)) == 2
    app.state.registre_consultes.now += 5 * 60  # after the window: a new row
    client.get("/api/v1/gestio/prova/7?districte=1")
    assert len(rows(app)) == 3


def test_denied_read_is_logged_with_403(client, app):
    login(client, "gestor1")
    assert client.get("/api/v1/admin/prova").status_code == 403
    (r,) = rows(app)
    assert (r.tipo, r.resultado, r.n_registros) == ("cataleg", 403, None)


def test_anonymous_reads_and_public_area_are_not_logged(client, app):
    assert client.get("/api/v1/gestio/prova/7").status_code == 401
    client.get("/api/v1/public/convocatoria-vigent")
    assert rows(app) == []


def test_writes_are_not_logged_as_queries(client, app):
    login(client)
    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": client.cookies.get(CSRF_COOKIE)})
    assert rows(app) == []


def test_failure_of_the_log_does_not_break_the_read(client, app):
    app.state.registre_consultes = ListRegistre(fail=True)
    login(client)
    r = client.get("/api/v1/gestio/prova/7")
    assert r.status_code == 200 and r.json() == {"meses": [1, 2, 3]}


def test_no_secret_in_the_rows(client, app):
    login(client)
    token = client.cookies.get(SESSION_COOKIE)
    client.get(f"/api/v1/gestio/prova/7?x={PASSWORD[:5]}")
    dumped = repr([vars(r) for r in rows(app)])
    assert PASSWORD not in dumped and token not in dumped and "cookie" not in dumped.lower()
