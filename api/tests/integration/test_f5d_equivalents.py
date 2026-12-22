# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: equivalent parties and their use in the public comparison of votes,
plus one college per name in the public filter. Synthetic data only."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.auth.identity import Role
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.domain.errors import InvalidData, NotFound
from elecgestio_api.main import create_app
from elecgestio_api.services import equivalencies as eq
from elecgestio_api.services import publico as svc
from tests.integration import test_f5 as f5
from tests.integration.test_f5 import _codi_mesa, _historica_vots, _opcio

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f5.db, f5.ctx, f5.censo, f5.colegios, f5.partits, f5.preparada
amb_dades, sense_cache = f5.amb_dades, f5.sense_cache


def _sigles(grup):
    return sorted(o["siglas"] for o in grup["opcions"])


def test_relate_merge_take_out_and_undo(ctx, conn):
    junts, jxcat, juntscat, altre = (_opcio(conn, s) for s in ("JUNTS", "JxCAT", "JUNTSCAT", "ALTRE"))
    g = eq.relaciona(ctx, [junts, jxcat])
    assert _sigles(g) == ["JUNTS", "JxCAT"]
    # an option is in one group at most: relating a third one joins the same group (N siglas)
    g2 = eq.relaciona(ctx, [juntscat, jxcat])
    assert g2["grup_id"] == g["grup_id"] and _sigles(g2) == ["JUNTS", "JUNTSCAT", "JxCAT"]
    assert eq.relaciona(ctx, [junts, juntscat])["grup_id"] == g["grup_id"]  # already related: no change
    # two groups are merged
    altre2 = _opcio(conn, "ALTRE-2")
    eq.relaciona(ctx, [altre, altre2])
    fusio = eq.relaciona(ctx, [altre, junts])
    assert len(eq.llista(ctx.db)) == 1 and len(fusio["opcions"]) == 5
    # take out members; with one left, the group is undone
    for o in (altre, altre2, juntscat):
        eq.treu(ctx, o)
    assert _sigles(eq.llista(ctx.db)[0]) == ["JUNTS", "JxCAT"]
    assert eq.treu(ctx, junts) is None
    assert eq.llista(ctx.db) == []
    # undo a whole group
    g = eq.relaciona(ctx, [junts, jxcat, juntscat])
    eq.desfes(ctx, g["grup_id"])
    assert eq.grups(ctx.db) == {}
    accions = [
        r[0]
        for r in conn.execute(
            text("SELECT accion FROM auditoria WHERE recurso = 'opcion_equivalencia' ORDER BY id")
        )
    ]
    assert accions[0] == eq.RELACIONA and accions[-1] == eq.DESFES and eq.TREU in accions


def test_relate_rejects_bad_input(ctx, conn):
    o = _opcio(conn, "SOLA")
    with pytest.raises(InvalidData):
        eq.relaciona(ctx, [o, o])
    with pytest.raises(NotFound):
        eq.relaciona(ctx, [o, 999999])
    with pytest.raises(NotFound):
        eq.treu(ctx, o)
    with pytest.raises(NotFound):
        eq.desfes(ctx, 999999)


def test_votes_are_compared_through_the_group(ctx, db, conn, amb_dades, partits):
    c, ms = amb_dades
    m1 = _codi_mesa(conn, ms[0])
    junts = _opcio(conn, "JUNTS")  # ran in 2019 with other siglas than partits[1] now
    _historica_vots(conn, "H2019", 2019, m1, {partits[0]: 300, junts: 150})
    fila = lambda r: next(p for p in r["partits"] if p["opcion_id"] == partits[1])  # noqa: E731
    r = svc.vots(db, c.id)
    assert fila(r)["anterior"] is None and [d["siglas"] for d in r["desapareguts"]] == ["JUNTS"]
    eq.relaciona(ctx, [partits[1], junts])  # invalidates the public cache
    r = svc.vots(db, c.id)
    assert fila(r)["anterior"]["siglas"] == "JUNTS" and fila(r)["dif_vots"] == 100 - 150
    assert r["desapareguts"] == []
    eq.desfes(ctx, eq.llista(db)[0]["grup_id"])
    assert fila(svc.vots(db, c.id))["anterior"] is None


def test_pairs_and_suggestions(ctx, db, conn, amb_dades, partits):
    c, ms = amb_dades
    m1 = _codi_mesa(conn, ms[0])
    conn.execute(text("UPDATE opcion SET nombre = 'Junts per Catalunya' WHERE id = :o"), {"o": partits[1]})
    junts = _opcio(conn, "JUNTS")
    conn.execute(text("UPDATE opcion SET nombre = 'Junts per Catalunya' WHERE id = :o"), {"o": junts})
    lluny = _opcio(conn, "QQQ")
    h = _historica_vots(conn, "H2019", 2019, m1, {partits[0]: 300, junts: 150, lluny: 5})
    r = eq.parelles(db, c.id)
    assert r["referencia"]["id"] == h and r["convocatoria"]["id"] == c.id
    assert partits[1] in [o["id"] for o in r["noves"]] and partits[0] not in [o["id"] for o in r["noves"]]
    assert {o["siglas"] for o in r["absents"]} == {"JUNTS", "QQQ"}
    assert [(s["nova"]["id"], s["absent"]["siglas"]) for s in r["suggeriments"]] == [(partits[1], "JUNTS")]
    assert r["absents"][0]["anys"] == [2019]
    eq.relaciona(ctx, [partits[1], junts])
    r = eq.parelles(db, c.id, h)
    assert partits[1] not in [o["id"] for o in r["noves"]] and [o["siglas"] for o in r["absents"]] == ["QQQ"]
    assert r["suggeriments"] == []
    assert [o["siglas"] for o in eq.cerca(db, "junts catalunya") if o["id"] == junts][0] == "JUNTS"


def test_public_college_filter_once_per_name(db, conn, amb_dades):
    c, ms = amb_dades
    # two rows of the same college (two locals): the filter shows the name once and takes both
    a, b = (
        conn.execute(text("SELECT colegio_id FROM mesa WHERE id = :m"), {"m": m}).scalar() for m in ms[:2]
    )
    if a == b:
        pytest.skip("the synthetic mesas share a college")
    nom = conn.execute(text("SELECT nombre FROM colegio WHERE id = :c"), {"c": a}).scalar()
    conn.execute(text("UPDATE colegio SET nombre = :n WHERE id = :c"), {"n": f"  {nom.upper()} ", "c": b})
    svc.CACHE.clear()
    noms = [x["nombre"] for x in svc.territori(db, c.id)["collegis"]]
    assert len(noms) == len({" ".join(n.split()).casefold() for n in noms})
    r = svc.resum(db, c.id, collegi=a)
    assert (
        r["meses"]
        == conn.execute(
            text("SELECT COUNT(*) FROM mesa WHERE convocatoria_id = :c AND colegio_id IN (:a, :b)"),
            {"c": c.id, "a": a, "b": b},
        ).scalar()
    )


def test_admin_over_http(db, conn):
    junts, jxcat = _opcio(conn, "JUNTS"), _opcio(conn, "JxCAT")
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[require_admin] = lambda: SessionUser(
        "ada", "Ada Prova", Role.ADMIN, "j1", "csrf", 0, 0
    )
    base = "/api/v1/admin/partits-equivalents"
    with TestClient(app, base_url="https://testserver") as h:
        r = h.post(base, json={"opcions": [junts, jxcat]})
        assert r.status_code == 201, r.text
        gid = r.json()["grup_id"]
        assert [g["grup_id"] for g in h.get(base).json()] == [gid]
        assert h.get(f"{base}/opcions", params={"q": "jxcat"}).json()[0]["grup_id"] == gid
        assert h.post(base, json={"opcions": [junts]}).status_code == 422
        assert h.delete(f"{base}/opcions/{jxcat}").json() is None  # one left: undone
        assert h.get(base).json() == []
        gid = h.post(base, json={"opcions": [junts, jxcat]}).json()["grup_id"]
        assert h.delete(f"{base}/{gid}").status_code == 204
        assert h.delete(f"{base}/{gid}").status_code == 404
    app.dependency_overrides.pop(require_admin)
    with TestClient(app, base_url="https://testserver") as h:
        assert h.get(base).status_code == 401
        assert h.get("/api/v1/gestio/partits-equivalents").status_code == 404  # moved to admin
