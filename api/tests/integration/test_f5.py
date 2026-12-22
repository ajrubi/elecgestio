# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: public area with the synthetic convocatòria of test_f3."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from elecgestio_api.db.session import get_session
from elecgestio_api.domain.errors import NotFound
from elecgestio_api.main import create_app
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import escrutini as esc
from elecgestio_api.services import participacio as par
from elecgestio_api.services import publico as svc
from tests.integration import test_f3 as f3

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada


@pytest.fixture(autouse=True)
def sense_cache():
    svc.CACHE.clear()
    yield
    svc.CACHE.clear()


@pytest.fixture
def amb_dades(ctx, db, conn, preparada, partits):
    """Both modules in PROVES; 3 mesas with advances, 2 of them scrutinised."""
    for modul in ("participacio", "escrutini"):
        conv_svc.cambiar_estado(ctx, preparada.id, modul, "PROVES")
    ms = conn.execute(
        text("SELECT id, version FROM mesa WHERE convocatoria_id = :c ORDER BY id LIMIT 3"),
        {"c": preparada.id},
    ).all()
    for i, (mid, v) in enumerate(ms):
        r = par.guardar(ctx, mid, version=v, abierta=True, avanc1=10 * (i + 1), avanc2=20 * (i + 1))
        if i < 2:
            esc.escrutar(
                ctx,
                mid,
                version=r["version"],
                votos={partits[0]: 100, partits[1]: 50},
                blancos=5,
                nulos=5,
                votantes=160,
            )
    db.flush()
    return preparada, [m for m, _ in ms]


def test_nothing_public_in_preparacio(db, preparada):
    with pytest.raises(NotFound):
        svc.convocatoria_vigente(db)
    with pytest.raises(NotFound):
        svc.resum(db, preparada.id)


def test_vigent_in_proves_is_shown_as_test_data(db, amb_dades):
    c, _ = amb_dades
    v = svc.convocatoria_vigente(db)
    assert v["codigo"] == "C2099" and v["escrutini"] == {
        "estat": "PROVES",
        "visible": True,
        "dades_de_prova": True,
    }


def test_resum_and_results(db, conn, amb_dades):
    c, _ = amb_dades
    r = svc.resum(db, c.id)
    ind = r["indicadors"]
    assert (ind["meses"], ind["meses_escrutades"], ind["total_vots"], ind["vots_valids"]) == (90, 2, 320, 310)
    cens = conn.execute(text("SELECT SUM(censo) FROM mesa WHERE convocatoria_id = :c"), {"c": c.id}).scalar()
    assert ind["cens"] == cens and ind["participacio"] == round(100 * 320 / ind["cens_escrutat"], 2)
    assert [p["vots"] for p in r["partits"][:2]] == [200, 100]
    assert r["partits"][0]["pct_valids"] == round(100 * 200 / 310, 2)
    d1 = svc.resum(db, c.id, districte=1)["indicadors"]
    d_resta = [svc.resum(db, c.id, districte=d)["indicadors"] for d in range(2, 8)]
    assert d1["total_vots"] + sum(x["total_vots"] for x in d_resta) == 320  # districts add up


def test_filters_by_mesa_and_college(db, conn, amb_dades, colegios):
    c, mesas = amb_dades
    assert svc.resum(db, c.id, mesa=mesas[0])["indicadors"]["total_vots"] == 160
    col = conn.execute(text("SELECT colegio_id FROM mesa WHERE id = :m"), {"m": mesas[0]}).scalar()
    r = svc.resum(db, c.id, collegi=col)
    assert (
        r["meses"]
        == conn.execute(
            text("SELECT COUNT(*) FROM mesa WHERE convocatoria_id = :c AND colegio_id = :g"),
            {"c": c.id, "g": col},
        ).scalar()
    )
    t = svc.territori(db, c.id)
    assert len(t["meses"]) == 90 and sorted(g["nombre"] for g in t["collegis"]) == colegios


def test_avancos(db, amb_dades):
    c, _ = amb_dades
    r = svc.avancos(db, c.id)
    a1 = r["total"]["avancos"][0]
    assert (a1["meses_informades"], a1["votants"]) == (3, 60)
    assert r["total"]["final"]["meses_escrutades"] == 2
    assert [d["districte"] for d in r["districtes"]] == list(range(1, 8))
    assert sum(d["avancos"][0]["votants"] for d in r["districtes"]) == 60


def test_meses_state(db, amb_dades, partits):
    c, mesas = amb_dades
    r = svc.meses(db, c.id)
    assert r["resum"] == {
        "meses": 90,
        "obertes": 3,
        "escrutades": 2,
        "pendents": 88,
        "pct_escrutades": round(200 / 90, 2),
        "pct_pendents": round(8800 / 90, 2),
    }
    fila = next(m for m in r["meses"] if m["id"] == mesas[0])
    assert (
        fila["oberta"],
        fila["avance2"],
        fila["comunicada"],
        fila["total_vots"],
        fila["vots_partits"],
    ) == (True, 20, True, 160, 150)
    # Votes of each party in each scrutinised mesa, parties most voted first
    assert {k: v for k, v in fila["vots"].items() if v} == {str(partits[0]): 100, str(partits[1]): 50}
    assert [(p["opcion_id"], p["vots"]) for p in r["partits"][:2]] == [(partits[0], 200), (partits[1], 100)]
    assert {"siglas", "nombre", "color", "entel"} <= set(r["partits"][0])
    pendent = next(m for m in r["meses"] if m["id"] == mesas[2])
    assert pendent["vots"] is None
    assert len(svc.meses(db, c.id, estat="escrutades")["meses"]) == 2
    assert len(svc.meses(db, c.id, estat="pendents", districte=1)["meses"]) == f3.MESAS_POR_DISTRITO[1] - 2


def test_each_module_is_hidden_separately(db, conn, amb_dades):
    c, mesas = amb_dades
    f3._estats(conn, c.id, participacio="PREPARACIO")
    db.expire_all()
    fila = next(m for m in svc.meses(db, c.id)["meses"] if m["id"] == mesas[0])
    assert (fila["oberta"], fila["avance1"], fila["total_vots"]) == (None, None, 160)
    assert svc.avancos(db, c.id)["total"]["avancos"] is None
    svc.CACHE.clear()
    f3._estats(conn, c.id, participacio="OBERTA", escrutini="PREPARACIO")
    db.expire_all()
    r = svc.resum(db, c.id)
    assert r["indicadors"] is None and r["partits"] == []
    r = svc.meses(db, c.id)
    fila = next(m for m in r["meses"] if m["id"] == mesas[0])
    assert (fila["avance1"], fila["comunicada"], fila["total_vots"], fila["vots"]) == (10, None, None, None)
    assert r["partits"] == []


def test_proves_of_a_non_vigent_convocatoria_is_not_public(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    altra = f3._nova(ctx, codigo="ALTRA", tipo_id=2)
    conv_svc.marcar_vigente(ctx, altra.id, confirmar=True)
    db.flush()
    svc.CACHE.clear()
    with pytest.raises(NotFound):
        svc.resum(db, c.id)
    f3._estats(conn, c.id, "TANCADA", "TANCADA")
    db.expire_all()
    assert svc.resum(db, c.id)["indicadors"]["meses_escrutades"] == 2  # closed: public (history)


def test_cache_is_cleared_on_every_write(ctx, db, conn, amb_dades, partits):
    c, mesas = amb_dades
    assert svc.resum(db, c.id)["indicadors"]["meses_escrutades"] == 2
    m = conn.execute(
        text(
            "SELECT id, version FROM mesa WHERE convocatoria_id = :c AND comunicada = 0 ORDER BY id DESC LIMIT 1"
        ),
        {"c": c.id},
    ).one()
    esc.escrutar(ctx, m.id, version=m.version, blancos=1, votantes=1)  # calls cache.invalidate_public
    db.flush()
    assert svc.resum(db, c.id)["indicadors"]["meses_escrutades"] == 3


# ------------------------------------------------------------------ Convocatòria actual i comparativa
def _historica(
    conn, codigo, any_, tipo_id=4, mesas=((100, 20, 40, 0, True, 50, 5),), num_avances=2, estat="TANCADA"
):
    """A past convocatòria with hand-made mesas: (cens, avanç1, avanç2, avanç3, escrutada, vots, blancs+nuls)."""
    conn.execute(
        text(
            "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, num_avances, estado_participacio, "
            "estado_escrutini) VALUES (:t, :c, :n, :f, :a, :e, :e)"
        ),
        {"t": tipo_id, "c": codigo, "n": f"Prova {any_}", "f": f"{any_}-05-01", "a": num_avances, "e": estat},
    )
    cid = conn.execute(text("SELECT id FROM convocatoria WHERE codigo = :c"), {"c": codigo}).scalar()
    opcio = conn.execute(text("SELECT id FROM opcion ORDER BY id LIMIT 1")).scalar()
    conn.execute(
        text("INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden) VALUES (:c, :o, 1)"),
        {"c": cid, "o": opcio},
    )
    for i, (cens, a1, a2, a3, escrutada, vots, bn) in enumerate(mesas):
        conn.execute(
            text(
                "INSERT INTO mesa (convocatoria_id, distrito, seccion, letra, censo, avance1, avance2, avance3, "
                "blancos, nulos, total_votos, comunicada) VALUES (:c, 1, 1, :l, :cens, :a1, :a2, :a3, :b, 0, :t, :e)"
            ),
            {
                "c": cid,
                "l": "ABCDEF"[i],
                "cens": cens,
                "a1": a1,
                "a2": a2,
                "a3": a3,
                "b": bn,
                "t": vots + bn if escrutada else 0,
                "e": escrutada,
            },
        )
        mid = conn.execute(text("SELECT MAX(id) FROM mesa WHERE convocatoria_id = :c"), {"c": cid}).scalar()
        if escrutada:
            conn.execute(
                text(
                    "INSERT INTO voto_mesa (mesa_id, opcion_id, convocatoria_id, votos) VALUES (:m, :o, :c, :v)"
                ),
                {"m": mid, "o": opcio, "c": cid, "v": vots},
            )
    return cid


def test_actual_is_the_vigent_or_else_the_most_recent_public(db, conn, preparada, partits):
    h1 = _historica(conn, "H2015", 2015)
    h2 = _historica(conn, "H2019", 2019)
    _historica(conn, "H2023", 2023, estat="PREPARACIO")  # nothing public: skipped
    svc.CACHE.clear()
    assert svc.convocatoria_actual(db)["id"] == h2  # the vigent C2099 is still in PREPARACIO
    f3._estats(conn, preparada.id, participacio="PROVES")
    db.expire_all()
    svc.CACHE.clear()
    assert svc.convocatoria_actual(db)["id"] == preparada.id
    assert h1 != h2


def test_comparativa_of_the_same_type(db, conn, amb_dades):
    c, _ = amb_dades
    h = _historica(
        conn,
        "H2019",
        2019,
        mesas=((100, 20, 40, 0, True, 50, 5), (300, 60, 0, 0, True, 150, 15), (100, 0, 0, 0, False, 0, 0)),
    )
    _historica(conn, "S2019", 2019, tipo_id=5)  # another type: not compared
    svc.CACHE.clear()
    r = svc.comparativa(db, c.id)
    assert [x["codigo"] for x in r["convocatories"]] == ["H2019", "C2099"]
    assert r["max_avancos"] == 3 and r["convocatoria"]["id"] == c.id
    hist, act = r["convocatories"]
    assert (hist["destacada"], act["destacada"]) == (False, True)
    # final: (50 + 5 + 150 + 15) votes over the 400 electors of the 2 scrutinised mesas
    assert (hist["cens"], hist["cens_escrutat"], hist["votants"], hist["abstents"]) == (500, 400, 220, 180)
    assert (hist["participacio"], hist["abstencio"]) == (55.0, 45.0)
    # advances: over the census of the mesas that informed each one; 2 advances only
    assert hist["avancos"] == [
        {"avanc": 1, "votants": 80, "pct": 20.0},
        {"avanc": 2, "votants": 40, "pct": 40.0},
    ]
    assert act["dades_de_prova"] and len(act["avancos"]) == 3 and act["avancos"][0]["votants"] == 60
    assert act["participacio"] == svc.resum(db, c.id)["indicadors"]["participacio"]
    assert h


def test_comparativa_hides_each_module_separately(db, conn, amb_dades):
    c, _ = amb_dades
    f3._estats(conn, c.id, participacio="PREPARACIO")
    db.expire_all()
    svc.CACHE.clear()
    act = svc.comparativa(db, c.id)["convocatories"][-1]
    assert act["avancos"] is None and act["participacio"] is not None
    f3._estats(conn, c.id, participacio="PROVES", escrutini="PREPARACIO")
    db.expire_all()
    svc.CACHE.clear()
    act = svc.comparativa(db, c.id)["convocatories"][-1]
    assert act["avancos"] is not None and (act["participacio"], act["votants"]) == (None, None)


# ------------------------------------------------------------------ Vots a partits
def _opcio(conn, siglas):
    conn.execute(
        text(
            "INSERT INTO opcion (clase, nombre, siglas, entel, color, principal, activa) "
            "VALUES ('P', :n, :s, 0, '#123456', 0, 1)"
        ),
        {"n": f"Inventada {siglas}", "s": siglas},
    )
    return conn.execute(text("SELECT MAX(id) FROM opcion")).scalar()


def _historica_vots(conn, codigo, any_, mesa, vots, blancs=10, nuls=0, cens=500):
    """A past convocatòria of type 4 with one scrutinised mesa (district, section, letter) and its votes."""
    conn.execute(
        text(
            "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, num_avances, estado_participacio, "
            "estado_escrutini) VALUES (4, :c, :n, :f, 2, 'TANCADA', 'TANCADA')"
        ),
        {"c": codigo, "n": f"Prova {any_}", "f": f"{any_}-05-01"},
    )
    cid = conn.execute(text("SELECT id FROM convocatoria WHERE codigo = :c"), {"c": codigo}).scalar()
    total = sum(vots.values()) + blancs + nuls
    conn.execute(
        text(
            "INSERT INTO mesa (convocatoria_id, distrito, seccion, letra, censo, avance1, avance2, avance3, "
            "blancos, nulos, total_votos, comunicada) VALUES (:c, :d, :s, :l, :cens, 0, 0, 0, :b, :n, :t, 1)"
        ),
        {
            "c": cid,
            "d": mesa[0],
            "s": mesa[1],
            "l": mesa[2],
            "cens": cens,
            "b": blancs,
            "n": nuls,
            "t": total,
        },
    )
    mid = conn.execute(text("SELECT MAX(id) FROM mesa WHERE convocatoria_id = :c"), {"c": cid}).scalar()
    for orden, (oid, v) in enumerate(vots.items(), 1):
        conn.execute(
            text("INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden) VALUES (:c, :o, :r)"),
            {"c": cid, "o": oid, "r": orden},
        )
        conn.execute(
            text(
                "INSERT INTO voto_mesa (mesa_id, opcion_id, convocatoria_id, votos) VALUES (:m, :o, :c, :v)"
            ),
            {"m": mid, "o": oid, "c": cid, "v": v},
        )
    return cid


def _codi_mesa(conn, mesa_id):
    return tuple(
        conn.execute(text("SELECT distrito, seccion, letra FROM mesa WHERE id = :m"), {"m": mesa_id}).one()
    )


def test_vots_compared_with_the_previous_of_the_same_type(db, conn, amb_dades, partits):
    c, ms = amb_dades
    m1 = _codi_mesa(conn, ms[0])
    sigles_fi01 = _opcio(conn, "f.i-01")  # another option, the same party by its siglas
    desapareguda = _opcio(conn, "ZZ")
    _historica_vots(conn, "H2015", 2015, m1, {partits[0]: 10})
    h2019 = _historica_vots(conn, "H2019", 2019, m1, {partits[0]: 300, sigles_fi01: 150, desapareguda: 40})
    svc.CACHE.clear()
    r = svc.vots(db, c.id)
    assert r["referencia"]["id"] == h2019  # the previous one, not the oldest
    assert [x["codigo"] for x in r["referencies"]] == ["H2019", "H2015"]
    assert r["ambit_equivalent"] is True
    p0, p1 = r["partits"][:2]
    # now: 200 and 100 votes over 310 valid; before: 300, 150 (+40 others) over 500 valid
    assert (p0["opcion_id"], p0["vots"], p0["anterior"]["vots"], p0["dif_vots"]) == (
        partits[0],
        200,
        300,
        -100,
    )
    assert p0["dif_pp"] == round(64.52 - 60.0, 2)
    assert p1["anterior"]["siglas"] == "f.i-01" and p1["dif_vots"] == -50
    assert [d["siglas"] for d in r["desapareguts"]] == ["ZZ"]
    assert r["indicadors_referencia"]["vots_valids"] == 500
    # another reference chosen by the user
    svc.CACHE.clear()
    r = svc.vots(db, c.id, referencia=r["referencies"][1]["id"])
    assert r["referencia"]["codigo"] == "H2015" and r["partits"][0]["anterior"]["vots"] == 10


def test_vots_same_scope_in_the_reference(db, conn, amb_dades, partits):
    c, ms = amb_dades
    m1, m2 = _codi_mesa(conn, ms[0]), _codi_mesa(conn, ms[1])
    _historica_vots(conn, "H2019", 2019, m1, {partits[0]: 300})
    svc.CACHE.clear()
    # the mesa by district-section-letter: m1 exists in the reference, m2 does not
    r = svc.vots(db, c.id, mesa=ms[0])
    assert r["ambit_equivalent"] is True and r["partits"][0]["anterior"]["vots"] == 300
    if m2 != m1:
        r = svc.vots(db, c.id, mesa=ms[1])
        assert r["ambit_equivalent"] is False and r["indicadors_referencia"] is None
        assert all(p["anterior"] is None for p in r["partits"])
    r = svc.vots(db, c.id, districte=m1[0])
    assert r["ambit_equivalent"] is True


def test_vots_without_reference_or_unknown_one(db, amb_dades):
    c, _ = amb_dades
    svc.CACHE.clear()
    r = svc.vots(db, c.id)
    assert r["referencia"] is None and r["referencies"] == [] and r["partits"][0]["anterior"] is None
    with pytest.raises(NotFound):
        svc.vots(db, c.id, referencia=999999)


# ------------------------------------------------------------------ HTTP
@pytest.fixture
def http(db):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def test_public_over_http_without_login(http, amb_dades):
    c, _ = amb_dades
    assert http.get("/api/v1/public/convocatoria-vigent").json()["id"] == c.id
    assert http.get("/api/v1/public/convocatoria-actual").json()["id"] == c.id
    for path in ("resum", "avancos", "meses", "territori", "comparativa", "vots"):
        assert http.get(f"/api/v1/public/convocatories/{c.id}/{path}").status_code == 200
    assert http.get(f"/api/v1/public/convocatories/{c.id}/meses?estat=obertes").status_code == 422
    assert http.get("/api/v1/public/convocatories/999999/resum").status_code == 404


def test_public_is_read_only(http, amb_dades):
    c, _ = amb_dades
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert http.request(method, f"/api/v1/public/convocatories/{c.id}/resum").status_code == 405


def test_rate_limit_per_ip(db, amb_dades, monkeypatch):
    from elecgestio_api.auth.ratelimit import LoginRateLimiter

    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    app.state.public_limiter = LoginRateLimiter(3, 60)
    with TestClient(app, base_url="https://testserver") as h:
        codes = [h.get("/api/v1/public/convocatoria-vigent").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


# ------------------------------------------------------------------ contracte de dades obertes
CONV = [
    "CODI_CONVOCATORIA",
    "NOM_CONVOCATORIA",
    "ANY_CONVOCATORIA",
    "DATA_CONVOCATORIA",
    "CODI_TIPUS_CONVOCATORIA",
    "TIPUS_CONVOCATORIA",
]
MESA = [
    "CODI_MESA",
    "MESA",
    "DISTRICTE_MESA",
    "SECCIO_MESA",
    "CODI_DISTRICTE_SECCIO",
    "CODI_DISTRICTE_SECCIO_MESA",
    "OBERTA_MESA",
    "COMUNICADA_MESA",
    "HORA_COMUNICADA_MESA",
    "CENS_MESA",
    "AVAN1_MESA",
    "AVAN2_MESA",
    "AVAN3_MESA",
    "NULS_VOTS_MESA",
    "BLANCS_VOTS_MESA",
    "TOTAL_VOTS_MESA",
    "COL_LEGI",
    "COL_LEGI_LLOC",
    "COL_LEGI_URL",
]
PARTIT = [
    "ENTEL_PARTIT",
    "CODI_ENTEL_PARTIT",
    "COLOR_PARTIT",
    "CODI_PARTIT",
    "SIGLAS_PARTIT",
    "NOM_PARTIT",
    "PRINCIPAL_PARTIT",
]
ENS = ["CODI_ENS", "NOM_ENS"]
CONTRACTE = {
    "od_convocatorias": CONV + ["ESTAT_PARTICIPACIO", "ESTAT_ESCRUTINI", "NUM_AVANCOS"] + ENS,
    "od_mesas": CONV + MESA + ENS,
    "od_votos": CONV + MESA + PARTIT + ["VOTS_PARTIT"] + ENS,
    "od_totales": CONV
    + [
        "MESES_TOTALS",
        "MESES_COMUNICADES",
        "CENS_TOTAL",
        "AVAN1_TOTAL",
        "AVAN2_TOTAL",
        "AVAN3_TOTAL",
        "TOTAL_NULS_VOTS",
        "TOTAL_BLANCS_VOTS",
        "TOTAL_VOTS_PARTITS",
        "TOTAL_VOTS_VALIDS",
        "TOTAL_VOTS",
        "PCT_PARTICIPACIO",
        "PCT_ESCRUTAT_MESES",
    ]
    + ENS,
    "od_resultados": CONV + PARTIT + ["VOTS_PARTIT", "PCT_VOTS_VALIDS", "TOTAL_REGIDORS"] + ENS,
}


@pytest.mark.parametrize("vista", list(CONTRACTE))
def test_od_views_match_the_contract(conn, vista):
    cols = [r[0] for r in conn.execute(text(f"SELECT * FROM {vista} LIMIT 0")).cursor.description]  # noqa: S608
    assert cols == CONTRACTE[vista]
    doc = f3.__file__.rsplit("/api/", 1)[0] + "/docs/CONTRACTE_OPENDATA.md"
    if not os.path.exists(doc):  # internal documentation, not part of every copy of the repository
        return
    with open(doc, encoding="utf-8") as fh:
        text_doc = fh.read()
    assert f"`{vista}`" in text_doc
    for col in cols:
        assert col in text_doc, f"{col} not documented"
