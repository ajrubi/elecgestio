# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Participació of a convocatòria loaded from a CSV or Excel file.

Synthetic data only: the 90 invented mesas of test_f3.
"""

from __future__ import annotations

import base64
import io
import json
from datetime import time

import pytest
from openpyxl import Workbook
from sqlalchemy import text

from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.services import inicializaciones as ini
from elecgestio_api.services import participacio_fitxer as svc
from tests.integration import test_f3 as f3

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada, http = (
    f3.db,
    f3.ctx,
    f3.censo,
    f3.colegios,
    f3.partits,
    f3.preparada,
    f3.http,
)

CAPCALERA = "Districte;Secció;Mesa;Lletres;Cens;Col·legi;Acta de constitució;Primer avanç;Segon avanç"


@pytest.fixture
def proves(db, conn, preparada):
    f3._estats(conn, preparada.id, "PROVES", None)
    db.expire_all()
    return preparada


def _meses(conn, conv_id, n=3):
    return [
        dict(r)
        for r in conn.execute(
            text(
                "SELECT id, distrito, seccion, letra, censo, version FROM mesa WHERE convocatoria_id = :c "
                "ORDER BY distrito, seccion, letra LIMIT :n"
            ),
            {"c": conv_id, "n": n},
        ).mappings()
    ]


def _fila(m, acta="Sí", a1=10, a2=20, cens=None, extra=""):
    return (
        f"{m['distrito']};{m['seccion']};{m['letra']};A-K;{m['censo'] if cens is None else cens};"
        f"ESCOLA INVENTADA;{acta};{a1};{a2}{extra}"
    )


def _csv(files, capcalera=CAPCALERA):
    return "\n".join([capcalera, *files]) + "\n"


def _mesa(conn, mid):
    return conn.execute(text("SELECT * FROM mesa WHERE id = :m"), {"m": mid}).mappings().one()


def _importa(ctx, conv, contingut=None, xlsx=None, aplicar=False, hora=None):
    return svc.importar(
        ctx,
        conv.id,
        nom="participacio.csv",
        contingut=contingut,
        xlsx=xlsx,
        hora_constitucio=hora,
        aplicar=aplicar,
    )


def test_validates_then_loads_with_default_hours(ctx, db, conn, proves):
    ms = _meses(conn, proves.id)
    contingut = _csv([_fila(ms[0]), _fila(ms[1], acta="No", a1=0, a2=0), _fila(ms[2], a1=5, a2=5)])
    r = _importa(ctx, proves, contingut)
    assert not r["errors"] and not r["aplicat"]
    assert (r["meses"], r["constituides"], r["suma"]["avanc1"], r["suma"]["avanc2"]) == (3, 2, 15, 25)
    assert r["columnes_ignorades"] == ["Lletres", "Col·legi"]
    assert "constitució" in r["avisos"][0] and "09:00" in r["avisos"][0]  # no hours in the file
    assert r["mostra"][0]["hora_constitucio"] == "09:00" and r["mostra"][0]["hora_avanc1"] == "11:00"
    assert _mesa(conn, ms[0]["id"])["avance1"] == 0  # nothing written yet

    r = _importa(ctx, proves, contingut, aplicar=True, hora=time(8, 30))
    db.flush()
    assert r["aplicat"] and r["canviades"] == 2  # the closed mesa without advances did not change
    m = _mesa(conn, ms[0]["id"])
    assert (m["abierta"], m["avance1"], m["avance2"], m["avance3"]) == (
        1,
        10,
        20,
        0,
    )  # 3 advances: the file has no 3r avanç, so it keeps its value (0)
    assert (str(m["hora_constitucion"]), str(m["hora_avance1"]), str(m["hora_avance2"])) == (
        "8:30:00",
        "11:00:00",
        "14:00:00",
    )
    assert m["version"] == ms[0]["version"] + 1
    assert _mesa(conn, ms[1]["id"])["hora_constitucion"] is None
    aud = conn.execute(
        text("SELECT valor_nuevo FROM auditoria WHERE accion = 'IMPORTAR_PARTICIPACIO'")
    ).scalar_one()
    assert json.loads(aud)["canviades"] == 2


def test_hours_from_the_file(ctx, db, conn, proves):
    ms = _meses(conn, proves.id, 1)
    capcalera = CAPCALERA + ";Hora de constitució;Hora primer avanç;Hora segon avanç"
    contingut = _csv([_fila(ms[0], extra=";08:47;11.05;14:10:30")], capcalera)
    r = _importa(ctx, proves, contingut, aplicar=True)
    db.flush()
    assert r["aplicat"] and not any("Files sense hora" in a for a in r["avisos"])
    m = _mesa(conn, ms[0]["id"])
    assert (str(m["hora_constitucion"]), str(m["hora_avance1"]), str(m["hora_avance2"])) == (
        "8:47:00",
        "11:05:00",
        "14:10:30",
    )


def test_excel_file(ctx, db, conn, proves):
    ms = _meses(conn, proves.id, 2)
    wb = Workbook()
    full = wb.active
    full.append([None])  # an empty first row is skipped
    full.append(
        [
            "Districte",
            "Secció",
            "Mesa",
            "Lletres",
            "Cens",
            "Col·legi",
            "Acta de constitució",
            "Primer avanç",
            "Segon avanç",
        ]
    )
    for m in ms:
        full.append([m["distrito"], m["seccion"], m["letra"], "A-K", m["censo"], "ESCOLA", "Sí", 12.0, 30])
    full.append([ms[0]["distrito"], ms[0]["seccion"], ms[0]["letra"], "", None, "", "Sí", 1, 2])  # repeated
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = base64.b64encode(buf.getvalue()).decode()
    r = _importa(ctx, proves, xlsx=xlsx)
    assert r["total_errors"] == 1 and "repetida" in r["errors"][0]["error"] and r["errors"][0]["linia"] == 5
    full.delete_rows(5)
    buf = io.BytesIO()
    wb.save(buf)
    r = _importa(ctx, proves, xlsx=base64.b64encode(buf.getvalue()).decode(), aplicar=True)
    db.flush()
    assert r["aplicat"] and r["suma"]["avanc1"] == 24
    assert _mesa(conn, ms[1]["id"])["avance2"] == 30


@pytest.mark.parametrize(
    ("fila", "missatge"),
    [
        ("9;99;Z;A-K;1;X;Sí;1;2", "No hi ha cap mesa"),
        (None, "no pot ser inferior"),  # avanç 2 < avanç 1
        (None, "no pot superar el cens"),
        (None, "Sí o No"),
        (None, "enter"),
    ],
)
def test_all_or_nothing_with_line_errors(ctx, db, conn, proves, fila, missatge):
    ms = _meses(conn, proves.id, 2)
    dolenta = (
        fila
        or {
            "no pot ser inferior": _fila(ms[1], a1=30, a2=20),
            "no pot superar el cens": _fila(ms[1], a1=1, a2=ms[1]["censo"] + 1),
            "Sí o No": _fila(ms[1], acta="potser"),
            "enter": _fila(ms[1], a1="deu"),
        }[missatge]
    )
    r = _importa(ctx, proves, _csv([_fila(ms[0]), dolenta]), aplicar=True)
    assert not r["aplicat"] and r["total_errors"] == 1
    assert r["errors"][0]["linia"] == 3 and missatge.lower() in r["errors"][0]["error"].lower(), r["errors"]
    assert _mesa(conn, ms[0]["id"])["avance1"] == 0  # the good row was not loaded either


def test_census_difference_is_a_warning(ctx, db, conn, proves):
    ms = _meses(conn, proves.id, 1)
    r = _importa(ctx, proves, _csv([_fila(ms[0], cens=ms[0]["censo"] + 7)]), aplicar=True)
    db.flush()
    assert r["aplicat"] and any("cens del fitxer" in a for a in r["avisos"])
    assert _mesa(conn, ms[0]["id"])["censo"] == ms[0]["censo"]


def test_missing_columns_do_not_change_and_headers_are_flexible(ctx, db, conn, proves):
    ms = _meses(conn, proves.id, 1)
    conn.execute(
        text("UPDATE mesa SET abierta = 1, hora_constitucion = '08:15' WHERE id = :m"), {"m": ms[0]["id"]}
    )
    db.expire_all()
    contingut = _csv(
        [f"{ms[0]['distrito']},{ms[0]['seccion']},{ms[0]['letra'].lower()},7"],
        "DISTRICTE,seccio,MESA,Avanç 1",
    )
    r = _importa(ctx, proves, contingut, aplicar=True)
    db.flush()
    m = _mesa(conn, ms[0]["id"])
    assert r["aplicat"] and (m["abierta"], str(m["hora_constitucion"]), m["avance1"]) == (1, "8:15:00", 7)


def test_mandatory_columns(ctx, proves):
    with pytest.raises(InvalidData) as exc:
        _importa(ctx, proves, "Districte;Secció;Cens\n1;1;10\n")
    assert exc.value.detail["falten"] == ["mesa"]


def test_only_with_participacio_in_proves_or_oberta(ctx, conn, preparada):
    with pytest.raises(Conflict) as exc:
        _importa(ctx, preparada, _csv([]))
    assert exc.value.detail["codi"] == "MODUL_NO_OBERT"


def test_initialisation_clears_the_hours(ctx, db, conn, proves):
    ms = _meses(conn, proves.id, 1)
    _importa(ctx, proves, _csv([_fila(ms[0])]), aplicar=True)
    db.flush()
    ini.ejecutar(ctx, proves.id, "INI-4", codigo_confirmacion="C2099", modul="participacio")
    db.expire_all()
    m = _mesa(conn, ms[0]["id"])
    assert (m["abierta"], m["hora_constitucion"], m["avance1"], m["hora_avance1"]) == (0, None, 0, None)


def test_over_http(http, conn, proves):
    ms = _meses(conn, proves.id, 1)
    url = f"/api/v1/admin/convocatories/{proves.id}/participacio/importacio"
    body = {"nom": "p.csv", "contingut": _csv([_fila(ms[0])]), "hora_constitucio": "08:00"}
    r = http.post(url, json=body)
    assert (
        r.status_code == 200
        and not r.json()["aplicat"]
        and r.json()["mostra"][0]["hora_constitucio"] == "08:00"
    )
    r = http.post(url + "?aplicar=true", json=body)
    assert r.status_code == 200 and r.json()["aplicat"]
    assert http.post(url, json={"nom": "x.xlsx", "xlsx": "no-és-base64!"}).status_code == 422
