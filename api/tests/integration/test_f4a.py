# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: participació module.

Reuses the synthetic convocatòria of test_f3 (90 mesas, no personal data). Every test runs inside a
transaction that is rolled back at the end.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.deps import require_gestio
from elecgestio_api.auth.identity import Role
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.domain.errors import Conflict, InvalidData, NotFound
from elecgestio_api.main import create_app
from elecgestio_api.services import Ctx
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import inicializaciones as ini
from elecgestio_api.services import participacio as svc
from tests.integration import test_f3 as f3

pytestmark = pytest.mark.mysql

# Fixtures shared with test_f3 (synthetic census, colleges, parties, convocatòria after steps 1-6).
db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada


@pytest.fixture
def gestor(db):
    """Context of a gestió operator (the services do not depend on the profile; the routers do)."""
    return Ctx(db=db, usuario="gestor1", auditor=Auditor())


@pytest.fixture
def proves(ctx, db, conn, preparada):
    """Participació in PROVES; the escrutini stays in PREPARACIO (the modules are independent)."""
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "PROVES")
    db.flush()
    return preparada


def _mesas(conn, conv_id, n=3):
    return (
        conn.execute(
            text("SELECT id, censo, version FROM mesa WHERE convocatoria_id = :c ORDER BY id LIMIT :n"),
            {"c": conv_id, "n": n},
        )
        .mappings()
        .all()
    )


def _fila(conn, mesa_id):
    return (
        conn.execute(
            text(
                "SELECT abierta, avance1, avance2, avance3, total_votos, blancos, comunicada, version "
                "FROM mesa WHERE id = :m"
            ),
            {"m": mesa_id},
        )
        .mappings()
        .one()
    )


# ------------------------------------------------------------------ llista i resum
def test_list_and_summary(gestor, db, conn, proves):
    ms = _mesas(conn, proves.id, 3)
    svc.guardar(gestor, ms[0]["id"], version=ms[0]["version"], abierta=True, avanc1=10)
    svc.guardar(gestor, ms[1]["id"], version=ms[1]["version"], abierta=True, avanc1=20, avanc2=30)
    db.flush()
    r = svc.listar(gestor)
    assert r["convocatoria"]["codigo"] == "C2099" and r["convocatoria"]["dades_de_prova"]
    assert r["convocatoria"]["entrada_participacio"] and len(r["meses"]) == 90
    assert r["resum"]["meses"] == 90 and r["resum"]["obertes"] == 2
    a1, a2, a3 = r["resum"]["avancos"]
    assert (a1["meses_informades"], a1["votants"], a1["pct_meses"]) == (2, 30, round(200 / 90, 1))
    assert (a2["meses_informades"], a2["votants"], a3["meses_informades"]) == (1, 30, 0)
    assert a1["cens_informades"] == ms[0]["censo"] + ms[1]["censo"]

    obertes = svc.listar(gestor, estat="obertes")
    assert [m["id"] for m in obertes["meses"]] == [ms[0]["id"], ms[1]["id"]]
    assert obertes["resum"]["meses"] == 90  # the summary always counts the whole convocatòria
    assert len(svc.listar(gestor, estat="tancades")["meses"]) == 88
    d1 = svc.listar(gestor, districte=1)["meses"]
    assert len(d1) == f3.MESAS_POR_DISTRITO[1] and {m["distrito"] for m in d1} == {1}
    assert {m["seccion"] for m in svc.listar(gestor, districte=1, seccio=2)["meses"]} == {2}


def test_rows_carry_college_and_scrutiny_read_only(gestor, db, conn, proves):
    """Polling station name, scrutinised flag and total of voters, read only."""
    m = _mesas(conn, proves.id, 1)[0]
    nom = conn.execute(
        text("SELECT c.nombre FROM mesa m JOIN colegio c ON c.id = m.colegio_id WHERE m.id = :m"),
        {"m": m["id"]},
    ).scalar_one()
    votants = min(5, m["censo"])
    conn.execute(
        text("UPDATE mesa SET comunicada = 1, total_votantes = :v WHERE id = :m"),
        {"v": votants, "m": m["id"]},
    )
    db.expire_all()
    fila = next(x for x in svc.listar(gestor)["meses"] if x["id"] == m["id"])
    assert (fila["colegio"], fila["escrutada"], fila["total_votantes"]) == (nom, True, votants)
    altra = next(x for x in svc.listar(gestor)["meses"] if x["id"] != m["id"])
    assert (altra["escrutada"], altra["total_votantes"]) == (False, None) and altra["colegio"]
    assert svc.obtener(gestor, m["id"])["colegio"] == nom
    # saving the advances returns the same read-only data, and never writes it
    r = svc.guardar(gestor, m["id"], version=m["version"], abierta=True, avanc1=1)
    assert (r["colegio"], r["escrutada"], r["total_votantes"]) == (nom, True, votants)
    audit = conn.execute(text("SELECT valor_nuevo FROM auditoria WHERE accion = 'AVANCOS'")).scalar_one()
    assert "escrutada" not in audit and "colegio" not in audit


def test_no_vigent_convocatoria(gestor, conn):
    conn.execute(text("UPDATE convocatoria SET vigente = 0"))
    with pytest.raises(NotFound):
        svc.listar(gestor)


# ------------------------------------------------------------------ desar
def test_save_advances_and_audit(gestor, db, conn, proves):
    m = _mesas(conn, proves.id, 1)[0]
    r = svc.guardar(gestor, m["id"], version=m["version"], abierta=True, avanc1=125, avanc2=125)
    db.flush()
    assert (r["abierta"], r["avance1"], r["avance2"], r["avance3"]) == (True, 125, 125, 0)
    assert r["version"] == m["version"] + 1
    row = conn.execute(
        text("SELECT usuario, valor_anterior, valor_nuevo FROM auditoria WHERE accion = 'AVANCOS'")
    ).one()
    assert row.usuario == "gestor1"
    assert '"avance1": 125' in row.valor_nuevo and '"avance3"' not in row.valor_nuevo  # only what changed
    # Saving the same values again: no new version and no new audit row.
    r2 = svc.guardar(gestor, m["id"], version=r["version"], abierta=True, avanc1=125)
    assert r2["version"] == r["version"]
    assert conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'AVANCOS'")).scalar() == 1


def test_advance_equal_to_the_census_is_allowed_and_above_is_not(gestor, db, conn, proves):
    m = _mesas(conn, proves.id, 1)[0]
    r = svc.guardar(gestor, m["id"], version=m["version"], avanc1=10, avanc2=20, avanc3=m["censo"])
    assert r["avance3"] == m["censo"]
    with pytest.raises(InvalidData) as exc:
        svc.guardar(gestor, m["id"], version=r["version"], avanc3=m["censo"] + 1)
    assert exc.value.detail["codis"] == {"avanc3": "AVANC_SUPERA_CENS"}
    with pytest.raises(InvalidData) as exc:
        svc.guardar(gestor, m["id"], version=r["version"], avanc2=5)
    assert exc.value.detail["codis"] == {"avanc2": "AVANC_MENOR_ANTERIOR"}
    assert _fila(conn, m["id"])["avance3"] == m["censo"]  # nothing changed


def test_two_advances(gestor, ctx, db, conn, proves):
    conn.execute(
        text("UPDATE convocatoria SET num_avances = 2, hora_avance3 = NULL WHERE id = :c"), {"c": proves.id}
    )
    db.expire_all()
    m = _mesas(conn, proves.id, 1)[0]
    r = svc.guardar(gestor, m["id"], version=m["version"], avanc1=50, avanc2=80)
    assert r["avance3"] == 80
    r = svc.guardar(gestor, m["id"], version=r["version"], avanc2=90, avanc3=1)  # avanç 3 ignored
    assert (r["avance2"], r["avance3"]) == (90, 90)
    assert len(svc.listar(gestor)["resum"]["avancos"]) == 2


def test_stale_version_is_a_conflict(gestor, db, conn, proves):
    m = _mesas(conn, proves.id, 1)[0]
    svc.guardar(gestor, m["id"], version=m["version"], avanc1=10)  # operator A
    db.flush()
    with pytest.raises(Conflict) as exc:  # operator B still has the old version on screen
        svc.guardar(gestor, m["id"], version=m["version"], avanc1=99)
    assert exc.value.detail["codi"] == "VERSIO_OBSOLETA"
    assert exc.value.detail["mesa"]["avance1"] == 10
    assert _fila(conn, m["id"])["avance1"] == 10  # nothing is lost silently


@pytest.mark.parametrize(("participacio", "escrutini"), [("PREPARACIO", "OBERTA"), ("TANCADA", "PROVES")])
def test_only_with_the_participacio_module_in_proves_or_oberta(
    gestor, db, conn, preparada, participacio, escrutini
):
    f3._estats(conn, preparada.id, participacio, escrutini)
    db.expire_all()
    m = _mesas(conn, preparada.id, 1)[0]
    with pytest.raises(Conflict) as exc:
        svc.guardar(gestor, m["id"], version=m["version"], avanc1=10)
    assert exc.value.detail["codi"] == "MODUL_NO_OBERT"
    assert not svc.listar(gestor)["convocatoria"]["entrada_participacio"]  # reading is still allowed


def test_participacio_open_and_escrutini_closed(gestor, db, conn, preparada):
    f3._estats(conn, preparada.id, "OBERTA", "TANCADA")
    db.expire_all()
    m = _mesas(conn, preparada.id, 1)[0]
    r = svc.guardar(gestor, m["id"], version=m["version"], abierta=True, avanc1=10)
    assert r["avance1"] == 10 and not svc.listar(gestor)["convocatoria"]["dades_de_prova"]


def test_independent_of_the_scrutiny(gestor, db, conn, proves):
    """Advances never look at the votes, and saving them never touches the scrutiny."""
    m = _mesas(conn, proves.id, 1)[0]
    conn.execute(
        text("UPDATE mesa SET total_votos = :t, blancos = 3, comunicada = 1 WHERE id = :m"),
        {"t": m["censo"], "m": m["id"]},
    )
    db.expire_all()
    version = _fila(conn, m["id"])["version"]
    svc.guardar(gestor, m["id"], version=version, avanc1=5, avanc2=6, avanc3=7)  # far from the total
    db.flush()
    f = _fila(conn, m["id"])
    assert (f["avance3"], f["total_votos"], f["blancos"], f["comunicada"]) == (7, m["censo"], 3, 1)


def test_mesa_of_another_convocatoria_is_not_found(gestor, ctx, db, conn, proves):
    otra = f3._nova(ctx, codigo="ALTRA", tipo_id=2)
    conv_svc.generar_mesas(ctx, otra.id)
    db.flush()
    ajena = _mesas(conn, otra.id, 1)[0]
    with pytest.raises(NotFound):
        svc.guardar(gestor, ajena["id"], version=ajena["version"], avanc1=1)
    with pytest.raises(NotFound):
        svc.obtener(gestor, ajena["id"])
    with pytest.raises(NotFound):
        svc.obtener(gestor, 999999)


def test_initialisation_bumps_versions(gestor, ctx, db, conn, proves):
    """After INI-4 an operator with an old copy of the row gets a conflict, not an overwrite."""
    m = _mesas(conn, proves.id, 1)[0]
    r = svc.guardar(gestor, m["id"], version=m["version"], avanc1=10)
    ini.ejecutar(ctx, proves.id, "INI-4", codigo_confirmacion="C2099", modul="participacio")
    db.expire_all()
    with pytest.raises(Conflict):
        svc.guardar(gestor, m["id"], version=r["version"], avanc1=20)


# ------------------------------------------------------------------ HTTP
@pytest.fixture
def http(db):
    app = create_app()
    gestor = SessionUser("gestor1", "Gestor Prova", Role.GESTIO, "jti", "csrf", 0, 0)
    app.dependency_overrides[require_gestio] = lambda: gestor
    app.dependency_overrides[get_session] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def test_participacio_over_http(http, conn, proves):
    assert http.get("/api/v1/gestio/convocatoria").json()["estado_participacio"] == "PROVES"
    r = http.get("/api/v1/gestio/meses?estat=obertes")
    assert r.status_code == 200 and r.json()["meses"] == []
    assert http.get("/api/v1/gestio/meses?estat=pendents").status_code == 422
    m = _mesas(conn, proves.id, 1)[0]
    url = f"/api/v1/gestio/meses/{m['id']}/avancos"
    r = http.patch(url, json={"version": m["version"], "oberta": True, "avanc1": 40})
    assert r.status_code == 200, r.text
    v = r.json()["version"]
    r = http.patch(url, json={"version": v, "avanc2": 30})
    assert r.status_code == 422 and r.json()["info"]["camps"].keys() == {"avanc2"}
    r = http.patch(url, json={"version": m["version"], "avanc2": 50})
    assert r.status_code == 409 and r.json()["info"]["codi"] == "VERSIO_OBSOLETA"
    assert http.patch(url, json={"avanc1": 1}).status_code == 422  # version is mandatory
    assert http.patch(url, json={"version": v, "avanc1": -1}).status_code == 422
    assert http.get(f"/api/v1/gestio/meses/{m['id']}").json()["avance1"] == 40
