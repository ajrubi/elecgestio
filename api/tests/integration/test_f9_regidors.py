# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: seats of the council (D'Hondt) during the scrutiny, gestió and public."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from elecgestio_api.auth.deps import require_gestio
from elecgestio_api.auth.session import Role, SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.main import create_app
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import escrutini as esc
from elecgestio_api.services import publico as pub
from tests.integration import test_f3 as f3
from tests.integration import test_f4b as f4b
from tests.integration import test_f5 as f5

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada
gestor = f4b.gestor


@pytest.fixture(autouse=True)
def sense_cache():
    pub.CACHE.clear()
    yield
    pub.CACHE.clear()


def _municipal(conn, conv_id, regidors=5):
    conn.execute(
        text("UPDATE convocatoria SET tipo_id = 1, num_regidores = :r WHERE id = :c"),
        {"r": regidors, "c": conv_id},
    )


@pytest.fixture
def municipal(ctx, db, conn, preparada):
    _municipal(conn, preparada.id)
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "PROVES")
    db.flush()
    db.expire_all()
    return preparada


def _escruta(gestor, conn, conv_id, n, vots, blancs=0, nuls=0):
    m = f4b._mesa(conn, conv_id, n)
    esc.escrutar(
        gestor,
        m["id"],
        version=m["version"],
        votos=vots,
        blancos=blancs,
        nulos=nuls,
        votantes=sum(vots.values()) + blancs + nuls,
    )


def test_seats_are_recalculated_with_every_scrutinised_mesa(gestor, db, conn, municipal, partits):
    a, b, c = partits[:3]
    r = esc.regidors(gestor)["regidors"]
    assert (r["total"], r["majoria"], r["assignats"], r["meses_escrutades"]) == (5, 3, 0, 0)
    assert r["provisional"] and r["partits"] == [] and r["llindar_vots"] is None

    _escruta(gestor, conn, municipal.id, 0, {a: 100, b: 40, c: 4}, blancs=6)
    r = esc.regidors(gestor)["regidors"]
    # valid = 150 → threshold 8 votes: C (4) is out. Quotients 100, 50, 40, 33.3, 25 → A 4, B 1
    assert r["llindar_vots"] == 8 and r["vots_valids"] == 150
    assert [(p["opcion_id"], p["regidors"], p["supera_llindar"]) for p in r["partits"]] == [
        (a, 4, True),
        (b, 1, True),
        (c, 0, False),
    ]
    # the 5th seat goes to A (100/4 = 25); B would need 51 votes for 51/2 > 25: 11 more
    assert r["darrer"] == {"siglas": "FI00", "regidor": 5, "quocient": 25.0}
    assert r["seguent"] == {"siglas": "FI01", "quocient": 20.0, "vots_falten": 11}

    _escruta(gestor, conn, municipal.id, 1, {b: 120, c: 30})
    r = esc.regidors(gestor)["regidors"]
    # A 100, B 160, C 34 (valid 300 → threshold 15): 160, 100, 80, 53.3, 50 → B 3, A 2
    assert {p["opcion_id"]: p["regidors"] for p in r["partits"]} == {a: 2, b: 3, c: 0}
    assert r["meses_escrutades"] == 2 and r["provisional"]


def test_full_tie_is_marked_for_the_draw(gestor, db, conn, municipal, partits):
    a, b = partits[:2]
    _escruta(gestor, conn, municipal.id, 0, {a: 50, b: 50})
    _municipal(conn, municipal.id, regidors=3)
    db.expire_all()
    r = esc.regidors(gestor)["regidors"]
    assert r["assignats"] == 2 and r["sorteig"] == {"regidors": 1, "partits": ["FI00", "FI01"]}
    assert all(p["sorteig"] for p in r["partits"])


def test_no_council_outside_municipal_elections(gestor, db, ctx, preparada):
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "PROVES")
    db.flush()
    assert esc.regidors(gestor)["regidors"] is None


def test_public_council_and_seats_in_the_votes(gestor, db, conn, municipal, partits):
    a, b = partits[:2]
    _escruta(gestor, conn, municipal.id, 0, {a: 300, b: 100})
    cons = pub.consistori(db, municipal.id)
    assert cons["convocatoria"]["amb_regidors"]
    c = cons["regidors"]
    assert [p["regidors"] for p in c["partits"]] == [4, 1] and c["provisional"]
    v = pub.vots(db, municipal.id)
    assert v["regidors"]["assignats"] == 5
    assert {p["opcion_id"]: p["regidors"] for p in v["partits"] if p["vots"]} == {a: 4, b: 1}
    # no council for a district: districts are not constituencies
    d = pub.vots(db, municipal.id, districte=1)
    assert d["regidors"] is None and all(p["regidors"] is None for p in d["partits"])


def test_seats_of_the_reference_convocatoria(gestor, db, conn, municipal, partits):
    a, b = partits[:2]
    m0 = f4b._mesa(conn, municipal.id, 0)
    codi = f5._codi_mesa(conn, m0["id"])
    ref = f5._historica_vots(conn, "MREF", 2095, codi, {a: 100, b: 300}, blancs=0)
    _municipal(conn, ref, regidors=5)
    db.expire_all()
    _escruta(gestor, conn, municipal.id, 0, {a: 300, b: 100})
    v = pub.vots(db, municipal.id, referencia=ref)
    fila = next(p for p in v["partits"] if p["opcion_id"] == a)
    assert (fila["regidors"], fila["anterior"]["regidors"]) == (4, 1)
    assert v["regidors_referencia"]["assignats"] == 5 and not v["regidors_referencia"]["provisional"]


def test_hidden_while_the_scrutiny_is_not_public(db, ctx, conn, preparada):
    _municipal(conn, preparada.id)
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "PROVES")
    db.flush()
    assert pub.consistori(db, preparada.id)["regidors"] is None


@pytest.fixture
def http(db):
    app = create_app()
    u = SessionUser("gestor1", "Gestor Prova", Role.GESTIO, "jti", "csrf", 0, 0)
    app.dependency_overrides[require_gestio] = lambda: u
    app.dependency_overrides[get_session] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def test_over_http(http, gestor, conn, municipal, partits):
    _escruta(gestor, conn, municipal.id, 0, {partits[0]: 10})
    r = http.get("/api/v1/gestio/escrutini/regidors")
    assert r.status_code == 200 and r.json()["regidors"]["assignats"] == 5
    r = http.get(f"/api/v1/public/convocatories/{municipal.id}/consistori")
    assert r.status_code == 200 and r.json()["regidors"]["partits"][0]["regidors"] == 5
