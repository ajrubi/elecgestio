# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: escrutini module.

Reuses the synthetic convocatòria of test_f3 (90 mesas, 34 parties, no personal data).
"""

import json
import re
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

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
from elecgestio_api.services import escrutini as svc
from elecgestio_api.services import inicializaciones as ini
from tests.integration import test_f3 as f3

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada


@pytest.fixture
def gestor(db):
    return Ctx(db=db, usuario="gestor1", auditor=Auditor())


@pytest.fixture
def proves(ctx, db, preparada):
    """Escrutini in PROVES; the participació stays in PREPARACIO (the modules are independent)."""
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "PROVES")
    db.flush()
    return preparada


def _mesa(conn, conv_id, n=0):
    return (
        conn.execute(
            text(
                "SELECT id, censo, version FROM mesa WHERE convocatoria_id = :c ORDER BY id LIMIT 1 OFFSET :n"
            ),
            {"c": conv_id, "n": n},
        )
        .mappings()
        .one()
    )


def _votos(conn, mesa_id):
    return dict(
        conn.execute(text("SELECT opcion_id, votos FROM voto_mesa WHERE mesa_id = :m"), {"m": mesa_id}).all()
    )


# ------------------------------------------------------------------ detall
def test_detail_in_entel_order(gestor, conn, proves, partits):
    m = _mesa(conn, proves.id)
    d = svc.obtener(gestor, m["id"])
    assert [p["entel"] for p in d["partits"]] == list(range(1, f3.N_PARTITS + 1))
    assert [p["opcion_id"] for p in d["partits"]] == partits  # the order saved in step 5
    assert all(re.match(r"^#[0-9A-F]{6}$", p["color"]) for p in d["partits"])
    assert (d["total_votos"], d["comunicada"], d["hora_comunicada"]) == (0, False, None)


# ------------------------------------------------------------------ desar sense escrutar
def test_save_and_audit(gestor, db, conn, proves, partits):
    m = _mesa(conn, proves.id)
    r = svc.guardar(
        gestor,
        m["id"],
        version=m["version"],
        votos={partits[0]: 100, partits[1]: 50},
        blancos=3,
        nulos=2,
        votantes=155,
    )
    db.flush()
    assert r["total_votos"] == 155 and r["total_votantes"] == 155
    assert not r["comunicada"] and r["version"] == m["version"] + 1
    assert _votos(conn, m["id"])[partits[0]] == 100
    row = conn.execute(
        text("SELECT usuario, valor_anterior, valor_nuevo FROM auditoria WHERE accion = 'VOTS'")
    ).one()
    nuevo = json.loads(row.valor_nuevo)
    assert (
        row.usuario == "gestor1"
        and nuevo["vots"] == {"FI00": 100, "FI01": 50}
        and nuevo["total_votos"] == 155
        and nuevo["total_votantes"] == 155
    )
    assert json.loads(row.valor_anterior)["vots"] == {"FI00": 0, "FI01": 0}
    # Same values again: no new version, no new audit row.
    r2 = svc.guardar(gestor, m["id"], version=r["version"], votos={partits[0]: 100}, blancos=3)
    assert r2["version"] == r["version"]
    assert conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'VOTS'")).scalar() == 1


def test_moving_votes_between_parties_bumps_the_version(gestor, db, conn, proves, partits):
    """Even when the total does not change, a change in the votes is a new version."""
    m = _mesa(conn, proves.id)
    r = svc.guardar(gestor, m["id"], version=m["version"], votos={partits[0]: 10}, votantes=10)
    r2 = svc.guardar(gestor, m["id"], version=r["version"], votos={partits[0]: 0, partits[1]: 10})
    assert r2["total_votos"] == 10 and r2["version"] == r["version"] + 1


def test_total_votants_rules(gestor, db, conn, proves, partits):
    """To scrutinise, total votants is mandatory and the votes must add up to it; never > cens."""
    m = _mesa(conn, proves.id)
    with pytest.raises(InvalidData) as exc:
        svc.escrutar(gestor, m["id"], version=m["version"], votos={partits[0]: 10})
    assert exc.value.detail["codi"] == "TOTAL_VOTANTS_OBLIGATORI"
    with pytest.raises(InvalidData) as exc:
        svc.guardar(gestor, m["id"], version=m["version"], votos={partits[0]: 10}, votantes=m["censo"] + 1)
    assert exc.value.detail["codi"] == "VOTANTS_SUPERA_CENS"
    with pytest.raises(InvalidData) as exc:
        svc.escrutar(gestor, m["id"], version=m["version"], votos={partits[0]: 10}, nulos=1, votantes=15)
    assert (exc.value.detail["codi"], exc.value.detail["falten"]) == ("NO_QUADRA", 4)
    assert "falten 4" in exc.value.message
    with pytest.raises(InvalidData) as exc:
        svc.escrutar(gestor, m["id"], version=m["version"], votos={partits[0]: 20}, votantes=15)
    assert (exc.value.detail["codi"], exc.value.detail["sobren"]) == ("NO_QUADRA", 5)
    with pytest.raises(InvalidData) as exc:
        svc.guardar(gestor, m["id"], version=m["version"], votos={partits[0]: m["censo"] + 1})
    assert exc.value.detail["codi"] == "VOTS_SUPERA_CENS"
    assert _votos(conn, m["id"])[partits[0]] == 0  # nothing changed
    r = svc.guardar(
        gestor,
        m["id"],
        version=m["version"],
        votos={partits[0]: m["censo"] - 1},
        nulos=1,
        votantes=m["censo"],
    )
    assert r["total_votos"] == m["censo"]  # total = cens is allowed
    # The saved total votants is kept when it is not sent again: scrutinising must still add up.
    with pytest.raises(InvalidData):
        svc.escrutar(gestor, m["id"], version=r["version"], blancos=1)


def test_save_without_adding_up_keeps_the_dictated_votes(gestor, conn, proves, partits):
    """«Acceptar (sense escrutar)» keeps wrong votes; the mesa stays pending until they add up."""
    m = _mesa(conn, proves.id)
    r = svc.guardar(gestor, m["id"], version=m["version"], votos={partits[0]: 5})
    assert r["total_votantes"] is None and r["total_votos"] == 5  # total votants still not dictated
    r = svc.guardar(gestor, m["id"], version=r["version"], votos={partits[0]: 20}, nulos=3, votantes=18)
    assert (r["total_votos"], r["total_votantes"], r["comunicada"]) == (23, 18, False)
    assert _votos(conn, m["id"])[partits[0]] == 20
    with pytest.raises(InvalidData) as exc:
        svc.escrutar(gestor, m["id"], version=r["version"])
    assert (exc.value.detail["codi"], exc.value.detail["sobren"]) == ("NO_QUADRA", 5)
    r = svc.escrutar(gestor, m["id"], version=r["version"], votos={partits[0]: 15})
    assert r["comunicada"] and r["total_votos"] == 18


def test_unknown_party(gestor, conn, proves):
    m = _mesa(conn, proves.id)
    with pytest.raises(InvalidData) as exc:
        svc.guardar(gestor, m["id"], version=m["version"], votos={999999: 1})
    assert exc.value.detail["codi"] == "PARTIT_DESCONEGUT"


def test_detail_shows_the_advances_only_for_reading(gestor, db, conn, proves):
    """The escrutini screen shows the mesa's advances (and their hours), never uses them."""
    m = _mesa(conn, proves.id)
    conn.execute(
        text("UPDATE mesa SET avance1 = 30, avance2 = 70, hora_avance1 = '11:02' WHERE id = :m"),
        {"m": m["id"]},
    )
    db.expire_all()
    d = svc.obtener(gestor, m["id"])
    assert (d["avance1"], d["avance2"], d["hora_avance1"], d["hora_avance2"]) == (30, 70, "11:02", None)


def test_independent_of_the_advances(gestor, db, conn, proves, partits):
    """Votes without any advance nor opened mark; the advances are never touched nor compared."""
    m = _mesa(conn, proves.id)
    conn.execute(
        text("UPDATE mesa SET abierta = 0, avance1 = 3, avance2 = 4, avance3 = 5 WHERE id = :m"),
        {"m": m["id"]},
    )
    db.expire_all()
    v = conn.execute(text("SELECT version FROM mesa WHERE id = :m"), {"m": m["id"]}).scalar()
    r = svc.escrutar(gestor, m["id"], version=v, votos={partits[0]: 200}, blancos=1, nulos=1, votantes=202)
    assert r["comunicada"] and r["total_votos"] == 202  # ≠ avanç 3: allowed
    row = conn.execute(text("SELECT abierta, avance3 FROM mesa WHERE id = :m"), {"m": m["id"]}).one()
    assert tuple(row) == (0, 5)


# ------------------------------------------------------------------ escrutar i corregir
def test_scrutinise_and_correct(gestor, db, conn, proves, partits):
    m = _mesa(conn, proves.id)
    r = svc.escrutar(
        gestor, m["id"], version=m["version"], votos={partits[0]: 280}, blancos=0, nulos=1, votantes=281
    )
    db.flush()
    assert r["comunicada"] and r["total_votos"] == 281 and re.match(r"^\d{2}:\d{2}$", r["hora_comunicada"])
    with pytest.raises(Conflict) as exc:  # a scrutinised mesa is not edited directly
        svc.guardar(gestor, m["id"], version=r["version"], blancos=2)
    assert exc.value.detail["codi"] == "MESA_ESCRUTADA"
    with pytest.raises(Conflict):
        svc.escrutar(gestor, m["id"], version=r["version"])
    with pytest.raises(InvalidData):  # correction needs a reason
        svc.desmarcar(gestor, m["id"], version=r["version"], motivo="  ")
    r = svc.desmarcar(gestor, m["id"], version=r["version"], motivo="Error de transcripció de l'acta")
    assert not r["comunicada"] and r["hora_comunicada"] is None and r["total_votos"] == 281  # votes kept
    r = svc.guardar(gestor, m["id"], version=r["version"], votos={partits[0]: 279}, votantes=280)
    r = svc.escrutar(gestor, m["id"], version=r["version"])
    db.flush()
    assert r["comunicada"] and r["total_votos"] == 280
    acciones = conn.execute(
        text("SELECT accion, motivo FROM auditoria WHERE id_recurso = :m ORDER BY id"), {"m": str(m["id"])}
    ).all()
    assert [a for a, _ in acciones] == ["ESCRUTAR", "DESESCRUTAR", "VOTS", "ESCRUTAR"]
    assert acciones[1][1] == "Error de transcripció de l'acta"
    with pytest.raises(Conflict):
        svc.desmarcar(gestor, _mesa(conn, proves.id, 1)["id"], version=0, motivo="x")  # not scrutinised


def test_local_time(gestor, conn, proves, monkeypatch):
    """The hour is the election's local time (APP_TIMEZONE), not the container's UTC."""
    monkeypatch.setattr(svc, "get_settings", lambda: SimpleNamespace(app_timezone="Pacific/Kiritimati"))
    antes = datetime.now(ZoneInfo("Pacific/Kiritimati")).replace(second=0, microsecond=0)
    m = _mesa(conn, proves.id)
    r = svc.escrutar(gestor, m["id"], version=m["version"], blancos=1, votantes=1)
    despues = datetime.now(ZoneInfo("Pacific/Kiritimati"))
    assert antes.strftime("%H:%M") <= r["hora_comunicada"] <= despues.strftime("%H:%M") or antes.hour == 23


def test_an_empty_mesa_cannot_be_scrutinised(gestor, conn, proves):
    """With 0 votants (and 0 votes) it adds up, but it is not scrutinised; nothing changes."""
    m = _mesa(conn, proves.id)
    with pytest.raises(InvalidData) as exc:
        svc.escrutar(gestor, m["id"], version=m["version"], votantes=0)
    assert exc.value.detail["codi"] == "ESCRUTINI_BUIT"
    assert svc.obtener(gestor, m["id"])["comunicada"] is False


def test_lists_pending_and_done(gestor, db, conn, proves):
    a, b = _mesa(conn, proves.id, 0), _mesa(conn, proves.id, 1)
    svc.escrutar(gestor, a["id"], version=a["version"], blancos=1, votantes=1)
    svc.escrutar(gestor, b["id"], version=b["version"], blancos=1, votantes=1)
    db.flush()
    r = svc.listar(gestor, estat="fetes")
    assert {m["id"] for m in r["meses"]} == {a["id"], b["id"]}
    assert len(svc.listar(gestor, estat="pendents")["meses"]) == 88
    res = r["resum"]
    assert (res["meses"], res["escrutades"], res["pct_meses"]) == (90, 2, round(200 / 90, 1))
    assert res["cens_escrutat"] == a["censo"] + b["censo"] and res["cens_total"] == censo_total(
        conn, proves.id
    )
    assert r["convocatoria"]["entrada_escrutini"] and r["convocatoria"]["dades_de_prova_escrutini"]
    assert not r["convocatoria"]["entrada_participacio"]  # participació still in PREPARACIO


def censo_total(conn, conv_id):
    return conn.execute(
        text("SELECT SUM(censo) FROM mesa WHERE convocatoria_id = :c"), {"c": conv_id}
    ).scalar()


# ------------------------------------------------------------------ concurrència, estats, IDOR
def test_stale_version(gestor, db, conn, proves, partits):
    m = _mesa(conn, proves.id)
    svc.guardar(gestor, m["id"], version=m["version"], votos={partits[0]: 10}, votantes=10)
    db.flush()
    with pytest.raises(Conflict) as exc:
        svc.escrutar(gestor, m["id"], version=m["version"], votos={partits[0]: 99}, votantes=99)
    assert (
        exc.value.detail["codi"] == "VERSIO_OBSOLETA" and exc.value.detail["mesa"]["partits"][0]["vots"] == 10
    )


@pytest.mark.parametrize(("participacio", "escrutini"), [("OBERTA", "PREPARACIO"), ("PROVES", "TANCADA")])
def test_only_with_the_escrutini_module_in_proves_or_oberta(
    gestor, db, conn, preparada, participacio, escrutini
):
    f3._estats(conn, preparada.id, participacio, escrutini)
    db.expire_all()
    m = _mesa(conn, preparada.id)
    for fn in (svc.guardar, svc.escrutar):
        with pytest.raises(Conflict) as exc:
            fn(gestor, m["id"], version=m["version"])
        assert exc.value.detail["codi"] == "MODUL_NO_OBERT"
    assert svc.obtener(gestor, m["id"])["id"] == m["id"]  # reading is still allowed


def test_mesa_of_another_convocatoria(gestor, ctx, db, conn, proves):
    otra = f3._nova(ctx, codigo="ALTRA", tipo_id=2)
    conv_svc.generar_mesas(ctx, otra.id)
    db.flush()
    ajena = _mesa(conn, otra.id)
    with pytest.raises(NotFound):
        svc.escrutar(gestor, ajena["id"], version=ajena["version"])
    with pytest.raises(NotFound):
        svc.obtener(gestor, ajena["id"])


def test_ini1_clears_and_bumps_versions(gestor, ctx, db, conn, proves, partits):
    m = _mesa(conn, proves.id)
    r = svc.escrutar(gestor, m["id"], version=m["version"], votos={partits[0]: 10}, votantes=10)
    ini.ejecutar(ctx, proves.id, "INI-1", codigo_confirmacion="C2099")
    db.expire_all()
    d = svc.obtener(gestor, m["id"])
    assert (d["comunicada"], d["total_votos"], d["partits"][0]["vots"]) == (False, 0, 0)
    assert d["total_votantes"] is None
    with pytest.raises(Conflict):
        svc.guardar(gestor, m["id"], version=r["version"], votos={partits[0]: 5})


# ------------------------------------------------------------------ HTTP
@pytest.fixture
def http(db):
    app = create_app()
    gestor = SessionUser("gestor1", "Gestor Prova", Role.GESTIO, "jti", "csrf", 0, 0)
    app.dependency_overrides[require_gestio] = lambda: gestor
    app.dependency_overrides[get_session] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def test_escrutini_over_http(http, conn, proves, partits):
    m = _mesa(conn, proves.id)
    base = f"/api/v1/gestio/meses/{m['id']}"
    d = http.get(f"{base}/escrutini").json()
    assert len(d["partits"]) == f3.N_PARTITS
    body = {"version": m["version"], "vots": [{"opcio_id": partits[0], "vots": 100}], "blancs": 2, "nuls": 1}
    # Saved although it does not add up
    r = http.put(f"{base}/vots", json={**body, "total_votants": 104})
    assert r.status_code == 200 and r.json()["total_votos"] == 103, r.text
    r = http.post(f"{base}/escrutini", json={"version": r.json()["version"]})
    assert r.status_code == 422 and r.json()["info"]["falten"] == 1
    v = http.get(f"{base}/escrutini").json()["version"]
    r = http.put(f"{base}/vots", json={**body, "version": v, "total_votants": 103})
    assert r.status_code == 200 and r.json()["total_votos"] == 103, r.text
    assert r.json()["total_votantes"] == 103
    v = r.json()["version"]
    r = http.put(f"{base}/vots", json={"version": v, "total_votants": m["censo"] + 1})
    assert r.status_code == 422 and r.json()["info"]["codi"] == "VOTANTS_SUPERA_CENS"
    dup = {"version": v, "vots": [{"opcio_id": partits[0], "vots": 1}, {"opcio_id": partits[0], "vots": 2}]}
    assert http.put(f"{base}/vots", json=dup).status_code == 422
    assert http.put(f"{base}/vots", json={"version": v, "blancs": -1}).status_code == 422
    r = http.post(f"{base}/escrutini", json={"version": v})
    assert r.status_code == 200 and r.json()["comunicada"]
    v = r.json()["version"]
    assert (
        http.request("DELETE", f"{base}/escrutini", json={"version": v}).status_code == 422
    )  # reason missing
    r = http.request("DELETE", f"{base}/escrutini", json={"version": v, "motiu": "Acta corregida"})
    assert r.status_code == 200 and not r.json()["comunicada"]
    r = http.get("/api/v1/gestio/escrutini/meses?estat=pendents")
    assert r.status_code == 200 and r.json()["resum"]["escrutades"] == 0
    assert http.get("/api/v1/gestio/escrutini/meses?estat=obertes").status_code == 422
