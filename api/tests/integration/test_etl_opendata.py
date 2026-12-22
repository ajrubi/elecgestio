# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""The open data ETL (Pentaho, etl/*.ktr) reads ElecGestió instead of Oracle ELEC.

The SQL of each transformation is taken from the .ktr itself and run against the od_* views: the
columns must be the ones the .ktr writes to the CSV (same format as with Oracle) and only convocatòries
with the scrutiny closed (TANCADA) go out.
"""

import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import text

from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import publico as pub
from tests.integration import test_f3 as f3
from tests.integration import test_f4b as f4b
from tests.integration import test_f9_regidors as f9

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada
gestor, municipal = f4b.gestor, f9.municipal
ETL = Path(__file__).resolve().parents[3] / "etl"
if not ETL.is_dir():
    # The Pentaho transformations are internal and are not part of every copy of the repository.
    pytest.skip("etl/ is not available in this copy", allow_module_level=True)
# columns the .ktr adds after the query (sequence and variables of the Kettle properties)
AFEGIDES = ["ID", "CODI_ENS", "NOM_ENS"]


def _ktr(nom: str) -> tuple[str, list[str], list[str]]:
    """SQL of the TableInput, fields kept by SelectValues and fields of the CSV."""
    root = ET.parse(ETL / f"tr_public_eleccions_{nom}.ktr").getroot()
    pas = {s.findtext("type"): s for s in root.findall("step")}
    assert [c.findtext("name") for c in root.findall("connection")] == ["MYSQL_ELECGESTIO"]
    assert pas["TableInput"].findtext("connection") == "MYSQL_ELECGESTIO"
    selecciona = [f.findtext("name") for f in pas["SelectValues"].findall("fields/field")]
    csv = [f.findtext("name") for f in pas["TextFileOutput"].findall("fields/field")]
    return pas["TableInput"].findtext("sql"), selecciona, csv


def _executa(conn, sql):
    """Run it as Pentaho does: no parameters, so «D:» and «%d» go as they are."""
    cur = conn.connection.cursor()
    cur.execute(sql)
    cols = [c[0] for c in cur.description]
    return cols, [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


@pytest.mark.parametrize("nom", ["meses", "partits"])
def test_the_connection_uses_the_properties_and_ssl(nom):
    root = ET.parse(ETL / f"tr_public_eleccions_{nom}.ktr").getroot()
    c = root.find("connection")
    assert (c.findtext("type"), c.findtext("server"), c.findtext("password")) == (
        "MYSQL",
        "${MYSQL_ELECGESTIO_HOST}",
        "${MYSQL_ELECGESTIO_PASSWORD}",
    )
    attrs = {a.findtext("code"): a.findtext("attribute") for a in c.findall("attributes/attribute")}
    assert attrs["EXTRA_OPTION_MYSQL.useSSL"] == attrs["EXTRA_OPTION_MYSQL.requireSSL"] == "true"
    assert "ORACLE" not in (ETL / f"tr_public_eleccions_{nom}.ktr").read_text(encoding="utf-8")


def test_the_etl_writes_the_same_csv_from_elecgestio(gestor, ctx, db, conn, municipal, partits):
    a, b = partits[:2]
    conn.execute(text("UPDATE opcion SET entel = 17 WHERE id = :o"), {"o": a})
    conn.execute(
        text(
            "UPDATE convocatoria_opcion SET color = '#AB12CD' WHERE convocatoria_id = :c AND opcion_id = :o"
        ),
        {"c": municipal.id, "o": a},
    )
    f9._escruta(gestor, conn, municipal.id, 0, {a: 150, b: 50}, blancs=6, nuls=2)
    # a mesa without any vote per party, as the Senate ones migrated from Oracle
    buida = conn.execute(
        text("SELECT id FROM mesa WHERE convocatoria_id = :c AND NOT comunicada ORDER BY id LIMIT 1"),
        {"c": municipal.id},
    ).scalar_one()
    conn.execute(text("DELETE FROM voto_mesa WHERE mesa_id = :m"), {"m": buida})
    conn.execute(
        text("UPDATE convocatoria SET estado_escrutini = 'OBERTA' WHERE id = :c"), {"c": municipal.id}
    )
    db.expire_all()
    # open: provisional, not exported
    for nom in ("meses", "partits"):
        sql, _, _ = _ktr(nom)
        assert not [r for r in _executa(conn, sql)[1] if r["CODI_CONVOCATORIA"] == municipal.codigo]

    conv_svc.cambiar_estado(ctx, municipal.id, "escrutini", "TANCADA", confirmar=True)
    db.flush()
    pub.CACHE.clear()

    sql, selecciona, csv = _ktr("meses")
    cols, files = _executa(conn, sql)
    assert cols == [c for c in selecciona if c != "ID"] and csv == cols + AFEGIDES
    meses = [r for r in files if r["CODI_CONVOCATORIA"] == municipal.codigo]
    assert len(meses) == 90
    m = next(r for r in meses if r["COMUNICADA_MESA"] == "SI")
    assert (m["CODI_TIPUS_CONVOCATORIA"], m["DATA_CONVOCATORIA"][2], m["TOTALS_VOTS_MESA"]) == (
        "1",
        "/",
        "208",
    )
    assert m["CODI_DISTRICTE_SECCIO_MEDA"] == f"{m['DISTRICTE_MESA']}-{m['SECCIO_MESA']}-{m['MESA']}"
    assert all(isinstance(v, str) or v is None for v in m.values())

    sql, selecciona, csv = _ktr("partits")
    cols, files = _executa(conn, sql)
    assert cols == [c for c in selecciona if c != "ID"] and csv == cols + AFEGIDES
    vots = [r for r in files if r["CODI_CONVOCATORIA"] == municipal.codigo]
    fa = next(r for r in vots if r["CODI_PARTIT"] == str(a) and r["MESA_COMUNICADA"] == "SI")
    assert (fa["VOTS_PARTIT"], fa["TOTAL_REGIDORS"], fa["TOTAL_BLANCS_VOTS"], fa["TOTAL_NULS_VOTS"]) == (
        "150",
        "4",
        "6",
        "2",
    )
    assert fa["CODI_DISTRICTE_SECCIO"] == f"D:{fa['DISTRICTE_MESA']}-S:{fa['SECCIO_MESA']}"
    assert {r["TOTAL_REGIDORS"] for r in vots if r["CODI_PARTIT"] == str(b)} == {"1"}
    pendent = next(r for r in vots if r["MESA_COMUNICADA"] == "NO")
    assert (pendent["VOTS_PARTIT"], pendent["TOTAL_VOTS_MESA"]) == ("0", "0")  # 0 instead of empty, as Oracle
    # ENTEL = order on the ballot (not the catalogue field, which is 17 here) and colours in lower case
    orden = conn.execute(
        text("SELECT orden FROM convocatoria_opcion WHERE convocatoria_id = :c AND opcion_id = :o"),
        {"c": municipal.id, "o": a},
    ).scalar_one()
    assert (fa["ENTEL_PARTIT"], fa["COLOR_PARTIT"]) == (str(orden), "#ab12cd")
    # every mesa is there; one without votes per party (the Senate in Oracle) has one row without party
    per_mesa = Counter(r["CODI_DISTRICTE_SECCIO_MESA"] for r in vots)
    assert set(per_mesa) == {r["CODI_DISTRICTE_SECCIO_MEDA"] for r in meses}
    sense = [r for r in vots if r["CODI_PARTIT"] == "0"]
    assert sense and all(per_mesa[r["CODI_DISTRICTE_SECCIO_MESA"]] == 1 for r in sense)
    assert {(r["SIGLAS_PARTIT"], r["VOTS_PARTIT"], r["TOTAL_REGIDORS"]) for r in sense} == {(None, "0", "0")}
