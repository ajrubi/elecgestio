# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: roles and access log in a synthetic roles database, query log, «Auditoria» screen,
retention EVENT and permissions. Synthetic users only (no real accounts, no personal data).
"""

import json
import re
from datetime import date, timedelta

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from elecgestio_api.auth.access_log import Acces, AccessLog
from elecgestio_api.auth.deps import require_admin
from elecgestio_api.auth.identity import AuthUnavailable, Role
from elecgestio_api.auth.roles import AdminAppsRoles
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.config import Settings, get_settings
from elecgestio_api.consultes import RegistreConsultes
from elecgestio_api.db.session import get_session
from elecgestio_api.main import create_app
from tests.fakes import PASSWORD, PASSWORD_B64

from .conftest import REPO_DIR, TEST_DB

pytestmark = pytest.mark.mysql

AA = "admin_apps_it"
AVUI = date.today()

SCHEMA = f"""
CREATE TABLE {AA}.aplicacion (
  id INT AUTO_INCREMENT PRIMARY KEY, codigo VARCHAR(50) NOT NULL UNIQUE, nombre VARCHAR(200) NOT NULL,
  permite_login TINYINT(1) NOT NULL DEFAULT 0, permite_auditoria TINYINT(1) NOT NULL DEFAULT 1,
  activo TINYINT(1) NOT NULL DEFAULT 1);
CREATE TABLE {AA}.rol (
  id INT AUTO_INCREMENT PRIMARY KEY, aplicacion_id INT NOT NULL, codigo VARCHAR(30) NOT NULL,
  nombre VARCHAR(100) NOT NULL, activo TINYINT(1) NOT NULL DEFAULT 1);
CREATE TABLE {AA}.rol_usuario (
  id INT AUTO_INCREMENT PRIMARY KEY, aplicacion_id INT NOT NULL, usuario VARCHAR(100) NOT NULL,
  rol_id INT NOT NULL, rol VARCHAR(30) NOT NULL, uor VARCHAR(10) NOT NULL DEFAULT '',
  fecha_inicio DATE NULL, fecha_fin DATE NULL, activo TINYINT(1) NOT NULL DEFAULT 1);
CREATE TABLE {AA}.auditoria (
  id BIGINT AUTO_INCREMENT PRIMARY KEY, fecha TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  aplicacion_id INT NOT NULL, entorno CHAR(1) NOT NULL, operacion VARCHAR(30) NOT NULL,
  usuario VARCHAR(100) NULL, uor VARCHAR(10) NULL, ip VARCHAR(45) NULL, ip_directa VARCHAR(45) NULL,
  user_agent VARCHAR(300) NULL, fichero VARCHAR(255) NULL, duracion_ms INT NULL,
  estado VARCHAR(10) NOT NULL DEFAULT 'ok', error VARCHAR(500) NULL, detalle JSON NULL);
CREATE TABLE {AA}.historial_cambio (id INT PRIMARY KEY);
CREATE TABLE {AA}.parametro (id INT PRIMARY KEY);
CREATE TABLE {AA}.clave_api (id INT PRIMARY KEY);
INSERT INTO {AA}.aplicacion (id, codigo, nombre, permite_login) VALUES
  (1, '_comu', 'Rols comuns', 0), (2, 'elecgestio', 'ElecGestió', 1), (3, 'altra', 'Altra app', 1);
INSERT INTO {AA}.rol (id, aplicacion_id, codigo, nombre, activo) VALUES
  (1, 1, 'admin', 'Administrador', 1), (2, 1, 'editor', 'Editor', 1), (3, 1, 'consulta', 'Consulta', 1),
  (4, 1, 'vell', 'Rol inactiu', 0)
"""

# usuario, rol_id, uor, fecha_inicio, fecha_fin, activo, aplicacion_id
ASSIGNACIONS = [
    ("gestor1", 2, "U010", None, None, 1, 2),
    ("admin1", 1, "U020", None, None, 1, 2),
    ("doble1", 2, "U031", None, None, 1, 2),
    ("doble1", 1, "U030", None, None, 1, 2),
    ("consulta1", 3, "U040", None, None, 1, 2),
    ("inactiu1", 2, "U050", None, None, 0, 2),
    ("futur1", 2, "U060", AVUI + timedelta(days=1), None, 1, 2),
    ("caducat1", 2, "U070", None, AVUI - timedelta(days=1), 1, 2),
    ("vigent1", 2, "", AVUI, AVUI, 1, 2),
    ("rolvell1", 4, "U080", None, None, 1, 2),
    ("altraapp1", 1, "U090", None, None, 1, 3),
]


@pytest.fixture(scope="module")
def admin_apps(admin_engine):
    with admin_engine.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {AA}"))
        c.execute(text(f"CREATE DATABASE {AA}"))
        for st in SCHEMA.split(";"):
            c.execute(text(st))
        for a in ASSIGNACIONS:
            c.execute(
                text(
                    f"INSERT INTO {AA}.rol_usuario (usuario, rol_id, rol, uor, fecha_inicio, fecha_fin, activo, "
                    "aplicacion_id) VALUES (:u, :r, '', :uor, :fi, :ff, :a, :app)"
                ),
                dict(zip(("u", "r", "uor", "fi", "ff", "a", "app"), a, strict=True)),
            )
    yield
    with admin_engine.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {AA}"))


@pytest.fixture
def settings(admin_apps):
    return Settings(ADMIN_APPS_DB=AA)


@pytest.fixture
def factory(db_url):
    engine = create_engine(db_url)
    yield lambda: Session(bind=engine)
    engine.dispose()


def _set(c, sql, **p):
    c.execute(text(sql), p)


# ------------------------------------------------------------------ roles
@pytest.mark.parametrize(
    ("usuari", "esperat"),
    [
        ("gestor1", (Role.GESTIO, "U010")),
        ("admin1", (Role.ADMIN, "U020")),
        ("doble1", (Role.ADMIN, "U030")),  # admin wins, with its own UOR
        ("vigent1", (Role.GESTIO, "")),  # dates are inclusive; empty UOR
        ("consulta1", None),
        ("inactiu1", None),
        ("futur1", None),
        ("caducat1", None),
        ("rolvell1", None),
        ("altraapp1", None),  # a role in another application does not count
        ("ningu", None),
    ],
)
def test_profile_from_admin_apps(settings, factory, usuari, esperat):
    assert AdminAppsRoles(settings, factory).perfil(usuari) == esperat


@pytest.mark.parametrize("columna", ["activo", "permite_login"])
def test_application_inactive_or_without_login_lets_nobody_in(admin_engine, settings, factory, columna):
    with admin_engine.connect() as c:
        _set(c, f"UPDATE {AA}.aplicacion SET {columna} = 0 WHERE codigo = 'elecgestio'")
    try:
        assert AdminAppsRoles(settings, factory).perfil("admin1") is None
    finally:
        with admin_engine.connect() as c:
            _set(c, f"UPDATE {AA}.aplicacion SET {columna} = 1 WHERE codigo = 'elecgestio'")


def test_admin_apps_unreachable_is_auth_unavailable(factory):
    roles = AdminAppsRoles(Settings(ADMIN_APPS_DB="no_existeix_it"), factory)
    with pytest.raises(AuthUnavailable):
        roles.perfil("admin1")


def test_schema_name_is_validated():
    with pytest.raises(ValueError):
        AdminAppsRoles(Settings(ADMIN_APPS_DB="admin_apps; DROP DATABASE x"))


# ------------------------------------------------------------------ access log (local auditoria)
def _accessos(conn):
    return conn.execute(text("SELECT * FROM auditoria WHERE recurso = 'sessio' ORDER BY id")).mappings().all()


def _savepoint(conn):
    return lambda: Session(bind=conn, join_transaction_mode="create_savepoint")


def test_access_row_with_every_field(conn):
    AccessLog(_savepoint(conn)).write(
        Acces(
            "LOGIN",
            "gestor1",
            uor="U010",
            ip="192.0.2.1",
            ip_directa="198.51.100.2",
            user_agent="N" * 400,
            duracion_ms=120,
            detalle={"rol": "gestio"},
        )
    )
    (r,) = _accessos(conn)
    assert (r["accion"], r["usuario"], r["uor"], r["ip"], len(r["user_agent"])) == (
        "LOGIN",
        "gestor1",
        "U010",
        "192.0.2.1",
        300,
    )
    detall = json.loads(r["valor_nuevo"])
    assert detall == {"rol": "gestio", "estat": "ok", "ip_directa": "198.51.100.2", "duracio_ms": 120}


def test_invalid_account_is_stored_as_invalid(conn):
    AccessLog(_savepoint(conn)).write(Acces("LOGIN_FALLIT", None, estado="error", error="credencials"))
    (r,) = _accessos(conn)
    assert (r["usuario"], r["motivo"]) == ("(invàlid)", "credencials")


def test_access_log_failure_never_raises():
    def broken():
        raise RuntimeError("bd caiguda")

    AccessLog(broken).write(Acces("LOGIN_FALLIT", None, estado="error"))


def test_password_never_reaches_the_access_log(conn, settings, factory):
    """The full login over HTTP with the real roles database and the real access log; the login API is
    simulated."""
    import httpx

    from elecgestio_api.auth.authenticator import Authenticator
    from elecgestio_api.auth.login_api import LoginApiClient
    from tests.fakes import FakeLoginApi

    app = create_app()
    app.state.authenticator = Authenticator(
        LoginApiClient(settings, transport=httpx.MockTransport(FakeLoginApi())),
        AdminAppsRoles(settings, factory),
    )
    app.state.access_log = AccessLog(_savepoint(conn))
    with TestClient(app, base_url="https://testserver") as c:
        for user, pwd, code in (
            ("gestor1", PASSWORD, 200),
            ("gestor1", PASSWORD + "x", 401),
            ("consulta1", PASSWORD, 403),
            (PASSWORD, PASSWORD, 401),
        ):
            c.cookies.clear()
            r = c.post("/api/v1/auth/login", json={"usuari": user, "contrasenya": pwd})
            assert r.status_code == code
    rows = _accessos(conn)
    assert [(r["accion"], r["usuario"], r["motivo"]) for r in rows] == [
        ("LOGIN", "gestor1", None),
        ("LOGIN_FALLIT", "gestor1", "credencials"),
        ("ACCES_DENEGAT", "consulta1", "sense_rol"),
        ("LOGIN_FALLIT", "(invàlid)", "credencials"),
    ]
    assert rows[0]["uor"] == "U010" and rows[0]["correlation_id"]
    dumped = repr(rows)
    assert PASSWORD not in dumped and PASSWORD_B64 not in dumped


# ------------------------------------------------------------------ query log
def test_query_log_rows_and_window(conn, settings):
    registre = RegistreConsultes(
        settings, lambda: Session(bind=conn, join_transaction_mode="create_savepoint")
    )
    fila = {
        "usuario": "gestor1",
        "rol": "gestio",
        "uor": "U010",
        "tipo": "mesa",
        "recurso": "/api/v1/gestio/meses/7",
        "id_recurso": "7",
        "filtros": {"districte": "1"},
        "resultado": 200,
        "n_registros": None,
        "ip": "192.0.2.1",
        "user_agent": "Prova",
        "correlation_id": "c1",
    }
    assert registre.registra(dict(fila)) is True
    assert registre.registra(dict(fila)) is False  # refresh within 5 min
    registre._clock = lambda: 10**9  # 5 min later
    assert registre.registra(dict(fila)) is True
    n = conn.execute(text("SELECT COUNT(*) FROM registre_consultes WHERE usuario = 'gestor1'")).scalar()
    assert n == 2


def test_purge_event_deletes_only_rows_older_than_two_years(conn):
    ev = conn.execute(
        text(
            "SELECT EVENT_DEFINITION, INTERVAL_VALUE, INTERVAL_FIELD, STATUS FROM information_schema.EVENTS "
            "WHERE EVENT_SCHEMA = :s AND EVENT_NAME = 'ev_purga_registre_consultes'"
        ),
        {"s": TEST_DB},
    ).one()
    assert (ev.INTERVAL_VALUE, ev.INTERVAL_FIELD, ev.STATUS) == ("1", "DAY", "ENABLED")
    for dies in (800, 729, 1):
        conn.execute(
            text(
                "INSERT INTO registre_consultes (ts, usuario, rol, tipo, recurso, resultado) "
                "VALUES (NOW(3) - INTERVAL :d DAY, 'purga1', 'gestio', 'mesa', '/x', 200)"
            ),
            {"d": dies},
        )
    conn.execute(text(ev.EVENT_DEFINITION))  # what the scheduler runs every day
    restants = conn.execute(
        text("SELECT DATEDIFF(NOW(), ts) FROM registre_consultes WHERE usuario = 'purga1' ORDER BY ts")
    ).scalars()
    assert list(restants) == [729, 1]


# ------------------------------------------------------------------ permissions
def _grants_sql(name, replacements):
    sql = (REPO_DIR / "db" / name).read_text(encoding="utf-8")
    sql = re.sub(r"<IP_[A-Z_]+>", "%", sql)
    for a, b in replacements:
        sql = sql.replace(a, b)
    out = [s.strip() for s in re.sub(r"--[^\n]*", "", sql).split(";") if s.strip()]
    return [s for s in out if not s.upper().startswith(("CREATE USER", "CREATE OR REPLACE"))]


@pytest.fixture(scope="module")
def api_engine(admin_engine, db_url, admin_apps):
    if not (REPO_DIR / "db").is_dir():  # the DBA scripts are internal and not part of every copy
        pytest.skip("db/ is not available in this copy")
    user = "elecgestio_api"
    with admin_engine.connect() as c:
        c.execute(text(f"DROP USER IF EXISTS '{user}'@'%'"))
        c.execute(text(f"CREATE USER '{user}'@'%' IDENTIFIED BY 'test-only-{user}'"))
        for st in _grants_sql("10_grants.sql", [("elecgestio.", f"{TEST_DB}.")]) + _grants_sql(
            "11_grants_admin_apps.sql", [("admin_apps.", f"{AA}.")]
        ):
            c.execute(text(st))
    engine = create_engine(db_url.set(username=user, password=f"test-only-{user}"))
    yield engine
    engine.dispose()
    with admin_engine.connect() as c:
        c.execute(text(f"DROP USER IF EXISTS '{user}'@'%'"))


def test_api_only_inserts_and_reads_registre_consultes(api_engine):
    with api_engine.connect() as c:
        c.execute(
            text(
                "INSERT INTO registre_consultes (usuario, rol, tipo, recurso, resultado) VALUES ('t','gestio','x','/y',200)"
            )
        )
        assert c.execute(text("SELECT COUNT(*) FROM registre_consultes")).scalar() >= 1
        for st in ("UPDATE registre_consultes SET usuario = 'z'", "DELETE FROM registre_consultes"):
            with pytest.raises((OperationalError, ProgrammingError)):
                c.execute(text(st))
        c.rollback()


def test_api_only_reads_roles_in_admin_apps(api_engine):
    with api_engine.connect() as c:
        for t in ("aplicacion", "rol", "rol_usuario"):
            c.execute(text(f"SELECT COUNT(*) FROM {AA}.{t}"))
        forbidden = [
            f"INSERT INTO {AA}.auditoria (aplicacion_id, entorno, operacion) VALUES (2, 'P', 'login')",
            f"SELECT * FROM {AA}.auditoria",
            f"UPDATE {AA}.rol_usuario SET activo = 1",
            f"INSERT INTO {AA}.rol_usuario (aplicacion_id, usuario, rol_id, rol) VALUES (2, 'x', 1, 'admin')",
            f"SELECT * FROM {AA}.historial_cambio",
            f"SELECT * FROM {AA}.parametro",
            f"SELECT * FROM {AA}.clave_api",
        ]
        for st in forbidden:
            with pytest.raises((OperationalError, ProgrammingError)):
                c.execute(text(st))
        c.rollback()


# ------------------------------------------------------------------ «Auditoria» screen
@pytest.fixture
def http(conn):
    db = Session(bind=conn, join_transaction_mode="create_savepoint")
    app = create_app()
    admin = SessionUser("admin1", "Admin Prova", Role.ADMIN, "jti", "csrf", 0, 0, "U020")

    def as_admin(request: Request):
        request.state.user = admin
        return admin

    app.dependency_overrides[require_admin] = as_admin
    app.dependency_overrides[get_session] = lambda: db
    app.state.registre_consultes = RegistreConsultes(
        get_settings(), lambda: Session(bind=conn, join_transaction_mode="create_savepoint")
    )
    with TestClient(app, base_url="https://testserver") as c:
        yield c
    db.close()


@pytest.fixture
def dades_auditoria(conn):
    for i in range(30):
        conn.execute(
            text(
                "INSERT INTO registre_consultes (ts, usuario, rol, tipo, recurso, id_recurso, resultado, filtros) "
                "VALUES (NOW(3) - INTERVAL :d DAY, :u, 'gestio', :t, '/api/v1/gestio/meses/1', '1', :r, "
                "JSON_OBJECT('districte', '=1+1'))"
            ),
            {
                "d": i,
                "u": "gestor1" if i % 2 else "gestor2",
                "t": "mesa" if i % 3 else "llista_meses",
                "r": 403 if i == 4 else 200,
            },
        )
    conn.execute(
        text(
            "INSERT INTO auditoria (usuario, accion, recurso, id_recurso, valor_anterior, valor_nuevo) VALUES "
            "('gestor1', 'VOTS', 'mesa', '1', JSON_OBJECT('nulos', 1), JSON_OBJECT('nulos', 2))"
        )
    )
    conn.execute(
        text(
            "INSERT INTO auditoria (usuario, accion, recurso, motivo, ip) VALUES "
            "('gestor1', 'LOGIN', 'sessio', NULL, '192.0.2.1'), "
            "('gestor1', 'LOGIN_FALLIT', 'sessio', 'credencials', '192.0.2.1'), "
            "('gestor2', 'LOGOUT', 'sessio', NULL, '192.0.2.2')"
        )
    )


def test_consultes_tab_filters_and_pages(http, dades_auditoria):
    r = http.get("/api/v1/admin/auditoria/consultes", params={"usuari": "gestor1", "mida": 5})
    body = r.json()
    assert r.status_code == 200 and body["total"] == 15 and len(body["items"]) == 5
    assert body["items"][0]["filtros"] == {"districte": "=1+1"}
    r = http.get("/api/v1/admin/auditoria/consultes", params={"resultat": "error"})
    assert [i["resultado"] for i in r.json()["items"]] == [403]
    desde = (AVUI - timedelta(days=9)).isoformat()
    r = http.get(
        "/api/v1/admin/auditoria/consultes",
        params={"des_de": desde, "tipus": "mesa", "fins_a": AVUI.isoformat()},
    )
    assert r.json()["total"] == 6  # days 1,2,4,5,7,8 (not multiples of 3)


def test_canvis_and_accessos_tabs(http, dades_auditoria):
    (canvi,) = http.get("/api/v1/admin/auditoria/canvis", params={"usuari": "gestor1"}).json()["items"]
    assert canvi["accion"] == "VOTS" and canvi["valor_nuevo"] == {"nulos": 2}  # never the accesses
    acc = http.get("/api/v1/admin/auditoria/accessos", params={"usuari": "GESTOR1"}).json()
    assert [i["accion"] for i in acc["items"]] == ["LOGIN_FALLIT", "LOGIN"]  # never the changes
    err = http.get("/api/v1/admin/auditoria/accessos", params={"resultat": "error"}).json()["items"]
    assert [i["motivo"] for i in err] == ["credencials"]
    per_ip = http.get("/api/v1/admin/auditoria/accessos", params={"recurs": "192.0.2.2"}).json()["items"]
    assert [i["accion"] for i in per_ip] == ["LOGOUT"]


def test_csv_export_is_safe_and_logged(http, conn, dades_auditoria):
    r = http.get("/api/v1/admin/auditoria/consultes", params={"format": "csv", "usuari": "gestor2"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.text.lstrip("﻿").strip().split("\r\n")
    assert lines[0].startswith("id;ts;usuario") and len(lines) == 16
    row = conn.execute(
        text("SELECT tipo, id_recurso, filtros, n_registros FROM registre_consultes WHERE usuario = 'admin1'")
    ).one()
    assert row.tipo == "auditoria" and row.id_recurso == "consultes" and row.n_registros == 15
    assert '"format": "csv"' in row.filtros


def test_user_timeline_mixes_the_three_sources(http, dades_auditoria):
    body = http.get("/api/v1/admin/auditoria/usuari/gestor1").json()
    fonts = {i["font"] for i in body["items"]}
    assert fonts == {"accessos", "consultes", "canvis"}
    ts = [i["ts"] for i in body["items"]]
    assert ts == sorted(ts, reverse=True)
