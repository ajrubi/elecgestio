# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""CSV loads: census of a convocatoria and one-off migration of the Oracle data.

Synthetic data only: invented parties, convocatories and mesas.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.services import cens as cens_svc
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import migracio as mig
from tests.integration import test_f3 as f3

pytestmark = pytest.mark.mysql

db, ctx, colegios, http = f3.db, f3.ctx, f3.colegios, f3.http


# ================================================================== cens
def _cens_csv(files: list[tuple], capcalera="dist;secc;mesa;electores;nlocal") -> str:
    return "\n".join([capcalera] + [";".join(map(str, f)) for f in files]) + "\n"


@pytest.fixture
def conv(ctx, db):
    return f3._nova(ctx, codigo="CSV2099")


def test_census_csv_is_validated_then_loaded(ctx, db, conn, conv):
    contingut = _cens_csv(
        [
            ("01", "001", "A", 500, "Escola Inventada"),
            ("01", "001", "B", 420, ""),
            ("02", "3", "0001U", 380, ""),
        ]
        + [("0", "1", "A", 999, "")]  # district 0: loaded, not used to create mesas
    )
    r = cens_svc.importar_cens(ctx, conv.id, contingut, aplicar=False)
    assert not r["aplicat"] and not r["errors"]
    assert (r["meses"], r["electors"]) == (4, 2299)
    assert [d["districte"] for d in r["districtes"]] == [0, 1, 2]
    assert (
        conn.execute(
            text("SELECT COUNT(*) FROM censo_mesa WHERE convocatoria_id = :c"), {"c": conv.id}
        ).scalar()
        == 0
    )

    r = cens_svc.importar_cens(ctx, conv.id, contingut, aplicar=True)
    db.flush()
    assert r["aplicat"]
    row = conn.execute(
        text(
            "SELECT nlocal, electores FROM censo_mesa WHERE convocatoria_id = :c AND mesa = 'A' AND dist = '01'"
        ),
        {"c": conv.id},
    ).one()
    assert tuple(row) == ("Escola Inventada", 500)
    assert conv_svc.verificacion(ctx, conv.id)["cens_carregat"] == 4
    res = conv_svc.generar_mesas(ctx, conv.id)
    assert res["meses"] == 3  # without district 0
    assert res["colegis"] == 1 and len(res["meses_sense_colegi"]) == 2  # only 1-1-A has its local
    aud = conn.execute(
        text("SELECT accion, id_recurso FROM auditoria WHERE recurso = 'censo_mesa' ORDER BY id DESC LIMIT 1")
    ).one()
    assert tuple(aud) == ("IMPORTAR_CENS", str(conv.id))


def test_census_load_is_immutable(ctx, db, conv):
    contingut = _cens_csv([("1", "1", "A", 10, "")])
    cens_svc.importar_cens(ctx, conv.id, contingut, aplicar=True)
    db.flush()
    with pytest.raises(Conflict) as exc:
        cens_svc.importar_cens(ctx, conv.id, contingut, aplicar=False)
    assert exc.value.detail["meses"] == 1


@pytest.mark.parametrize(
    ("fila", "missatge"),
    [
        (("1", "1", "A", -5, ""), "Electors"),
        (("1", "x", "A", 5, ""), "secció"),
        (("1", "1", "", 5, ""), "obligatoris"),
        (("1", "1", "A1", 5, ""), "Lletra"),
    ],
)
def test_census_wrong_rows_are_reported(ctx, conv, fila, missatge):
    r = cens_svc.importar_cens(ctx, conv.id, _cens_csv([("1", "1", "B", 5, ""), fila]), aplicar=True)
    assert not r["aplicat"] and r["errors"][0]["linia"] == 3
    assert missatge.lower() in r["errors"][0]["error"].lower()


def test_census_repeated_mesa_after_normalising(ctx, conv):
    r = cens_svc.importar_cens(
        ctx, conv.id, _cens_csv([("1", "1", "A", 5, ""), ("001", "01", "a", 6, "")]), aplicar=False
    )
    assert "repetida" in r["errors"][0]["error"]


def test_census_with_personal_columns_is_rejected(ctx, conv):
    with pytest.raises(InvalidData) as exc:
        cens_svc.importar_cens(
            ctx, conv.id, "dist;secc;mesa;electores;NIE\n1;1;A;1;X0000000T\n", aplicar=False
        )
    assert exc.value.detail["columnes"] == ["nie"]


def test_census_old_process_column_is_ignored(ctx, conv):
    contingut = _cens_csv([(19, "1", "1", "A", 5)], capcalera="id_proceso;dist;secc;mesa;electores")
    r = cens_svc.importar_cens(ctx, conv.id, contingut, aplicar=False)
    assert not r["errors"] and r["meses"] == 1


def test_census_over_http(http, ctx, db, conv):
    url = f"/api/v1/admin/convocatories/{conv.id}/cens/importacio"
    body = {"contingut": _cens_csv([("1", "1", "A", 7, "")])}
    r = http.post(url, json=body)
    assert r.status_code == 200 and r.json()["meses"] == 1 and not r.json()["aplicat"]
    r = http.post(url + "?aplicar=true", json=body)
    assert r.status_code == 200 and r.json()["aplicat"]
    assert http.post(url, json=body).status_code == 409


# ================================================================== migració
def _csv(capcalera: str, files: list[str]) -> str:
    return "\n".join([capcalera, *files]) + "\n"


def _fitxers(**canvis) -> dict[str, str]:
    """Two historical convocatories of an invented city, with Oracle-like formats."""
    f = {
        "opcions": _csv(
            "IDOPC;TIPOOPC;SIGLAS;NOMBRE;ENTEL;IMPORTANT;COLOR;LOGO",
            [
                "8101;P;PINV;Partit Inventat;1;-1;#009dff;",
                "8102;P;AVA;Altra Via Ampla;2;0;abc;",
                "8103;P;VELL;Partit Vell;0;;#zzzzzz;",
                "8104;P;pinv;Partit Inventat (antic);0;0;#112233;",
            ],
        ),
        "convocatories": _csv(
            "IDCONV;IDTIPO;CODCONV;NOMBRE;FECHA;CERRADA;ESTADO;REGIDORS;HORAAVANCE1;HORAAVANCE2;HORAAVANCE3;PLENO;"
            "NOTASPLENO;NUMOPC;ID_PROCESO",
            [
                "8001;1;MX2011;Municipals inventades 2011;22/05/2011;-1;X;25;13:00;18:00;;11/06/2011;Ple;3;8802",
                "8002;4;CX2015;Congrés inventat 2015;2015-12-20 00:00:00;1;;;30/12/1899 13:00:00;18:00:00;;;;2;8808",
            ],
        ),
        "opcions_convocatoria": _csv(
            "IDCONV;IDOPC;ORDEN;COLOR;REGIDORS;NUMVOT;PORVOT;PORESC",
            [
                "8001;8101;1;;13;700;55,5;100",
                "8001;8102;2;#00FF00;12;550;44,5;100",
                "8001;8104;3;;0;0;0;100",
                "8002;8101;1;;;;;",
                "8002;8103;2;;;;;",
            ],
        ),
        "meses": _csv(
            "IDTAULA;IDCONV;DISTRITO;SECCION;MESA;REPRESENTANTE;DIGITO;ABIERTA;COMUNICADA;CENSO;AVANCE1;AVANCE2;"
            "AVANCE3;NULOS;BLANCOS;HORA;VOTSTAULA",
            [
                "8501;8001;1;1;A;x;1;-1;-1;1500;200;500;0;10;20;30/12/1899 21:15:00;1280",
                "8502;8001;1;1;B;;;-1;-1;900;100;400;0;0;0;21:30;0",
                "8503;8002;1;1;A;;;-1;-1;1000;150;450;0;5;5;22:00;610",
            ],
        ),
        "vots": _csv(
            "IDTAULA;IDOPC;VOTS;ORDEN",
            ["8501;8101;700;1", "8501;8102;550;2", "8501;8104;0;3", "8503;8101;400;1", "8503;8103;200;2"],
        ),
    }
    f.update(canvis)
    return f


# Step by step: each file is validated against what the previous steps left in the database.
def _aplica(ctx, db, fitxers, fins: str | None = None) -> dict:
    """Apply the steps in order up to `fins` (excluded); without `fins`, the five."""
    r = {}
    for pas in mig.PASSOS:
        if pas == fins:
            break
        r[pas] = mig.migrar_pas(ctx, pas, fitxers[pas], aplicar=True)
        assert r[pas]["aplicat"], r[pas]["errors"]
        db.flush()
    return r


def test_migration_validates_each_step_without_writing(ctx, db, conn):
    f = _fitxers()
    r = mig.migrar_pas(ctx, "opcions", f["opcions"], aplicar=False)
    assert not r["errors"] and not r["aplicat"] and r["files"] == 4
    assert any("zzzzzz" in a for a in r["avisos"])  # invalid colour → grey, with a warning
    assert any("PINV" in a or "pinv" in a for a in r["avisos"])  # repeated siglas
    assert [m["id"] for m in r["mostra"]] == [8101, 8102, 8103, 8104]  # records that will be added
    assert r["controls"] == [
        {"id": None, "codi": "Total", "opcions": 4, "actives": 3, "principals": 1, "diferencies": None}
    ]
    assert conn.execute(text("SELECT COUNT(*) FROM opcion WHERE id > 8100")).scalar() == 0
    # TBELECCIONS cannot be validated before TBOPCIONS is applied
    with pytest.raises(Conflict) as exc:
        mig.migrar_pas(ctx, "convocatories", f["convocatories"], aplicar=False)
    assert "pas 1" in exc.value.message


def test_migration_step_by_step_with_oracle_ids(ctx, db, conn):
    f = _fitxers()
    r = _aplica(ctx, db, f)
    for pas, res in r.items():
        assert all(not any(c["diferencies"].values()) for c in res["controls"]), pas
    assert r["opcions_convocatoria"]["files"] == 5 and r["opcions_convocatoria"]["files_extra"] == {
        "resultats_historics": 3
    }
    ctl = {c["codi"]: c for c in r["meses"]["controls"]}
    assert (ctl["MX2011"]["meses"], ctl["MX2011"]["cens"], ctl["CX2015"]["total"]) == (2, 2400, 610)
    assert not any("VOTSTAULA" in a for a in r["vots"]["avisos"])  # every scrutinised total adds up
    conv = conn.execute(text("SELECT * FROM convocatoria WHERE id = 8001")).mappings().one()
    assert (conv["codigo"], conv["num_avances"], conv["num_regidores"]) == ("MX2011", 2, 25)
    # The migrated seats also go to convocatoria_opcion (od_resultados.TOTAL_REGIDORS)
    seients = conn.execute(
        text(
            "SELECT opcion_id, regidores FROM convocatoria_opcion WHERE convocatoria_id = 8001 ORDER BY orden"
        )
    ).all()
    assert [tuple(x) for x in seients] == [(8101, 13), (8102, 12), (8104, 0)]
    assert dict(
        conn.execute(
            text("SELECT CODI_PARTIT, TOTAL_REGIDORS FROM od_resultados WHERE CODI_CONVOCATORIA = 'MX2011'")
        ).all()
    ) == {8101: 13, 8102: 12, 8104: 0}
    assert "id_proceso" not in conv  # the old ID_PROCESO column of the export is ignored
    assert (conv["estado_participacio"], conv["estado_escrutini"], conv["vigente"]) == (
        "TANCADA",
        "TANCADA",
        0,
    )
    assert str(conv["hora_avance1"]) == "13:00:00" and str(conv["fecha_pleno"]) == "2011-06-11"
    c2 = conn.execute(text("SELECT fecha, hora_avance1 FROM convocatoria WHERE id = 8002")).one()
    assert (str(c2[0]), str(c2[1])) == ("2015-12-20", "13:00:00")
    ops = dict(
        conn.execute(
            text("SELECT id, CONCAT(color, '/', activa, '/', principal) FROM opcion WHERE id > 8100")
        ).all()
    )
    assert ops == {8101: "#009DFF/0/1", 8102: "#AABBCC/1/0", 8103: "#BDBDBD/1/0", 8104: "#112233/1/0"}
    mesa = conn.execute(text("SELECT * FROM mesa WHERE id = 8501")).mappings().one()
    assert (mesa["abierta"], mesa["comunicada"], mesa["total_votos"], str(mesa["hora_comunicada"])) == (
        1,
        1,
        1280,
        "21:15:00",
    )
    hist = conn.execute(
        text(
            "SELECT votos, pct_votos FROM resultado_historico WHERE convocatoria_id = 8001 AND opcion_id = 8101"
        )
    ).one()
    assert (hist[0], str(hist[1])) == (700, "55.5000")
    assert conn.execute(text("SELECT SUM(votos) FROM voto_mesa WHERE convocatoria_id = 8002")).scalar() == 600
    assert conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'MIGRACIO_PAS'")).scalar() == 5
    e = mig.estat(ctx)
    assert e["aplicada"]["usuari"] == "admin1" and e["seguent"] is None and e["pot_desfer"] == "vots"
    fin = {c["codi"]: c for c in e["conciliacio"]}
    assert (fin["CX2015"]["vots"], fin["CX2015"]["participacio"]) == (600, 61.0)
    with pytest.raises(Conflict):
        mig.migrar_pas(ctx, "vots", f["vots"], aplicar=False)


def test_migration_state_shows_applied_and_next_step(ctx, db):
    _aplica(ctx, db, _fitxers(), fins="opcions_convocatoria")
    e = mig.estat(ctx)
    assert e["aplicada"] is None
    assert (e["seguent"], e["pot_desfer"]) == ("opcions_convocatoria", "convocatories")
    assert [bool(f["aplicat"]) for f in e["fitxers"]] == [True, True, False, False, False]
    assert e["fitxers"][1]["aplicat"]["files"] == 2
    assert {c["codi"] for c in e["conciliacio"]} == {"MX2011", "CX2015"}


def test_undo_only_the_last_step_and_repeat_it(ctx, db, conn):
    f = _fitxers()
    _aplica(ctx, db, f, fins="vots")
    with pytest.raises(Conflict) as exc:
        mig.desfer_pas(ctx, "convocatories")
    assert "TBTAULES" in exc.value.message
    r = mig.desfer_pas(ctx, "meses")
    db.flush()
    assert r["esborrats"] == 3 and r["seguent"] == "meses"
    assert conn.execute(text("SELECT COUNT(*) FROM mesa WHERE convocatoria_id IN (8001, 8002)")).scalar() == 0
    # undo back to the start
    for pas in ("opcions_convocatoria", "convocatories", "opcions"):
        mig.desfer_pas(ctx, pas)
        db.flush()
    assert conn.execute(text("SELECT COUNT(*) FROM opcion WHERE id > 8100")).scalar() == 0
    assert conn.execute(text("SELECT COUNT(*) FROM convocatoria WHERE id IN (8001, 8002)")).scalar() == 0
    assert mig.estat(ctx)["seguent"] == "opcions"
    assert conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'MIGRACIO_DESFER'")).scalar() == 4
    # and the whole migration can be done again
    _aplica(ctx, db, f)
    assert mig.estat(ctx)["aplicada"]


def test_undo_is_refused_when_new_data_uses_a_migrated_party(ctx, db, conn):
    _aplica(ctx, db, _fitxers(), fins="convocatories")
    nova = f3._nova(ctx, codigo="NOU2099")
    conn.execute(
        text("INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden) VALUES (:c, 8102, 1)"),
        {"c": nova.id},
    )
    with pytest.raises(Conflict) as exc:
        mig.desfer_pas(ctx, "opcions")
    assert "depenen" in exc.value.message
    assert conn.execute(text("SELECT COUNT(*) FROM opcion WHERE id > 8100")).scalar() == 4


@pytest.mark.parametrize(
    ("fitxer", "fila", "missatge"),
    [
        ("meses", "8504;8001;1;2;A;;;0;0;100;150;0;0;0;0;;0", "supera el cens"),
        ("meses", "8504;8001;1;2;A;;;0;0;100;50;40;0;0;0;;0", "ordre"),
        ("meses", "8504;8001;1;1;a;;;0;0;100;0;0;0;0;0;;0", "repetida"),
        ("meses", "8504;8999;1;2;A;;;0;0;100;0;0;0;0;0;;0", "TBELECCIONS"),
        ("vots", "8502;8103;5;1", "TBELEOPC"),
        ("vots", "8502;8101;-1;1", "menor"),
        ("vots", "8999;8101;1;1", "TBTAULES"),
        ("opcions_convocatoria", "8002;8102;2;;;;;", "ORDEN 2 repetit"),
        ("opcions_convocatoria", "8002;8999;3;;;;;", "TBOPCIONS"),
    ],
)
def test_migration_reports_wrong_rows(ctx, db, conn, fitxer, fila, missatge):
    fitxers = _fitxers()
    fitxers[fitxer] = fitxers[fitxer] + fila + "\n"
    _aplica(ctx, db, fitxers, fins=fitxer)
    r = mig.migrar_pas(ctx, fitxer, fitxers[fitxer], aplicar=True)
    assert not r["aplicat"]
    assert any(missatge.lower() in e["error"].lower() and e["fitxer"] == fitxer for e in r["errors"]), r[
        "errors"
    ]
    assert mig.estat(ctx)["seguent"] == fitxer


def test_migration_step_needs_its_file(ctx):
    r = mig.migrar_pas(ctx, "opcions", "", aplicar=False)
    assert any(e["fitxer"] == "opcions" and "TBOPCIONS" in e["error"] for e in r["errors"])


def test_migration_rejects_ids_already_in_elecgestio(ctx, db):
    f3._nova(ctx, codigo="MX2011")
    _aplica(ctx, db, _fitxers(), fins="convocatories")
    r = mig.migrar_pas(ctx, "convocatories", _fitxers()["convocatories"], aplicar=False)
    assert any("MX2011" in e["error"] for e in r["errors"])


def test_migration_open_convocatoria_when_another_is_vigent(ctx, db):
    vigent = f3._nova(ctx, codigo="VIG2099")
    conv_svc.marcar_vigente(ctx, vigent.id)
    db.flush()
    fitxers = _fitxers()
    fitxers["convocatories"] = fitxers["convocatories"].replace("2015-12-20 00:00:00;1;", "2015-12-20;0;")
    _aplica(ctx, db, fitxers, fins="convocatories")
    r = mig.migrar_pas(ctx, "convocatories", fitxers["convocatories"], aplicar=False)
    assert any("VIG2099" in e["error"] for e in r["errors"])


def test_old_one_shot_migration_closes_the_steps(ctx, db, conn):
    conn.execute(
        text("INSERT INTO auditoria (usuario, accion, recurso) VALUES ('admin0', 'MIGRACIO', 'migracio')")
    )
    e = mig.estat(ctx)
    assert e["aplicada"]["usuari"] == "admin0" and e["seguent"] is None and e["pot_desfer"] is None
    with pytest.raises(Conflict):
        mig.migrar_pas(ctx, "opcions", _fitxers()["opcions"], aplicar=False)


def test_migration_over_http(http, db):
    f = _fitxers()
    r = http.get("/api/v1/admin/migracio")
    assert r.status_code == 200 and r.json()["aplicada"] is None and r.json()["seguent"] == "opcions"
    r = http.post("/api/v1/admin/migracio/opcions", json={"contingut": f["opcions"]})
    assert r.status_code == 200 and not r.json()["errors"] and not r.json()["aplicat"]
    r = http.post("/api/v1/admin/migracio/opcions?aplicar=true", json={"contingut": f["opcions"]})
    assert r.status_code == 200 and r.json()["aplicat"]
    assert http.post("/api/v1/admin/migracio/meses", json={"contingut": f["meses"]}).status_code == 409
    assert http.post("/api/v1/admin/migracio/xxx", json={"contingut": "a"}).status_code == 404
    r = http.post("/api/v1/admin/migracio/opcions/desfer")
    assert r.status_code == 200 and r.json()["seguent"] == "opcions" and r.json()["esborrats"] == 4
