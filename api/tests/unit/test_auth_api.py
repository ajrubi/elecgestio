# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""API tests for login, session, CSRF, brute force and authorization."""

import io
import logging
import re
import time
from http.cookies import SimpleCookie

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from elecgestio_api.auth import deps
from elecgestio_api.auth.identity import Role
from elecgestio_api.auth.session import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE
from elecgestio_api.db.session import get_session
from elecgestio_api.main import create_app
from tests.fakes import (
    PASSWORD,
    PASSWORD_B64,
    FakeLoginApi,
    FakeRoles,
    ListAccessLog,
    make_authenticator,
)

SECRET = "test-only-secret-0123456789abcdefghijklmnop"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class FakeDb:
    """Stand-in for a SQLAlchemy session: no database in unit tests."""

    def scalars(self, stmt):
        return []

    def scalar(self, stmt):
        return None

    def close(self):
        pass


@pytest.fixture
def app():
    application = create_app()
    application.state.login_api = FakeLoginApi()
    application.state.roles = FakeRoles()
    application.state.authenticator = make_authenticator(application.state.login_api, application.state.roles)
    application.state.access_log = ListAccessLog()
    application.dependency_overrides[get_session] = lambda: FakeDb()
    return application


@pytest.fixture
def client(app):
    # https: the cookies are Secure and would not be sent back over http.
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def login(client, user="gestor1", password=PASSWORD, ip="192.0.2.1"):
    return client.post(
        "/api/v1/auth/login",
        json={"usuari": user, "contrasenya": password},
        headers={"X-Forwarded-For": f"{ip}, 198.51.100.2"},
    )


def set_cookie_headers(response) -> dict[str, str]:
    out = {}
    for raw in response.headers.get_list("set-cookie"):
        name = raw.split("=", 1)[0]
        out[name] = raw
    return out


def accessos(app) -> list[tuple[str | None, str, str]]:
    return [(r.usuario, r.operacion, r.estado) for r in app.state.access_log.rows]


# ------------------------------------------------------------------ login
@pytest.mark.parametrize(
    ("user", "rol", "uor"),
    [("gestor1", "gestio", "U010"), ("admin1", "admin", "U020"), ("doble1", "admin", "U030")],
)
def test_login_ok(client, app, user, rol, uor):
    r = login(client, user)
    assert r.status_code == 200
    body = r.json()
    assert body["usuari"] == user and body["rol"] == rol and body["uor"] == uor and body["nom"]
    row = app.state.access_log.rows[-1]
    assert (row.usuario, row.operacion, row.estado, row.uor) == (user, "LOGIN", "ok", uor)
    assert row.detalle == {"rol": rol}
    assert row.ip == "192.0.2.1" and row.duracion_ms is not None and row.ip_directa


def test_domain_forms_of_the_user_are_normalised(client, app):
    for raw in ("EXEMPLE\\Gestor1", "GESTOR1@example.org"):
        client.cookies.clear()
        assert login(client, raw).json()["usuari"] == "gestor1"
    assert {b["usuario"] for b in app.state.login_api.bodies} == {"gestor1"}


def test_api_login_request_format(client, app):
    login(client)
    assert app.state.login_api.bodies[-1] == {"usuario": "gestor1", "password": PASSWORD_B64, "entorno": "P"}


def test_cookie_flags(client):
    cookies = set_cookie_headers(login(client))
    session = cookies[SESSION_COOKIE].lower()
    for flag in ("httponly", "secure", "samesite=strict", "path=/", "max-age="):
        assert flag in session
    assert "domain=" not in session
    csrf = cookies[CSRF_COOKIE].lower()
    assert "secure" in csrf and "samesite=strict" in csrf
    assert "httponly" not in csrf  # the SPA must read it


@pytest.mark.parametrize("user", ["cap1", "consulta1"])
def test_user_without_role_is_denied(client, app, user):
    r = login(client, user)
    assert r.status_code == 403
    assert "Accés denegat" in r.json()["detail"]
    assert SESSION_COOKIE not in set_cookie_headers(r)
    assert (user, "ACCES_DENEGAT", "error") in accessos(app)
    assert app.state.access_log.rows[-1].error == "sense_rol"


def test_wrong_password_and_unknown_user_look_the_same(client, app):
    r1 = login(client, "gestor1", "dolenta")
    r2 = login(client, "ningu", PASSWORD)
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()
    assert ("gestor1", "LOGIN_FALLIT", "error") in accessos(app)
    assert app.state.access_log.rows[-1].error == "credencials"
    assert app.state.roles.calls == 0  # admin_apps is only asked after a good password


def test_invalid_username_is_401_without_calling_the_api(client, app):
    r = login(client, "*)(uid=*")
    assert r.status_code == 401
    assert app.state.login_api.calls == 0
    assert (None, "LOGIN_FALLIT", "error") in accessos(app)


@pytest.mark.parametrize("mode", ["status_text", "no_auth", "not_json", "redirect", "huge"])
def test_anything_but_status_true_is_a_failed_login(client, app, mode):
    app.state.login_api.mode = mode
    r = login(client)
    assert r.status_code == 401
    assert SESSION_COOKIE not in set_cookie_headers(r)


@pytest.mark.parametrize("mode", ["down", "http500"])
def test_api_login_down_is_503(client, app, mode):
    app.state.login_api.mode = mode
    r = login(client)
    assert r.status_code == 503
    assert "No es pot validar" in r.json()["detail"]
    assert app.state.access_log.rows[-1].operacion == "LOGIN_FALLIT"


def test_admin_apps_down_is_503(client, app):
    app.state.roles.down = True
    r = login(client)
    assert r.status_code == 503
    assert app.state.access_log.rows[-1].error == "admin_apps_no_disponible"


def test_api_message_is_never_shown(client, app):
    r = login(client, "gestor1", "dolenta")
    assert "LDAP" not in r.text and "Credencials" not in r.text


def test_sixth_failed_attempt_is_blocked_per_user(client, app):
    for i in range(5):
        assert login(client, "gestor1", "dolenta", ip=f"10.0.1.{i}").status_code == 401
    r = login(client, "gestor1", PASSWORD, ip="192.0.2.99")  # even with the right password
    assert r.status_code == 429
    assert ("gestor1", "BLOQUEIG", "error") in accessos(app)
    blocked_unknown = [login(client, "ningu", "x", ip=f"10.0.2.{i}") for i in range(6)]
    assert blocked_unknown[-1].status_code == 429
    # Same message whether the account exists or not.
    assert r.json() == blocked_unknown[-1].json()


def test_failed_attempts_are_limited_per_ip(client):
    for i in range(5):
        assert login(client, f"usuari{i}", "dolenta", ip="192.0.2.3").status_code == 401
    assert login(client, "gestor1", PASSWORD, ip="192.0.2.3").status_code == 429
    assert login(client, "gestor1", PASSWORD, ip="192.0.2.4").status_code == 200


def test_validation_errors_never_echo_the_password(client):
    secret = "Z" * 300 + PASSWORD
    r = client.post("/api/v1/auth/login", json={"usuari": "gestor1", "contrasenya": secret})
    assert r.status_code == 422
    assert PASSWORD not in r.text


def test_password_never_in_traces_responses_or_access_log(app, client):
    buf = io.StringIO()
    logging.getLogger().handlers[0].setStream(buf)
    texts = [
        login(client).text,  # ok
        login(client, "gestor1", PASSWORD + "x").text,  # wrong
        login(client, "cap1").text,  # denied
        login(client, PASSWORD).text,  # password typed in the user field
        client.post(
            "/api/v1/auth/login", json={"usuari": "gestor1", "contrasenya": "Z" * 300 + PASSWORD}
        ).text,
    ]
    app.state.login_api.mode = "down"
    texts.append(login(client).text)
    out = buf.getvalue() + "".join(texts) + repr(app.state.access_log.rows)
    assert out.count('"operation": "auth.login"') >= 4  # traces were produced
    for secret in (PASSWORD, PASSWORD_B64, "token-que-no-s-ha-de-guardar", "exemple.invalid", "G_Altres"):
        assert secret not in out


# ------------------------------------------------------------------ session
def test_session_endpoint(client):
    assert client.get("/api/v1/auth/sessio").status_code == 401
    login(client, "admin1")
    r = client.get("/api/v1/auth/sessio")
    assert r.status_code == 200
    assert r.json()["rol"] == "admin"


def _token(claims_override=None, secret=SECRET):
    now = int(time.time())
    claims = {
        "sub": "gestor1",
        "rol": "gestio",
        "nom": "Gestor Prova",
        "uor": "U010",
        "iat": now,
        "exp": now + 1800,
        "jti": "jti-prova",
        "auth_time": now,
        "csrf": "csrf-prova",
    }
    claims.update(claims_override or {})
    return jwt.encode(claims, secret, algorithm="HS256")


@pytest.mark.parametrize(
    "token",
    [
        _token({"exp": int(time.time()) - 5}),  # expired
        _token({"rol": "admin"}, secret="secret-de-l-atacant-0123456789abcdef"),  # forged
        _token()[:-3] + "abc",  # signature tampered
        "no-es-un-jwt",
    ],
)
def test_expired_or_manipulated_jwt_is_401(client, token):
    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/v1/auth/sessio").status_code == 401


def test_sliding_renewal_sets_a_new_cookie(client):
    now = int(time.time())
    client.cookies.set(SESSION_COOKIE, _token({"iat": now - 1500, "exp": now + 300, "auth_time": now - 1500}))
    r = client.get("/api/v1/auth/sessio")
    assert r.status_code == 200
    new = SimpleCookie(set_cookie_headers(r)[SESSION_COOKIE])[SESSION_COOKIE].value
    claims = jwt.decode(new, SECRET, algorithms=["HS256"])
    assert claims["exp"] >= now + 1790 and claims["jti"] == "jti-prova"


def _about_to_expire(client, **claims):
    now = int(time.time())
    client.cookies.set(
        SESSION_COOKIE, _token({"iat": now - 1500, "exp": now + 300, "auth_time": now - 1500, **claims})
    )


def test_renewal_reads_the_role_again(client, app):
    app.state.roles.profiles["gestor1"] = (Role.ADMIN, "U077")
    _about_to_expire(client)
    r = client.get("/api/v1/auth/sessio")
    assert r.status_code == 200 and r.json()["rol"] == "admin" and r.json()["uor"] == "U077"


def test_renewal_without_role_revokes_the_session(client, app):
    del app.state.roles.profiles["gestor1"]
    _about_to_expire(client)
    assert client.get("/api/v1/auth/sessio").status_code == 401
    assert ("gestor1", "SESSIO_REVOCADA", "ok") in accessos(app)
    # The jti is revoked: the same token is rejected even if the role comes back.
    app.state.roles.profiles["gestor1"] = (Role.GESTIO, "U010")
    assert client.get("/api/v1/auth/sessio").status_code == 401


def test_renewal_with_admin_apps_down_keeps_the_current_token(client, app):
    app.state.roles.down = True
    _about_to_expire(client)
    r = client.get("/api/v1/auth/sessio")
    assert r.status_code == 200
    assert SESSION_COOKIE not in set_cookie_headers(r)  # not renewed


def test_no_admin_apps_query_while_the_session_is_fresh(client, app):
    login(client)
    calls = app.state.roles.calls
    client.get("/api/v1/auth/sessio")
    assert app.state.roles.calls == calls


def test_logout_requires_csrf_and_revokes(client, app):
    login(client)
    token = client.cookies.get(SESSION_COOKIE)
    csrf = client.cookies.get(CSRF_COOKIE)
    assert client.post("/api/v1/auth/logout").status_code == 403
    assert client.post("/api/v1/auth/logout", headers={CSRF_HEADER: "dolent"}).status_code == 403
    r = client.post("/api/v1/auth/logout", headers={CSRF_HEADER: csrf})
    assert r.status_code == 204
    assert ("gestor1", "LOGOUT", "ok") in accessos(app)
    # The old token no longer works, even if someone kept it.
    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/v1/auth/sessio").status_code == 401


# ------------------------------------------------------------------ authorization on every route
def _routes(app, prefix):
    """(method, path) of every operation in the OpenAPI table under `prefix`, path params = 1."""
    out = []
    for path, ops in app.openapi()["paths"].items():
        if path.startswith(prefix):
            concrete = re.sub(r"\{[^}]+\}", "1", path)
            out.extend((m.upper(), concrete) for m in ops)
    return out


# Routes hidden from the OpenAPI table on purpose, checked as well.
HIDDEN_ADMIN = [("GET", "/api/v1/admin/openapi.json")]


def test_there_are_admin_routes_to_check(app):
    assert _routes(app, "/api/v1/admin/")


@pytest.mark.parametrize(("method", "path"), _routes(create_app(), "/api/v1/admin/") + HIDDEN_ADMIN)
def test_every_admin_route_is_403_for_gestio_and_401_anonymous(client, method, path):
    assert client.request(method, path).status_code == 401
    login(client, "gestor1")
    headers = {CSRF_HEADER: client.cookies.get(CSRF_COOKIE)}
    assert client.request(method, path, headers=headers).status_code == 403


@pytest.mark.parametrize(("method", "path"), _routes(create_app(), "/api/v1/admin/") + HIDDEN_ADMIN)
def test_every_admin_route_is_allowed_for_admin(app, method, path):
    # No database in unit tests: the handler may fail later (500); here only authorization matters.
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        login(c, "admin1")
        headers = {CSRF_HEADER: c.cookies.get(CSRF_COOKIE)}
        assert c.request(method, path, headers=headers).status_code not in (401, 403)


def test_there_are_gestio_routes_to_check(app):
    assert _routes(app, "/api/v1/gestio/")


@pytest.mark.parametrize(("method", "path"), _routes(create_app(), "/api/v1/gestio/"))
@pytest.mark.parametrize("usuari", ["gestor1", "admin1"])
def test_every_gestio_route_is_401_anonymous_and_allowed_for_both_profiles(app, method, path, usuari):
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as c:
        assert c.request(method, path).status_code == 401
        login(c, usuari)
        headers = {CSRF_HEADER: c.cookies.get(CSRF_COOKIE)}
        assert c.request(method, path, headers=headers).status_code not in (401, 403)


@pytest.mark.parametrize(
    ("method", "path"),
    [(m, p) for m, p in _routes(create_app(), "/api/v1/") if m in UNSAFE and p != "/api/v1/auth/login"],
)
def test_csrf_is_mandatory_on_every_write(client, method, path):
    login(client, "admin1")
    assert client.request(method, path).status_code == 403


def test_openapi_only_for_admin(client):
    login(client, "admin1")
    r = client.get("/api/v1/admin/openapi.json")
    assert r.status_code == 200
    assert "/api/v1/auth/login" in r.json()["paths"]


# ------------------------------------------------------------------ convocatòria vigent
def test_gestio_only_on_vigent_convocatoria(app, monkeypatch):
    monkeypatch.setattr(deps, "vigent_convocatoria_id", lambda db: 7)

    @app.get("/api/v1/gestio/convocatories/{convocatoria_id}/prova")
    def prova(convocatoria_id: int = Depends(deps.require_convocatoria_vigent)):
        return {"id": convocatoria_id}

    with TestClient(app, base_url="https://testserver") as c:
        login(c, "gestor1")
        assert c.get("/api/v1/gestio/convocatories/7/prova").status_code == 200
        r = c.get("/api/v1/gestio/convocatories/8/prova")
        assert r.status_code == 403 and "vigent" in r.json()["detail"]
        c.cookies.clear()
        login(c, "admin1")
        assert c.get("/api/v1/gestio/convocatories/8/prova").status_code == 200
