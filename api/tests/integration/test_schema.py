# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Schema tests: constraints, views and permissions on MySQL 8.x."""

import re
import subprocess

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

from elecgestio_api.db.models import Base

from .conftest import REPO_DIR, TEST_DB

pytestmark = pytest.mark.mysql

ELECTOR_COLUMNS = {
    "nie",
    "nombre_elector",
    "ape1",
    "ape2",
    "domi1",
    "domi2",
    "domi3",
    "enti1",
    "enti2",
    "enti3",
    "cpostal",
    "cpron",
    "cnmun",
    "fnac",
    "sexo",
    "ident",
    "cpostam",
    "nia",
    "gesco",
    "norden",
    "nacionalidad",
    "intencionvoto",
    "dni",
    "nif",
    "papell",
    "sapell",
    "fecnac",
    "numide",
    "numele",
}


# ---------- helpers (synthetic data only) ----------
def _conv(c, codigo="T2026", estado="PREPARACIO", vigente=False, num_avances=3, escrutini=None):
    """`estado` is the participació state; `escrutini` defaults to the same value."""
    c.execute(
        text(
            "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, estado_participacio, "
            "estado_escrutini, vigente, num_avances, hora_avance1, hora_avance2, hora_avance3) "
            "VALUES (4, :c, 'Convocatòria de prova', '2026-11-29', :e, :x, :v, :n, '13:00', '18:00', '20:00')"
        ),
        {
            "c": codigo,
            "e": estado,
            "x": escrutini or estado,
            "v": vigente,
            "n": num_avances,
        },
    )
    return c.execute(text("SELECT id FROM convocatoria WHERE codigo=:c"), {"c": codigo}).scalar_one()


def _opcion(c, siglas="AAA", color="#AABBCC"):
    c.execute(
        text("INSERT INTO opcion (nombre, siglas, color) VALUES (:n, :s, :col)"),
        {"n": f"Partit {siglas}", "s": siglas, "col": color},
    )
    return c.execute(text("SELECT id FROM opcion WHERE siglas=:s AND activa"), {"s": siglas}).scalar_one()


def _mesa(c, conv_id, censo=500, letra="A"):
    c.execute(
        text(
            "INSERT INTO mesa (convocatoria_id, distrito, seccion, letra, censo) VALUES (:cv, 1, 1, :l, :ce)"
        ),
        {"cv": conv_id, "l": letra, "ce": censo},
    )
    return c.execute(
        text("SELECT id FROM mesa WHERE convocatoria_id=:cv AND letra=:l"), {"cv": conv_id, "l": letra}
    ).scalar_one()


# ---------- structure ----------
def test_seed_tipos_y_ens(conn):
    tipos = dict(conn.execute(text("SELECT id, permite_nuevas FROM tipo_convocatoria")).all())
    assert set(tipos) == {1, 2, 3, 4, 5, 6}
    assert tipos[5] == 0  # Senat: només històric
    assert conn.execute(text("SELECT codi_ens FROM config_ens")).scalar_one() == "818460009"


def test_orm_models_match_schema(db_url):
    insp = inspect(create_engine(db_url))
    for table in Base.metadata.sorted_tables:
        db_cols = {c["name"] for c in insp.get_columns(table.name)}
        model_cols = {c.name for c in table.columns}
        assert model_cols <= db_cols, f"{table.name}: {model_cols - db_cols}"


def test_no_elector_personal_data_columns(db_url):
    insp = inspect(create_engine(db_url))
    for table in insp.get_table_names():
        cols = {c["name"].lower() for c in insp.get_columns(table)}
        assert not cols & ELECTOR_COLUMNS, f"{table} has elector columns: {cols & ELECTOR_COLUMNS}"


# ---------- constraints ----------
def test_only_one_vigente(conn):
    _conv(conn, "A1", vigente=True)
    with pytest.raises(IntegrityError):
        _conv(conn, "A2", vigente=True)


def test_codigo_unico(conn):
    _conv(conn, "DUP")
    with pytest.raises(IntegrityError):
        _conv(conn, "DUP")


@pytest.mark.parametrize("color", ["#abcdef", "red", "#12345", "#GGGGGG"])
def test_color_invalido_rechazado(conn, color):
    with pytest.raises((IntegrityError, OperationalError)):
        _opcion(conn, "BAD", color)


def test_siglas_unicas_entre_activas(conn):
    _opcion(conn, "SIG")
    with pytest.raises(IntegrityError):
        _opcion(conn, "SIG")
    conn.execute(text("UPDATE opcion SET activa = FALSE WHERE siglas='SIG'"))
    _opcion(conn, "SIG")  # una inactiva + una activa: permès


def test_avances_iguales_permitidos_y_decrecientes_rechazados(conn):
    m = _mesa(conn, _conv(conn))
    conn.execute(text("UPDATE mesa SET avance1=125, avance2=125, avance3=125 WHERE id=:m"), {"m": m})
    with pytest.raises((IntegrityError, OperationalError)):
        conn.execute(text("UPDATE mesa SET avance2=100 WHERE id=:m"), {"m": m})


def test_avances_hasta_el_censo(conn):
    """Avanç1 ≤ avanç2 ≤ avanç3 ≤ cens (an avanç equal to the census is allowed)."""
    m = _mesa(conn, _conv(conn), censo=500)
    conn.execute(text("UPDATE mesa SET avance1=400, avance2=500, avance3=500 WHERE id=:m"), {"m": m})
    for col in ("avance1", "avance2", "avance3"):
        with pytest.raises((IntegrityError, OperationalError)):
            conn.execute(text(f"UPDATE mesa SET {col}=501 WHERE id=:m"), {"m": m})  # noqa: S608


def test_total_votos_hasta_el_censo_e_independiente_de_los_avances(conn):
    """Total ≤ cens; no relation with the avanços (a mesa with votes and no avanços is valid)."""
    m = _mesa(conn, _conv(conn), censo=500)
    conn.execute(text("UPDATE mesa SET total_votos=500, avance3=0 WHERE id=:m"), {"m": m})
    conn.execute(text("UPDATE mesa SET avance1=10, avance2=20, avance3=30 WHERE id=:m"), {"m": m})
    with pytest.raises((IntegrityError, OperationalError)):
        conn.execute(text("UPDATE mesa SET total_votos=501 WHERE id=:m"), {"m": m})


def test_valores_negativos_rechazados(conn):
    m = _mesa(conn, _conv(conn))
    with pytest.raises((IntegrityError, OperationalError)):
        conn.execute(text("UPDATE mesa SET nulos=-1 WHERE id=:m"), {"m": m})


def test_voto_de_opcion_de_otra_convocatoria_rechazado(conn):
    c1, c2 = _conv(conn, "C1"), _conv(conn, "C2")
    op = _opcion(conn, "X1")
    conn.execute(
        text("INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden) VALUES (:c, :o, 1)"),
        {"c": c2, "o": op},
    )
    m = _mesa(conn, c1)
    with pytest.raises(IntegrityError):
        conn.execute(
            text("INSERT INTO voto_mesa (mesa_id, opcion_id, convocatoria_id, votos) VALUES (:m, :o, :c, 0)"),
            {"m": m, "o": op, "c": c1},
        )


def test_orden_entel_unico_por_convocatoria(conn):
    c = _conv(conn)
    o1, o2 = _opcion(conn, "P1"), _opcion(conn, "P2")
    conn.execute(
        text(
            "INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden, color) VALUES (:c, :o, 1, NULL)"
        ),
        {"c": c, "o": o1},
    )
    with pytest.raises(IntegrityError):
        conn.execute(
            text(
                "INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden, color) VALUES (:c, :o, 1, NULL)"
            ),
            {"c": c, "o": o2},
        )


# ---------- open data views ----------
def _conv_con_datos(conn, estado, escrutini=None):
    escrutini = escrutini or estado
    codigo = f"OD{estado[:3]}{escrutini[:3]}"
    c = _conv(conn, codigo, estado=estado, escrutini=escrutini)
    o = _opcion(conn, f"O{estado[:3]}{escrutini[:3]}")
    conn.execute(
        text(
            "INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden, color) VALUES (:c, :o, 1, NULL)"
        ),
        {"c": c, "o": o},
    )
    m = _mesa(conn, c)
    conn.execute(text("INSERT INTO voto_mesa VALUES (:m, :o, :c, 10)"), {"m": m, "o": o, "c": c})
    conn.execute(
        text(
            "UPDATE mesa SET avance1=5, avance2=8, avance3=12, nulos=1, blancos=1, "
            "total_votos=12, comunicada=TRUE, hora_comunicada='21:30' WHERE id=:m"
        ),
        {"m": m},
    )
    return codigo


@pytest.mark.parametrize("view", ["od_convocatorias", "od_mesas", "od_votos", "od_totales", "od_resultados"])
@pytest.mark.parametrize(
    "estado,visible", [("PREPARACIO", False), ("PROVES", False), ("OBERTA", True), ("TANCADA", True)]
)
def test_od_views_only_publish_oberta_tancada(conn, view, estado, visible):
    codigo = _conv_con_datos(conn, estado)
    n = conn.execute(
        text(f"SELECT COUNT(*) FROM {view} WHERE CODI_CONVOCATORIA = :c"), {"c": codigo}
    ).scalar_one()
    assert (n > 0) is visible


def test_od_totales_y_resultados_calculos(conn):
    codigo = _conv_con_datos(conn, "OBERTA")
    tot = (
        conn.execute(text("SELECT * FROM od_totales WHERE CODI_CONVOCATORIA=:c"), {"c": codigo})
        .mappings()
        .one()
    )
    assert tot["TOTAL_VOTS_PARTITS"] == 10
    assert tot["TOTAL_VOTS_VALIDS"] == 11  # partits + blancs
    assert tot["TOTAL_VOTS"] == 12
    assert float(tot["PCT_ESCRUTAT_MESES"]) == 100.0
    res = (
        conn.execute(text("SELECT * FROM od_resultados WHERE CODI_CONVOCATORIA=:c"), {"c": codigo})
        .mappings()
        .one()
    )
    assert float(res["PCT_VOTS_VALIDS"]) == round(100 * 10 / 11, 2)
    assert res["ENTEL_PARTIT"] == 1
    mesa = (
        conn.execute(text("SELECT * FROM od_mesas WHERE CODI_CONVOCATORIA=:c"), {"c": codigo})
        .mappings()
        .one()
    )
    assert mesa["CODI_DISTRICTE_SECCIO_MESA"] == "1-1-A"
    assert mesa["COMUNICADA_MESA"] == "SI"
    assert mesa["AVAN3_MESA"] == 12
    assert mesa["CODI_ENS"] == "818460009"


PUBLICABLE = {"PREPARACIO": False, "PROVES": False, "OBERTA": True, "TANCADA": True}


@pytest.mark.parametrize("participacio", list(PUBLICABLE))
@pytest.mark.parametrize("escrutini", list(PUBLICABLE))
def test_od_views_publish_each_module_by_its_own_state(conn, participacio, escrutini):
    """Avanços/obertura follow the participació state; votes follow the escrutini state."""
    codigo = _conv_con_datos(conn, participacio, escrutini)
    p, e = PUBLICABLE[participacio], PUBLICABLE[escrutini]

    def rows(view):
        return (
            conn.execute(text(f"SELECT * FROM {view} WHERE CODI_CONVOCATORIA=:c"), {"c": codigo})  # noqa: S608
            .mappings()
            .all()
        )

    conv = rows("od_convocatorias")
    assert bool(conv) is (p or e)
    mesas, totales = rows("od_mesas"), rows("od_totales")
    assert bool(mesas) is (p or e) and bool(totales) is (p or e)
    assert bool(rows("od_votos")) is e
    assert bool(rows("od_resultados")) is e
    if conv:
        assert conv[0]["ESTAT_PARTICIPACIO"] == participacio
        assert conv[0]["ESTAT_ESCRUTINI"] == escrutini
    if mesas:
        m, t = mesas[0], totales[0]
        assert (m["AVAN1_MESA"], m["AVAN3_MESA"], m["OBERTA_MESA"] is not None) == (
            (5, 12, True) if p else (None, None, False)
        )
        assert (t["AVAN3_TOTAL"] == 12) if p else t["AVAN3_TOTAL"] is None
        assert (m["TOTAL_VOTS_MESA"], m["NULS_VOTS_MESA"], m["COMUNICADA_MESA"]) == (
            (12, 1, "SI") if e else (None, None, None)
        )
        assert (t["TOTAL_VOTS"] == 12) if e else t["TOTAL_VOTS"] is None


# ---------- permissions (db/10_grants.sql + db/20_usuaris_etl_migracio.sql) ----------
def _apply_grants(admin_engine):
    sql = "\n".join(
        (REPO_DIR / "db" / name).read_text(encoding="utf-8")
        for name in ("10_grants.sql", "20_usuaris_etl_migracio.sql")
    )
    sql = re.sub(r"<IP_[A-Z_]+>", "%", sql).replace("elecgestio.", f"{TEST_DB}.")
    statements = [s.strip() for s in re.sub(r"--[^\n]*", "", sql).split(";") if s.strip()]
    # The test creates its own users with known passwords.
    statements = [s for s in statements if not s.upper().startswith("CREATE USER")]
    with admin_engine.connect() as c:
        for user in ("elecgestio_api", "elecgestio_etl_cens", "elecgestio_etl_od", "elecgestio_migr"):
            c.execute(text(f"DROP USER IF EXISTS '{user}'@'%'"))
            c.execute(text(f"CREATE USER '{user}'@'%' IDENTIFIED BY 'test-only-{user}'"))
        for st in statements:
            c.execute(text(st))


@pytest.fixture(scope="module")
def grants(admin_engine, db_url):
    if not (REPO_DIR / "db").is_dir():  # the DBA scripts are internal and not part of every copy
        pytest.skip("db/ is not available in this copy")
    _apply_grants(admin_engine)

    def engine_for(user):
        return create_engine(db_url.set(username=user, password=f"test-only-{user}"))

    yield engine_for
    with admin_engine.connect() as c:
        for user in ("elecgestio_api", "elecgestio_etl_cens", "elecgestio_etl_od", "elecgestio_migr"):
            c.execute(text(f"DROP USER IF EXISTS '{user}'@'%'"))


def test_api_cannot_modify_auditoria(grants):
    with grants("elecgestio_api").connect() as c:
        c.execute(text("INSERT INTO auditoria (usuario, accion, recurso) VALUES ('t', 'x', 'y')"))
        with pytest.raises((OperationalError, ProgrammingError)):
            c.execute(text("UPDATE auditoria SET usuario='z'"))
        with pytest.raises((OperationalError, ProgrammingError)):
            c.execute(text("DELETE FROM auditoria"))
        c.rollback()


def test_api_census_cannot_be_modified(grants):
    """The API loads the census from CSV and deletes it with its convocatoria, never UPDATE."""
    with grants("elecgestio_api").connect() as c:
        with pytest.raises(IntegrityError):  # the INSERT privilege exists: it fails on the FK
            c.execute(
                text(
                    "INSERT INTO censo_mesa (convocatoria_id, dist, secc, mesa, electores) "
                    "VALUES (-1,'1','1','A',1)"
                )
            )
        c.rollback()
        c.execute(text("DELETE FROM censo_mesa WHERE convocatoria_id = -1"))
        with pytest.raises((OperationalError, ProgrammingError)):
            c.execute(text("UPDATE censo_mesa SET electores = 2"))
        c.rollback()


def test_etl_od_only_reads_od_views(grants):
    with grants("elecgestio_etl_od").connect() as c:
        c.execute(text("SELECT COUNT(*) FROM od_votos")).scalar_one()
        for table in ("mesa", "auditoria", "censo_mesa", "voto_mesa"):
            with pytest.raises((OperationalError, ProgrammingError)):
                c.execute(text(f"SELECT 1 FROM {table} LIMIT 1"))


def test_etl_od_can_run_the_opendata_etl(grants):
    """The SELECT of the open data transformations (etl/*.ktr) only needs the od_* views."""
    import xml.etree.ElementTree as ET

    if not (REPO_DIR / "etl").is_dir():  # the ETL is internal and not part of every copy
        pytest.skip("etl/ is not available in this copy")

    with grants("elecgestio_etl_od").connect() as c:
        for nom in ("meses", "partits"):
            root = ET.parse(REPO_DIR / "etl" / f"tr_public_eleccions_{nom}.ktr").getroot()
            sql = next(s for s in root.findall("step") if s.findtext("type") == "TableInput").findtext("sql")
            cur = c.connection.cursor()  # no parameters, as Pentaho: «%d» goes as it is
            cur.execute(sql)
            cur.fetchall()


def test_etl_cens_only_adds_to_censo_mesa(grants):
    with grants("elecgestio_etl_cens").connect() as c:
        with pytest.raises(IntegrityError):  # INSERT allowed (fails on the FK)
            c.execute(
                text(
                    "INSERT INTO censo_mesa (convocatoria_id, dist, secc, mesa, electores) "
                    "VALUES (-1,'1','1','A',500)"
                )
            )
        c.rollback()
        for sql in (
            "DELETE FROM censo_mesa WHERE convocatoria_id = -1",
            "UPDATE censo_mesa SET electores = 1 WHERE convocatoria_id = -1",
            "SELECT 1 FROM mesa LIMIT 1",
        ):
            with pytest.raises((OperationalError, ProgrammingError)):
                c.execute(text(sql))
        c.rollback()


# ---------- migrations are reversible ----------
def test_downgrade_and_upgrade_again(alembic_runner, db_url):
    alembic_runner("downgrade", "base")
    assert "mesa" not in inspect(create_engine(db_url)).get_table_names()
    alembic_runner("upgrade", "head")
    assert "mesa" in inspect(create_engine(db_url)).get_table_names()


def test_migration_0002_keeps_the_state_in_both_modules(alembic_runner, db_url):
    """0001 → 0002 copies `estado` and `ini_total_ts` into both modules; 0002 → 0001 restores them."""
    eng = create_engine(db_url, isolation_level="AUTOCOMMIT")
    try:
        alembic_runner("downgrade", "0001")
        with eng.connect() as c:
            c.execute(
                text(
                    "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, estado, num_avances, "
                    "ini_total_ts) VALUES (4, 'MIG02', 'Prova', '2026-11-29', 'PROVES', 3, '2026-11-20 10:00')"
                )
            )
        alembic_runner("upgrade", "0002")
        with eng.connect() as c:
            row = c.execute(text("SELECT * FROM convocatoria WHERE codigo='MIG02'")).mappings().one()
            assert (row["estado_participacio"], row["estado_escrutini"]) == ("PROVES", "PROVES")
            assert row["ini_participacio_ts"] == row["ini_escrutini_ts"] is not None
            assert "estado" not in row and "ini_total_ts" not in row
            c.execute(text("UPDATE convocatoria SET estado_escrutini='OBERTA' WHERE codigo='MIG02'"))
        alembic_runner("downgrade", "0001")
        with eng.connect() as c:
            assert c.execute(text("SELECT estado FROM convocatoria WHERE codigo='MIG02'")).scalar_one() == (
                "OBERTA"
            )
            c.execute(text("DELETE FROM convocatoria WHERE codigo='MIG02'"))
    finally:
        alembic_runner("upgrade", "head")
        eng.dispose()


def test_migration_0004_requires_the_process_id(alembic_runner, db_url):
    """0003 → 0004 refuses convocatorias without process id; with it, renames to id_proceso."""
    eng = create_engine(db_url, isolation_level="AUTOCOMMIT")
    try:
        alembic_runner("downgrade", "0003")
        with eng.connect() as c:
            c.execute(
                text(
                    "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, num_avances) "
                    "VALUES (4, 'MIG04', 'Prova', '2026-11-29', 3)"
                )
            )
        with pytest.raises(subprocess.CalledProcessError):  # RuntimeError naming MIG04
            alembic_runner("upgrade", "0004")
        with eng.connect() as c:
            c.execute(text("UPDATE convocatoria SET id_proceso_censo = 19 WHERE codigo='MIG04'"))
        alembic_runner("upgrade", "0004")
        with eng.connect() as c:
            assert (
                c.execute(text("SELECT id_proceso FROM convocatoria WHERE codigo='MIG04'")).scalar_one() == 19
            )
    finally:
        with eng.connect() as c:
            c.execute(text("DELETE FROM convocatoria WHERE codigo='MIG04'"))
        alembic_runner("upgrade", "head")
        eng.dispose()


def test_migration_0005_moves_census_and_colegis_to_the_convocatoria(alembic_runner, db_url):
    """0004 → 0005: census by convocatoria (orphan processes dropped) and col·legis per convocatoria."""
    eng = create_engine(db_url, isolation_level="AUTOCOMMIT")
    try:
        alembic_runner("downgrade", "0004")
        with eng.connect() as c:
            c.execute(
                text(
                    "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, num_avances, id_proceso) "
                    "VALUES (4, 'MIG05', 'Prova', '2026-11-29', 3, 55)"
                )
            )
            cid = c.execute(text("SELECT id FROM convocatoria WHERE codigo='MIG05'")).scalar_one()
            c.execute(
                text(
                    "INSERT INTO censo_mesa (id_proceso, dist, secc, mesa, electores) "
                    "VALUES (55,'1','1','A',10), (55,'1','1','B',20), (56,'1','1','A',99)"
                )
            )
            c.execute(text("INSERT INTO colegio (nombre, direccion) VALUES ('Escola MIG05', 'Carrer 1')"))
            gid = c.execute(text("SELECT id FROM colegio WHERE nombre='Escola MIG05'")).scalar_one()
            c.execute(text("INSERT INTO seccion_colegio VALUES (1, 1, 'A', :g)"), {"g": gid})
            c.execute(
                text(
                    "INSERT INTO mesa (convocatoria_id, distrito, seccion, letra, censo, colegio_id) "
                    "VALUES (:c, 1, 1, 'A', 10, :g)"
                ),
                {"c": cid, "g": gid},
            )
        alembic_runner("upgrade", "0005")
        with eng.connect() as c:
            cens = c.execute(text("SELECT convocatoria_id, SUM(electores) FROM censo_mesa GROUP BY 1")).all()
            assert [tuple(r) for r in cens] == [(cid, 30)]  # process 56 had no convocatoria
            g = c.execute(
                text(
                    "SELECT g.convocatoria_id, g.nombre FROM mesa m JOIN colegio g ON g.id = m.colegio_id "
                    "WHERE m.convocatoria_id = :c"
                ),
                {"c": cid},
            ).one()
            assert tuple(g) == (cid, "Escola MIG05")
            assert "seccion_colegio" not in inspect(eng).get_table_names()
            assert "id_proceso" not in {col["name"] for col in inspect(eng).get_columns("convocatoria")}
    finally:
        with eng.connect() as c:
            cid = c.execute(text("SELECT id FROM convocatoria WHERE codigo='MIG05'")).scalar()
            if cid:
                c.execute(text("DELETE FROM mesa WHERE convocatoria_id = :c"), {"c": cid})
                c.execute(text("DELETE FROM colegio WHERE nombre = 'Escola MIG05'"))
                c.execute(text("DELETE FROM censo_mesa"))
                c.execute(text("DELETE FROM convocatoria WHERE id = :c"), {"c": cid})
        alembic_runner("upgrade", "head")
        eng.dispose()


def test_migration_0006_total_votants(alembic_runner, db_url):
    """0006: mesa.total_votantes (NULL in existing mesas) and CHECK total_votantes ≤ censo."""
    eng = create_engine(db_url, isolation_level="AUTOCOMMIT")
    try:
        alembic_runner("downgrade", "0005")
        assert "total_votantes" not in {col["name"] for col in inspect(eng).get_columns("mesa")}
        alembic_runner("upgrade", "0006")
        with eng.connect() as c:
            c.execute(
                text(
                    "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha, num_avances) "
                    "VALUES (4, 'MIG06', 'Prova', '2026-11-29', 3)"
                )
            )
            cid = c.execute(text("SELECT id FROM convocatoria WHERE codigo='MIG06'")).scalar_one()
            c.execute(
                text(
                    "INSERT INTO mesa (convocatoria_id, distrito, seccion, letra, censo) VALUES (:c, 1, 1, 'A', 10)"
                ),
                {"c": cid},
            )
            assert (
                c.execute(
                    text("SELECT total_votantes FROM mesa WHERE convocatoria_id = :c"), {"c": cid}
                ).scalar()
                is None
            )
            c.execute(text("UPDATE mesa SET total_votantes = 10 WHERE convocatoria_id = :c"), {"c": cid})
            with pytest.raises((IntegrityError, OperationalError)):
                c.execute(text("UPDATE mesa SET total_votantes = 11 WHERE convocatoria_id = :c"), {"c": cid})
    finally:
        with eng.connect() as c:
            cid = c.execute(text("SELECT id FROM convocatoria WHERE codigo='MIG06'")).scalar()
            if cid:
                c.execute(text("DELETE FROM mesa WHERE convocatoria_id = :c"), {"c": cid})
                c.execute(text("DELETE FROM convocatoria WHERE id = :c"), {"c": cid})
        alembic_runner("upgrade", "head")
        eng.dispose()


def test_migration_0011_copies_the_migrated_seats(alembic_runner, db_url):
    """0010 → 0011 copies resultado_historico.regidores to convocatoria_opcion; 0011 → 0010 drops it."""
    eng = create_engine(db_url, isolation_level="AUTOCOMMIT")
    try:
        alembic_runner("downgrade", "0010")
        with eng.connect() as c:
            c.execute(
                text(
                    "INSERT INTO convocatoria (id, tipo_id, codigo, nombre, fecha, num_avances, num_regidores, "
                    "estado_participacio, estado_escrutini) "
                    "VALUES (9911, 1, 'MIG11', 'Prova', '2019-05-26', 3, 25, 'TANCADA', 'TANCADA')"
                )
            )
            c.execute(
                text(
                    "INSERT INTO opcion (id, clase, nombre, siglas, entel, color) VALUES "
                    "(9921, 'P', 'Partit A', 'MA', 0, '#112233'), (9922, 'P', 'Partit B', 'MB', 0, '#445566')"
                )
            )
            c.execute(
                text(
                    "INSERT INTO convocatoria_opcion (convocatoria_id, opcion_id, orden) "
                    "VALUES (9911, 9921, 1), (9911, 9922, 2)"
                )
            )
            c.execute(
                text(
                    "INSERT INTO resultado_historico (convocatoria_id, opcion_id, regidores) VALUES (9911, 9921, 14)"
                )
            )
        alembic_runner("upgrade", "0011")
        with eng.connect() as c:
            seients = c.execute(
                text("SELECT opcion_id, regidores FROM convocatoria_opcion WHERE convocatoria_id = 9911")
            ).all()
            assert dict(seients) == {9921: 14, 9922: None}
            assert dict(
                c.execute(
                    text(
                        "SELECT CODI_PARTIT, TOTAL_REGIDORS FROM od_resultados WHERE CODI_CONVOCATORIA='MIG11'"
                    )
                ).all()
            ) == {9921: 14, 9922: None}
        alembic_runner("downgrade", "0010")
        with eng.connect() as c:
            assert "regidores" not in {
                r[0] for r in c.execute(text("SHOW COLUMNS FROM convocatoria_opcion")).all()
            }
            assert "TOTAL_REGIDORS" not in [
                d[0] for d in c.execute(text("SELECT * FROM od_resultados LIMIT 0")).cursor.description
            ]
            for sql in (
                "DELETE FROM resultado_historico WHERE convocatoria_id = 9911",
                "DELETE FROM convocatoria_opcion WHERE convocatoria_id = 9911",
                "DELETE FROM convocatoria WHERE id = 9911",
                "DELETE FROM opcion WHERE id IN (9921, 9922)",
            ):
                c.execute(text(sql))
    finally:
        alembic_runner("upgrade", "head")
        eng.dispose()
