# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""On MySQL: catalogue, creation wizard, states and initialisations.

Synthetic census of 90 mesas (no personal data). Every test runs inside a transaction that is
rolled back at the end (fixture `conn`).
"""

from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.deps import require_admin
from elecgestio_api.auth.identity import Role
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.domain.entel import OpcionOrden
from elecgestio_api.domain.errors import ConfirmationRequired, Conflict, InvalidData, NotFound
from elecgestio_api.main import create_app
from elecgestio_api.services import Ctx
from elecgestio_api.services import catalogo as cat
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import inicializaciones as ini

pytestmark = pytest.mark.mysql

MESAS_POR_DISTRITO = {1: 15, 2: 14, 3: 13, 4: 12, 5: 12, 6: 12, 7: 12}  # 90 mesas
SIN_COLEGIO = {(7, 3, "A"), (7, 3, "B"), (6, 1, "B"), (5, 2, "A")}
N_PARTITS = 34
FUTURA = date.today() + timedelta(days=30)


# ------------------------------------------------------------------ fixtures
@pytest.fixture
def db(conn):
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()


@pytest.fixture
def ctx(db):
    return Ctx(db=db, usuario="admin1", auditor=Auditor())


def _mesas_sinteticas():
    """(dist, secc, letra) of the 90 synthetic mesas: 3 mesas (A, B, C) per section."""
    out = []
    for d, n in MESAS_POR_DISTRITO.items():
        for i in range(n):
            out.append((d, i // 3 + 1, "ABC"[i % 3]))
    return out


# Census rows waiting for the convocatoria created by `_nova` (the census belongs to it).
_CENS_PENDENT: list[dict] | None = None


def _colegi_de(n: int) -> tuple[str, str]:
    return f"Escola de prova {n % 3 + 1}", f"Carrer Fals {n % 3 + 1}"


@pytest.fixture
def censo():
    """Aggregated census with the formats it may arrive in: zero padding and lowercase letters.

    Each mesa carries its polling station (nlocal, dirmesa1) except those of SIN_COLEGIO.
    """
    global _CENS_PENDENT
    rows = []
    for idx, (d, s, m) in enumerate(_mesas_sinteticas()):
        dist = f"{d:02d}" if idx % 2 else str(d)
        secc = f"{s:03d}" if idx % 3 else str(s)
        letra = m.lower() if idx % 4 == 0 else m
        nom, adreca = (None, None) if (d, s, m) in SIN_COLEGIO else _colegi_de(idx)
        rows.append({"d": dist, "s": secc, "m": letra, "e": 400 + idx, "nl": nom, "dir": adreca})
    # Same mesa as (1, 1, A) written differently: must be added to it, not create a new mesa.
    rows.append({"d": "001", "s": "1", "m": "0001A", "e": 7, "nl": None, "dir": None})
    # District 0 (non-resident / special) is excluded, as in the Access.
    rows += [
        {"d": "0", "s": "1", "m": "A", "e": 999, "nl": None, "dir": None},
        {"d": "00", "s": "2", "m": "B", "e": 1, "nl": None, "dir": None},
    ]
    _CENS_PENDENT = rows
    yield sum(r["e"] for r in rows if int(r["d"]) != 0)
    _CENS_PENDENT = None


def _carrega_cens(executor, conv_id: int) -> None:
    executor.execute(
        text(
            "INSERT INTO censo_mesa (convocatoria_id, dist, secc, mesa, electores, nlocal, dirmesa1) "
            "VALUES (:c, :d, :s, :m, :e, :nl, :dir)"
        ),
        [r | {"c": conv_id} for r in _CENS_PENDENT or []],
    )


@pytest.fixture
def colegios(censo):
    """Names of the col·legis that step 3 creates from the census."""
    return sorted({_colegi_de(n)[0] for n in range(3)})


@pytest.fixture
def partits(ctx, db):
    ids = []
    for i in range(N_PARTITS):
        o = cat.crear_opcion(
            ctx,
            nombre=f"Formació Inventada {i:02d}",
            siglas=f"FI{i:02d}",
            color=f"#{(i * 7) % 256:02X}{(i * 53) % 256:02X}{(i * 97) % 256:02X}",
            confirmar_duplicat=True,
        )
        ids.append(o.id)
    db.flush()
    return ids


def _nova(ctx, codigo="C2099", tipo_id=4, amb_cens=True, **kw):
    params = dict(
        tipo_id=tipo_id,
        codigo=codigo,
        nombre="Eleccions de prova",
        fecha=FUTURA,
        num_avances=3,
        hora_avance1=time(11),
        hora_avance2=time(14),
        hora_avance3=time(18),
    )
    params.update(kw)
    conv = conv_svc.crear(ctx, **params)
    if amb_cens and _CENS_PENDENT:
        _carrega_cens(ctx.db, conv.id)
    return conv


@pytest.fixture
def preparada(ctx, db, censo, colegios, partits):
    """Convocatòria after steps 1-6 (still in PREPARACIO)."""
    c = _nova(ctx)
    conv_svc.marcar_vigente(ctx, c.id)
    conv_svc.generar_mesas(ctx, c.id)
    conv_svc.guardar_opciones(ctx, c.id, [OpcionOrden(oid, n + 1) for n, oid in enumerate(partits)])
    conv_svc.generar_votos(ctx, c.id)
    db.flush()
    return c


def _introduir_dades(conn, conv_id, n_meses=20):
    """Simulate data entry on the first n mesas: opened, advances and scrutiny."""
    ids = conn.execute(
        text("SELECT id, censo FROM mesa WHERE convocatoria_id = :c ORDER BY id LIMIT :n"),
        {"c": conv_id, "n": n_meses},
    ).all()
    for mid, _censo in ids:
        conn.execute(
            text(
                "UPDATE mesa SET abierta = 1, avance1 = 10, avance2 = 50, avance3 = 120, blancos = 3, nulos = 2,"
                " total_votos = 120, comunicada = 1, hora_comunicada = '21:15' WHERE id = :m"
            ),
            {"m": mid},
        )
        conn.execute(
            text("UPDATE voto_mesa SET votos = 5 WHERE mesa_id = :m ORDER BY opcion_id LIMIT 23"), {"m": mid}
        )
    return [mid for mid, _ in ids]


def _sumas(conn, conv_id):
    return (
        conn.execute(
            text(
                "SELECT COUNT(*) AS meses, SUM(censo) AS censo, SUM(abierta) AS abiertas, SUM(comunicada) AS comunicadas,"
                " SUM(avance1 + avance2 + avance3) AS avances, SUM(blancos) AS blancos, SUM(nulos) AS nulos,"
                " SUM(total_votos) AS total, SUM(hora_comunicada IS NOT NULL) AS horas"
                " FROM mesa WHERE convocatoria_id = :c"
            ),
            {"c": conv_id},
        )
        .mappings()
        .one()
    )


def _votos(conn, conv_id):
    return (
        conn.execute(
            text(
                "SELECT COUNT(*) AS n, COALESCE(SUM(votos), 0) AS s FROM voto_mesa WHERE convocatoria_id = :c"
            ),
            {"c": conv_id},
        )
        .mappings()
        .one()
    )


def _auditoria(conn, accion):
    return conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = :a"), {"a": accion}).scalar_one()


def _estats(conn, conv_id, participacio=None, escrutini=None):
    """Set the module states directly (as if the life cycle had happened) and return them."""
    if participacio:
        conn.execute(
            text("UPDATE convocatoria SET estado_participacio = :e WHERE id = :c"),
            {"e": participacio, "c": conv_id},
        )
    if escrutini:
        conn.execute(
            text("UPDATE convocatoria SET estado_escrutini = :e WHERE id = :c"),
            {"e": escrutini, "c": conv_id},
        )
    return tuple(
        conn.execute(
            text("SELECT estado_participacio, estado_escrutini FROM convocatoria WHERE id = :c"),
            {"c": conv_id},
        ).one()
    )


def _proves(ctx, conv_id):
    for modul in ("participacio", "escrutini"):
        conv_svc.cambiar_estado(ctx, conv_id, modul, "PROVES")


# ------------------------------------------------------------------ pas 1
def test_senat_cannot_be_created(ctx):
    with pytest.raises(InvalidData):
        _nova(ctx, codigo="S2099", tipo_id=5)


def test_duplicated_code_is_conflict(ctx, censo):
    _nova(ctx)
    with pytest.raises(Conflict):
        _nova(ctx)


def test_past_date_needs_confirmation(ctx, censo):
    with pytest.raises(ConfirmationRequired):
        _nova(ctx, fecha=date.today() - timedelta(days=1))
    assert _nova(ctx, fecha=date.today() - timedelta(days=1), confirmar_data_passada=True).id


@pytest.mark.parametrize(
    "horas",
    [
        {"hora_avance1": time(14), "hora_avance2": time(11)},
        {"hora_avance3": None},
        {"num_avances": 2},  # with a third hour
    ],
)
def test_hours_validation(ctx, censo, horas):
    with pytest.raises(InvalidData):
        _nova(ctx, **horas)


def test_two_advances(ctx, censo):
    c = _nova(ctx, num_avances=2, hora_avance3=None)
    assert c.num_avances == 2 and c.hora_avance3 is None


def test_convocatoria_can_be_created_before_the_census_is_loaded(ctx, db, conn):
    c = _nova(ctx)
    v = conv_svc.verificacion(ctx, c.id)
    assert v["cens_carregat"] == 0
    with pytest.raises(InvalidData):
        conv_svc.generar_mesas(ctx, c.id)


def test_imported_convocatoria_without_hours_is_pending(ctx, db, conn, censo):
    """A convocatoria without avanç hours (e.g. migrated): step 1 pending, participació not ready."""
    conn.execute(
        text(
            "INSERT INTO convocatoria (tipo_id, codigo, nombre, fecha) VALUES (4, 'ETL2099', 'Importada', :f)"
        ),
        {"f": FUTURA},
    )
    cid = conn.execute(text("SELECT id FROM convocatoria WHERE codigo = 'ETL2099'")).scalar()
    db.expire_all()
    passos = conv_svc.asistente(ctx, cid)
    assert passos[0]["estat"] == "pendent" and "hores" in passos[0]["missatge"]
    v = conv_svc.verificacion(ctx, cid)
    assert "Falten les hores dels avanços (pas 1)." in v["moduls"]["participacio"]["errors"]
    assert "Falten les hores dels avanços (pas 1)." not in v["moduls"]["escrutini"]["errors"]
    conv_svc.modificar(
        ctx, cid, {"hora_avance1": time(11), "hora_avance2": time(14), "hora_avance3": time(18)}
    )
    assert conv_svc.asistente(ctx, cid)[0]["estat"] == "fet"


def test_municipals_need_councillors(ctx, censo):
    with pytest.raises(InvalidData):
        _nova(ctx, codigo="M2099", tipo_id=1)
    assert _nova(ctx, codigo="M2099", tipo_id=1, num_regidores=25).num_regidores == 25
    with pytest.raises(InvalidData):
        _nova(ctx, codigo="G2099", num_regidores=25)


# ------------------------------------------------------------------ pas 2
def test_only_one_vigent(ctx, db, conn, censo):
    a, b = _nova(ctx, codigo="A2099"), _nova(ctx, codigo="B2099", tipo_id=2)
    conv_svc.marcar_vigente(ctx, a.id)
    conv_svc.marcar_vigente(ctx, b.id)
    db.flush()
    vigents = conn.execute(text("SELECT codigo FROM convocatoria WHERE vigente")).scalars().all()
    assert vigents == ["B2099"]
    with pytest.raises(IntegrityError):  # and the database enforces it as well
        with conn.begin_nested():
            conn.execute(text("UPDATE convocatoria SET vigente = 1"))


def test_vigent_with_data_needs_confirmation_and_open_one_is_closed(ctx, db, conn, preparada):
    _introduir_dades(conn, preparada.id, 2)
    _estats(conn, preparada.id, "PROVES", "OBERTA")  # only the escrutini module is open
    db.expire_all()
    nova = _nova(ctx, codigo="N2099", tipo_id=2)
    with pytest.raises(ConfirmationRequired) as exc:
        conv_svc.marcar_vigente(ctx, nova.id)
    assert exc.value.detail["moduls_oberts"] == ["escrutini"]
    conv_svc.marcar_vigente(ctx, nova.id, confirmar=True)
    db.flush()
    # only the open module is closed; the one in PROVES keeps its state (no test data published)
    assert _estats(conn, preparada.id) == ("PROVES", "TANCADA")
    assert not conn.execute(
        text("SELECT vigente FROM convocatoria WHERE id = :c"), {"c": preparada.id}
    ).scalar()


def test_vigent_in_proves_with_test_data_is_not_published(ctx, db, conn, preparada):
    _proves(ctx, preparada.id)
    _introduir_dades(conn, preparada.id, 2)
    db.expire_all()
    nova = _nova(ctx, codigo="N2099", tipo_id=2)
    conv_svc.marcar_vigente(ctx, nova.id, confirmar=True)
    db.flush()
    assert _estats(conn, preparada.id) == ("PROVES", "PROVES")
    assert conn.execute(text("SELECT COUNT(*) FROM od_mesas WHERE CODI_CONVOCATORIA = 'C2099'")).scalar() == 0


# ------------------------------------------------------------------ pas 3
def test_step3_generates_90_mesas(ctx, db, conn, censo, colegios):
    c = _nova(ctx)
    r = conv_svc.generar_mesas(ctx, c.id)
    db.flush()
    s = _sumas(conn, c.id)
    assert r["meses"] == s["meses"] == 90
    assert r["cens_meses"] == r["cens_proces"] == s["censo"] == censo
    assert r["quadra"]
    assert r["meses_per_districte"] == MESAS_POR_DISTRITO
    assert 0 not in r["meses_per_districte"]
    assert sorted(r["meses_sense_colegi"]) == sorted(f"{d}-{s_}-{m}" for d, s_, m in SIN_COLEGIO)
    # The extra «0001A» row was added to mesa 1-1-A.
    censo_1_1_a = conn.execute(
        text(
            "SELECT censo FROM mesa WHERE convocatoria_id = :c AND distrito = 1 AND seccion = 1 AND letra = 'A'"
        ),
        {"c": c.id},
    ).scalar()
    assert censo_1_1_a == 400 + 7
    assert _auditoria(conn, "GENERAR_MESES") == 1


def test_step3_regenerates_without_data_and_refuses_with_data(ctx, db, conn, preparada):
    with pytest.raises(ConfirmationRequired):
        conv_svc.generar_mesas(ctx, preparada.id)
    r = conv_svc.generar_mesas(ctx, preparada.id, confirmar=True)
    db.flush()
    assert r["regenerades"] and r["meses"] == 90
    assert r["vots"]["registres"] == 90 * N_PARTITS  # step 6 redone automatically
    _introduir_dades(conn, preparada.id, 1)
    db.expire_all()
    with pytest.raises(Conflict) as exc:
        conv_svc.generar_mesas(ctx, preparada.id, confirmar=True)
    assert exc.value.detail["inicialitzar"] == "INI-4"
    # After initialising both modules, the mesas can be regenerated from the final census
    ini.ejecutar(ctx, preparada.id, "INI-4", codigo_confirmacion="C2099")
    r = conv_svc.generar_mesas(ctx, preparada.id, confirmar=True)
    assert r["meses"] == 90 and r["vots"]["registres"] == 90 * N_PARTITS


@pytest.mark.parametrize("estats", [("OBERTA", "PROVES"), ("PROVES", "TANCADA")])
def test_step3_refused_with_a_module_open_or_closed(ctx, db, conn, preparada, estats):
    _estats(conn, preparada.id, *estats)
    db.expire_all()
    with pytest.raises(Conflict):
        conv_svc.generar_mesas(ctx, preparada.id, confirmar=True)


def test_step3_rejects_invalid_census_rows(ctx, conn, censo):
    c = _nova(ctx)
    conn.execute(
        text(
            "INSERT INTO censo_mesa (convocatoria_id, dist, secc, mesa, electores) VALUES (:c, 'X1', '1', 'A', 5)"
        ),
        {"c": c.id},
    )
    with pytest.raises(InvalidData) as exc:
        conv_svc.generar_mesas(ctx, c.id)
    assert exc.value.detail["files"][0]["dist"] == "X1"


# ------------------------------------------------------------------ passos 5 i 6
def test_step6_creates_grid_and_is_idempotent(ctx, db, conn, preparada):
    assert _votos(conn, preparada.id)["n"] == 90 * N_PARTITS
    r = conv_svc.generar_votos(ctx, preparada.id)
    db.flush()
    assert r == {"nous": 0, "registres": 90 * N_PARTITS, "esperats": 90 * N_PARTITS, "quadra": True}
    assert _votos(conn, preparada.id)["n"] == 90 * N_PARTITS


def test_reorder_and_remove_parties_regenerates_grid(ctx, db, conn, preparada, partits):
    nous = list(reversed(partits[:30]))
    r = conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(oid, n + 1) for n, oid in enumerate(nous)])
    db.flush()
    assert r["partits"] == 30
    assert _votos(conn, preparada.id)["n"] == 90 * 30
    orden = (
        conn.execute(
            text("SELECT opcion_id FROM convocatoria_opcion WHERE convocatoria_id = :c ORDER BY orden"),
            {"c": preparada.id},
        )
        .scalars()
        .all()
    )
    assert orden == nous
    # opcion.entel follows the vigent convocatòria (compatibility).
    entel = dict(conn.execute(text("SELECT id, entel FROM opcion")).all())
    assert entel[nous[0]] == 1 and entel[partits[33]] == 0


def test_cannot_change_parties_with_votes(ctx, db, conn, preparada, partits):
    _introduir_dades(conn, preparada.id, 1)
    db.expire_all()
    with pytest.raises(Conflict):
        conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(partits[0], 1)])


def test_entel_gaps_are_rejected(ctx, preparada, partits):
    with pytest.raises(InvalidData):
        conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(partits[0], 1), OpcionOrden(partits[1], 3)])


def test_color_override_and_warnings(ctx, db, preparada, partits):
    r = conv_svc.guardar_opciones(
        ctx,
        preparada.id,
        [OpcionOrden(partits[0], 1, "#ffff66"), OpcionOrden(partits[1], 2, "#FFFF66")],
    )
    assert r["avisos"]["colors_repetits"] == [sorted(partits[:2])]
    assert sorted(r["avisos"]["contrast_baix"]) == sorted(partits[:2])
    llista = conv_svc.listar_opciones_conv(ctx, preparada.id)
    assert llista[0]["color"] == "#FFFF66" and llista[0]["color_efectiu"] == "#FFFF66"


def test_referendum_with_yes_and_no(ctx, db, conn, censo):
    si = cat.crear_opcion(ctx, nombre="Sí", siglas="SÍ", color="#1E7E34", clase="N")
    no = cat.crear_opcion(ctx, nombre="No", siglas="NO", color="#901B13", clase="N", confirmar_duplicat=True)
    c = _nova(ctx, codigo="R2099", tipo_id=6)
    conv_svc.marcar_vigente(ctx, c.id)
    conv_svc.generar_mesas(ctx, c.id)
    conv_svc.guardar_opciones(ctx, c.id, [OpcionOrden(si.id, 1), OpcionOrden(no.id, 2)])
    db.flush()
    assert _votos(conn, c.id)["n"] == 90 * 2
    assert [o["siglas"] for o in conv_svc.listar_opciones_conv(ctx, c.id)] == ["SÍ", "NO"]


# ------------------------------------------------------------------ pas 7 i estats
def test_wizard_status_and_verification(ctx, censo):
    c = _nova(ctx)
    estats = {p["pas"]: p["estat"] for p in conv_svc.asistente(ctx, c.id)}
    assert estats == {
        1: "fet",
        2: "pendent",
        3: "pendent",
        4: "fet",
        5: "pendent",
        6: "pendent",
        7: "pendent",
    }
    with pytest.raises(Conflict) as exc:
        conv_svc.cambiar_estado(ctx, c.id, "escrutini", "PROVES")
    assert len(exc.value.detail["errors"]) == 3  # vigent, meses, partits
    with pytest.raises(Conflict) as exc:
        conv_svc.cambiar_estado(ctx, c.id, "participacio", "PROVES")
    assert len(exc.value.detail["errors"]) == 2  # vigent, meses (no parties needed)


def test_participacio_can_go_to_proves_with_steps_1_to_3(ctx, db, conn, censo, colegios):
    """The participació module needs only steps 1-3; the escrutini also needs 5 and 6."""
    c = _nova(ctx)
    conv_svc.marcar_vigente(ctx, c.id)
    conv_svc.generar_mesas(ctx, c.id)
    conv_svc.cambiar_estado(ctx, c.id, "participacio", "PROVES")
    with pytest.raises(Conflict):
        conv_svc.cambiar_estado(ctx, c.id, "escrutini", "PROVES")
    db.flush()
    assert _estats(conn, c.id) == ("PROVES", "PREPARACIO")
    v = conv_svc.verificacion(ctx, c.id)
    assert v["moduls"]["participacio"]["ok"] and not v["moduls"]["escrutini"]["ok"]


def test_full_life_cycle(ctx, db, conn, preparada):
    v = conv_svc.verificacion(ctx, preparada.id)
    assert v["ok"] and v["meses"] == 90 and v["partits"] == N_PARTITS and len(v["meses_sense_colegi"]) == 4
    assert {p["estat"] for p in conv_svc.asistente(ctx, preparada.id) if p["pas"] < 7} == {
        "fet",
        "incidencies",
    }

    _proves(ctx, preparada.id)
    _introduir_dades(conn, preparada.id, 20)
    db.expire_all()
    for modul in ("participacio", "escrutini"):
        with pytest.raises(Conflict):  # no initialisation yet
            conv_svc.cambiar_estado(ctx, preparada.id, modul, "OBERTA")
    ini.ejecutar(ctx, preparada.id, "INI-4", codigo_confirmacion="C2099")
    _introduir_dades(conn, preparada.id, 1)  # someone keeps testing after INI-4
    db.expire_all()
    with pytest.raises(Conflict) as exc:
        conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "OBERTA")
    assert set(exc.value.detail["comptadors"]) <= {"comunicadas", "votos", "blancos", "nulos", "total_votos"}
    ini.ejecutar(ctx, preparada.id, "INI-4", codigo_confirmacion="C2099")
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "OBERTA")
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "OBERTA")

    _introduir_dades(conn, preparada.id, 89)
    db.expire_all()
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "TANCADA")  # no pending-mesa warning
    with pytest.raises(ConfirmationRequired) as exc:
        conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "TANCADA")
    assert exc.value.detail["meses_pendents"] == 1
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "TANCADA", confirmar=True)
    with pytest.raises(InvalidData):
        conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "OBERTA")
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "OBERTA", motivo="Correcció d'una acta")
    db.flush()
    assert _estats(conn, preparada.id) == ("TANCADA", "OBERTA")
    assert _auditoria(conn, "CANVI_ESTAT") == 7
    motiu = conn.execute(
        text("SELECT motivo FROM auditoria WHERE accion = 'CANVI_ESTAT' ORDER BY id DESC LIMIT 1")
    )
    assert motiu.scalar() == "Correcció d'una acta"


def test_modules_open_independently(ctx, db, conn, preparada):
    """Opening the escrutini needs nothing from the participació, and vice versa."""
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "PROVES")
    ini.ejecutar(ctx, preparada.id, "INI-1", codigo_confirmacion="C2099")  # total of escrutini
    # advances and opened mesas entered meanwhile do not block the escrutini
    conn.execute(
        text("UPDATE mesa SET abierta = 1, avance1 = 10 WHERE convocatoria_id = :c"), {"c": preparada.id}
    )
    db.expire_all()
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "OBERTA")
    db.flush()
    assert _estats(conn, preparada.id) == ("PREPARACIO", "OBERTA")
    with pytest.raises(Conflict):
        conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "OBERTA")  # not in PROVES yet
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "PROVES")
    conn.execute(
        text("UPDATE mesa SET abierta = 0, avance1 = 0 WHERE convocatoria_id = :c"), {"c": preparada.id}
    )
    ini.ejecutar(ctx, preparada.id, "INI-2", codigo_confirmacion="C2099")
    db.expire_all()
    with pytest.raises(Conflict) as exc:  # INI-2/INI-3 are partial: the total (INI-4) is needed
        conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "OBERTA")
    assert "INI-4" in exc.value.message
    ini.ejecutar(ctx, preparada.id, "INI-4", codigo_confirmacion="C2099", modul="participacio")
    conv_svc.cambiar_estado(ctx, preparada.id, "participacio", "OBERTA")


def test_unknown_module(ctx, preparada):
    with pytest.raises(InvalidData):
        conv_svc.cambiar_estado(ctx, preparada.id, "avancos", "PROVES")


def test_closed_is_read_only(ctx, db, conn, preparada, partits):
    _estats(conn, preparada.id, "TANCADA", "TANCADA")
    db.expire_all()
    with pytest.raises(Conflict):
        conv_svc.modificar(ctx, preparada.id, {"nombre": "Nou nom"})
    with pytest.raises(Conflict):
        conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(partits[0], 1)])
    mesa = conn.execute(
        text("SELECT id FROM mesa WHERE convocatoria_id = :c LIMIT 1"), {"c": preparada.id}
    ).scalar()
    with pytest.raises(Conflict):
        conv_svc.corregir_censo(ctx, preparada.id, mesa, 10, "motiu")


def test_each_change_follows_its_module(ctx, db, conn, preparada, partits):
    """Parties follow the escrutini state, hours the participació, census both."""
    mesa = conn.execute(
        text("SELECT id FROM mesa WHERE convocatoria_id = :c LIMIT 1"), {"c": preparada.id}
    ).scalar()
    _estats(conn, preparada.id, "TANCADA", "PROVES")
    db.expire_all()
    with pytest.raises(Conflict):  # the census is used by both modules
        conv_svc.corregir_censo(ctx, preparada.id, mesa, 900, "motiu")
    conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(partits[0], 1)])  # escrutini in PROVES
    conv_svc.modificar(ctx, preparada.id, {"nombre": "Nou nom"})  # not closed: one module is open
    _estats(conn, preparada.id, "PROVES", "OBERTA")
    db.expire_all()
    with pytest.raises(Conflict):  # escrutini OBERTA: the party list is fixed, even without votes
        conv_svc.guardar_opciones(ctx, preparada.id, [OpcionOrden(partits[1], 1)])
    conv_svc.modificar(ctx, preparada.id, {"hora_avance1": time(10)})  # participació still in PROVES


def test_hours_change_only_before_open(ctx, db, conn, preparada):
    conv_svc.modificar(ctx, preparada.id, {"hora_avance1": time(10)})
    _estats(conn, preparada.id, participacio="OBERTA")
    db.expire_all()
    with pytest.raises(Conflict):
        conv_svc.modificar(ctx, preparada.id, {"hora_avance1": time(9)})


# ------------------------------------------------------------------ correcció del cens
def test_census_correction(ctx, db, conn, preparada):
    mid = _introduir_dades(conn, preparada.id, 1)[0]
    db.expire_all()
    with pytest.raises(InvalidData):
        conv_svc.corregir_censo(ctx, preparada.id, mid, 100, "Error de càrrega")  # below avance3 = 120
    with pytest.raises(InvalidData):
        conv_svc.corregir_censo(ctx, preparada.id, mid, 500, "  ")
    with pytest.raises(NotFound):
        conv_svc.corregir_censo(ctx, preparada.id, 999999, 500, "motiu")
    version = conn.execute(text("SELECT version FROM mesa WHERE id = :m"), {"m": mid}).scalar()
    conv_svc.corregir_censo(ctx, preparada.id, mid, 500, "Error de càrrega")
    db.flush()
    censo, version2 = conn.execute(text("SELECT censo, version FROM mesa WHERE id = :m"), {"m": mid}).one()
    assert censo == 500 and version2 == version + 1
    assert _auditoria(conn, "CORREGIR_CENS") == 1


# ------------------------------------------------------------------ inicialitzacions (una prova per procés)
@pytest.fixture
def amb_dades(ctx, db, conn, preparada):
    _proves(ctx, preparada.id)
    mesas = _introduir_dades(conn, preparada.id, 20)
    db.expire_all()
    return preparada, mesas


def _check_invariants(conn, conv_id):
    """INI never touches: number of mesas, census, party list and vote grid."""
    s = _sumas(conn, conv_id)
    assert s["meses"] == 90
    assert _votos(conn, conv_id)["n"] == 90 * N_PARTITS
    assert (
        conn.execute(
            text("SELECT COUNT(*) FROM convocatoria_opcion WHERE convocatoria_id = :c"), {"c": conv_id}
        ).scalar()
        == N_PARTITS
    )
    return s


def test_ini1_escrutini(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    resum = ini.resumen(ctx, c.id, "INI-1")
    assert resum["meses_amb_dades"] == 20 and resum["suma_vots"] == 20 * 23 * 5
    ini.ejecutar(ctx, c.id, "INI-1", codigo_confirmacion="C2099")
    db.flush()
    s = _check_invariants(conn, c.id)
    assert (s["blancos"], s["nulos"], s["total"], s["comunicadas"], s["horas"]) == (0, 0, 0, 0, 0)
    assert _votos(conn, c.id)["s"] == 0
    assert s["abiertas"] == 20 and s["avances"] == 20 * 180  # kept


def test_ini2_avancos(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    ini.ejecutar(ctx, c.id, "INI-2", codigo_confirmacion="C2099")
    db.flush()
    s = _check_invariants(conn, c.id)
    assert s["avances"] == 0
    assert s["abiertas"] == 20 and s["comunicadas"] == 20 and _votos(conn, c.id)["s"] > 0  # kept


def test_ini3_obertura(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    ini.ejecutar(ctx, c.id, "INI-3", codigo_confirmacion="C2099")
    db.flush()
    s = _check_invariants(conn, c.id)
    assert s["abiertas"] == 0
    assert s["avances"] > 0 and s["comunicadas"] == 20  # kept


def test_ini4_total(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    censo_antes = _sumas(conn, c.id)["censo"]
    version_antes = conn.execute(
        text("SELECT SUM(version) FROM mesa WHERE convocatoria_id = :c"), {"c": c.id}
    ).scalar()
    r = ini.ejecutar(ctx, c.id, "INI-4", codigo_confirmacion="C2099")
    db.flush()
    s = _check_invariants(conn, c.id)
    assert (
        s["abiertas"],
        s["avances"],
        s["blancos"],
        s["nulos"],
        s["total"],
        s["comunicadas"],
        s["horas"],
    ) == (0, 0, 0, 0, 0, 0, 0)
    assert _votos(conn, c.id)["s"] == 0
    assert s["censo"] == censo_antes
    assert r["abans"]["votos"] == 20 * 23 * 5 and all(v == 0 for v in r["despres"].values())
    # every mesa got a new version: old copies on screen will conflict instead of overwriting
    assert conn.execute(
        text("SELECT SUM(version) FROM mesa WHERE convocatoria_id = :c"), {"c": c.id}
    ).scalar() == (version_antes + 90)
    assert conn.execute(
        text(
            "SELECT ini_participacio_ts IS NOT NULL AND ini_escrutini_ts IS NOT NULL FROM convocatoria "
            "WHERE id = :c"
        ),
        {"c": c.id},
    ).scalar()
    audit_row = conn.execute(
        text("SELECT usuario, valor_anterior, valor_nuevo FROM auditoria WHERE accion = 'INICIALITZAR'")
    ).one()
    assert audit_row.usuario == "admin1"


def test_ini5_una_mesa(ctx, db, conn, amb_dades):
    c, mesas = amb_dades
    ini.ejecutar(ctx, c.id, "INI-5", codigo_confirmacion="C2099", mesa_id=mesas[0])
    db.flush()
    s = _check_invariants(conn, c.id)
    assert s["abiertas"] == 19 and s["comunicadas"] == 19
    netejada = conn.execute(
        text(
            "SELECT abierta + avance1 + avance2 + avance3 + blancos + nulos + total_votos + comunicada "
            "FROM mesa WHERE id = :m"
        ),
        {"m": mesas[0]},
    ).scalar()
    assert netejada == 0
    assert (
        conn.execute(text("SELECT SUM(votos) FROM voto_mesa WHERE mesa_id = :m"), {"m": mesas[0]}).scalar()
        == 0
    )
    assert (
        conn.execute(text("SELECT SUM(votos) FROM voto_mesa WHERE mesa_id = :m"), {"m": mesas[1]}).scalar()
        > 0
    )


@pytest.mark.parametrize("modul", ["participacio", "escrutini"])
def test_ini4_of_one_module_keeps_the_other(ctx, db, conn, amb_dades, modul):
    c, _ = amb_dades
    r = ini.ejecutar(ctx, c.id, "INI-4", codigo_confirmacion="C2099", modul=modul)
    db.flush()
    s = _check_invariants(conn, c.id)
    participacio = (s["abiertas"], s["avances"])
    escrutini = (s["blancos"], s["nulos"], s["total"], s["comunicadas"], s["horas"], _votos(conn, c.id)["s"])
    if modul == "participacio":
        assert participacio == (0, 0)
        assert escrutini == (60, 40, 20 * 120, 20, 20, 20 * 23 * 5)
    else:
        assert escrutini == (0, 0, 0, 0, 0, 0)
        assert participacio == (20, 20 * 180)
    assert r["moduls"] == [modul]
    ts = conn.execute(
        text(
            "SELECT ini_participacio_ts IS NOT NULL, ini_escrutini_ts IS NOT NULL FROM convocatoria WHERE id=:c"
        ),
        {"c": c.id},
    ).one()
    assert tuple(ts) == ((1, 0) if modul == "participacio" else (0, 1))


def test_ini5_of_one_module(ctx, db, conn, amb_dades):
    c, mesas = amb_dades
    ini.ejecutar(ctx, c.id, "INI-5", codigo_confirmacion="C2099", mesa_id=mesas[0], modul="escrutini")
    db.flush()
    row = conn.execute(
        text("SELECT abierta, avance3, total_votos, comunicada FROM mesa WHERE id = :m"), {"m": mesas[0]}
    ).one()
    assert tuple(row) == (1, 120, 0, 0)


def test_ini5_mesa_of_another_convocatoria(ctx, amb_dades):
    c, _ = amb_dades
    with pytest.raises(NotFound):
        ini.ejecutar(ctx, c.id, "INI-5", codigo_confirmacion="C2099", mesa_id=999999)


def test_ini_in_open_convocatoria(ctx, db, conn, amb_dades):
    c, mesas = amb_dades
    _estats(conn, c.id, "OBERTA", "OBERTA")
    db.expire_all()
    with pytest.raises(Conflict):
        ini.ejecutar(ctx, c.id, "INI-2", codigo_confirmacion="C2099")
    with pytest.raises(InvalidData):  # INI-1 is the total of the escrutini: double confirmation
        ini.ejecutar(ctx, c.id, "INI-1", codigo_confirmacion="C2099")
    with pytest.raises(InvalidData):
        ini.ejecutar(ctx, c.id, "INI-5", codigo_confirmacion="C2099", mesa_id=mesas[0])
    ini.ejecutar(ctx, c.id, "INI-5", codigo_confirmacion="C2099", mesa_id=mesas[0], motivo="Acta duplicada")
    with pytest.raises(InvalidData):
        ini.ejecutar(ctx, c.id, "INI-4", codigo_confirmacion="C2099")
    r = ini.ejecutar(
        ctx, c.id, "INI-4", codigo_confirmacion="C2099", doble_confirmacion=True, modul="participacio"
    )
    assert r["estats"] == {"participacio": "PROVES", "escrutini": "OBERTA"}  # only the chosen module
    r = ini.ejecutar(ctx, c.id, "INI-1", codigo_confirmacion="C2099", doble_confirmacion=True)
    assert r["estats"] == {"participacio": "PROVES", "escrutini": "PROVES"}


def test_ini_never_in_closed(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    _estats(conn, c.id, "TANCADA", "TANCADA")
    db.expire_all()
    for proces in ("INI-1", "INI-2", "INI-3", "INI-4"):
        with pytest.raises(Conflict):
            ini.ejecutar(ctx, c.id, proces, codigo_confirmacion="C2099", doble_confirmacion=True, motivo="x")


def test_ini_wrong_code_changes_nothing(ctx, db, conn, amb_dades):
    c, _ = amb_dades
    with pytest.raises(InvalidData):
        ini.ejecutar(ctx, c.id, "INI-4", codigo_confirmacion="C2098")
    assert _sumas(conn, c.id)["comunicadas"] == 20


def test_ini_unknown_process(ctx, amb_dades):
    c, _ = amb_dades
    with pytest.raises(NotFound):
        ini.resumen(ctx, c.id, "INI-9")


# ------------------------------------------------------------------ catàleg
def test_option_duplicates_and_colors(ctx, db):
    o = cat.crear_opcion(ctx, nombre="Partit dels Gats Independents", siglas="PGI", color="da291c")
    assert o.color == "#DA291C"
    with pytest.raises(ConfirmationRequired) as exc:
        cat.crear_opcion(ctx, nombre="Partit dels Gats Independent", siglas="P.G.I.", color="#000000")
    assert exc.value.detail["semblants"][0]["siglas"] == "PGI"
    with pytest.raises(Conflict):
        cat.crear_opcion(ctx, nombre="Una altra cosa", siglas="PGI", color="#000000", confirmar_duplicat=True)
    cat.modificar_opcion(ctx, o.id, {"activa": False})
    # Deactivated: the acronym can be reused by a new active option.
    assert cat.crear_opcion(
        ctx, nombre="Una altra cosa", siglas="PGI", color="#000", confirmar_duplicat=True
    ).id


# ------------------------------------------------------------------ col·legis per convocatòria
def _colegis(conn, conv_id):
    return conn.execute(
        text(
            "SELECT g.nombre, g.direccion, g.url_mapa, COUNT(m.id) AS meses FROM colegio g "
            "LEFT JOIN mesa m ON m.colegio_id = g.id WHERE g.convocatoria_id = :c GROUP BY g.id ORDER BY g.nombre"
        ),
        {"c": conv_id},
    ).all()


def test_step3_creates_the_colegis_of_the_convocatoria_from_the_census(ctx, db, conn, censo, colegios):
    c = _nova(ctx)
    r = conv_svc.generar_mesas(ctx, c.id)
    db.flush()
    g = _colegis(conn, c.id)
    assert [x.nombre for x in g] == colegios and r["colegis"] == 3
    assert sum(x.meses for x in g) == 90 - len(SIN_COLEGIO)
    assert g[0].direccion == "Carrer Fals 1"
    assert g[0].url_mapa == "https://www.google.com/maps/search/?api=1&query=Carrer+Fals+1%2C+Rub%C3%AD"


def test_colegis_are_per_convocatoria_and_regenerated(ctx, db, conn, censo, colegios):
    a, b = _nova(ctx), _nova(ctx, codigo="B2099", tipo_id=2)
    conv_svc.generar_mesas(ctx, a.id)
    conv_svc.generar_mesas(ctx, b.id)
    db.flush()
    assert len(_colegis(conn, a.id)) == len(_colegis(conn, b.id)) == 3
    ids_a = {
        x[0] for x in conn.execute(text("SELECT id FROM colegio WHERE convocatoria_id = :c"), {"c": a.id})
    }
    conv_svc.generar_mesas(ctx, a.id, confirmar=True)
    db.flush()
    nous = {
        x[0] for x in conn.execute(text("SELECT id FROM colegio WHERE convocatoria_id = :c"), {"c": a.id})
    }
    assert len(nous) == 3 and not nous & ids_a  # regenerated with the mesas
    assert len(_colegis(conn, b.id)) == 3  # the other convocatoria keeps its own


def test_colegi_can_be_edited(ctx, db, conn, preparada):
    from elecgestio_api.services import colegis as colegis_svc

    g = colegis_svc.listar(ctx, preparada.id)
    assert len(g) == 3 and g[0]["meses"] and g[0]["cens"]
    colegis_svc.modificar(ctx, preparada.id, g[0]["id"], {"url_mapa": "https://maps.example/escola"})
    with pytest.raises(InvalidData):
        colegis_svc.modificar(ctx, preparada.id, g[0]["id"], {"url_mapa": "http://insegur"})
    with pytest.raises(Conflict):
        colegis_svc.modificar(
            ctx, preparada.id, g[0]["id"], {"nombre": g[1]["nombre"], "direccion": g[1]["direccion"]}
        )
    altra = _nova(ctx, codigo="ALTRA", tipo_id=2, amb_cens=False)
    with pytest.raises(NotFound):
        colegis_svc.modificar(ctx, altra.id, g[0]["id"], {"nombre": "X"})


# ------------------------------------------------------------------ esborrar i canvi d'estat manual
def test_delete_convocatoria_removes_everything_but_the_audit(ctx, db, conn, preparada):
    cid = preparada.id
    with pytest.raises(Conflict):  # Only from the trash
        conv_svc.eliminar(ctx, cid, "C2099")
    conn.execute(text("UPDATE convocatoria SET vigente = FALSE WHERE id = :c"), {"c": cid})
    db.expire_all()
    conv_svc.a_paperera(ctx, cid)
    with pytest.raises(InvalidData):
        conv_svc.eliminar(ctx, cid, "C2098")
    r = conv_svc.eliminar(ctx, cid, "C2099", "Prova")
    db.flush()
    assert (r["meses"], r["registres_vots"], r["partits"], r["colegis"]) == (90, 90 * N_PARTITS, N_PARTITS, 3)
    for taula in (
        "convocatoria WHERE id",
        "mesa WHERE convocatoria_id",
        "voto_mesa WHERE convocatoria_id",
        "convocatoria_opcion WHERE convocatoria_id",
        "colegio WHERE convocatoria_id",
        "censo_mesa WHERE convocatoria_id",
    ):
        assert conn.execute(text(f"SELECT COUNT(*) FROM {taula} = :c"), {"c": cid}).scalar() == 0, taula
    aud = conn.execute(
        text(
            "SELECT accion, motivo FROM auditoria WHERE recurso = 'convocatoria' AND id_recurso = :c ORDER BY id DESC"
        ),
        {"c": str(cid)},
    ).first()
    assert tuple(aud) == ("ESBORRAR", "Prova")
    assert (
        conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE convocatoria_id = :c"), {"c": cid}).scalar()
        > 1
    )


@pytest.mark.parametrize("estats", [("OBERTA", "PROVES"), ("PROVES", "TANCADA")])
def test_manual_state_change_needs_a_reason_and_a_confirmation(ctx, db, conn, preparada, estats):
    _estats(conn, preparada.id, *estats)
    db.expire_all()
    for modul, estat in zip(("participacio", "escrutini"), estats, strict=True):
        if estat not in ("PREPARACIO", "PROVES"):
            with pytest.raises(InvalidData):  # a reason is required
                conv_svc.cambiar_estado(ctx, preparada.id, modul, "PROVES", manual=True, confirmar=True)
            with pytest.raises(ConfirmationRequired):
                conv_svc.cambiar_estado(
                    ctx, preparada.id, modul, "PROVES", manual=True, motivo="Per esborrar-la"
                )
            conv_svc.cambiar_estado(
                ctx, preparada.id, modul, "PROVES", manual=True, motivo="Per esborrar-la", confirmar=True
            )
    db.flush()
    assert (
        conn.execute(
            text(
                "SELECT COUNT(*) FROM auditoria WHERE accion = 'CANVI_ESTAT_MANUAL' AND convocatoria_id = :c"
            ),
            {"c": preparada.id},
        ).scalar()
        == 1
    )


def test_manual_state_change_skips_the_normal_rules(ctx, db, conn, censo):
    c = _nova(ctx)  # no mesas: PREPARACIO → OBERTA is not a normal transition
    conv_svc.cambiar_estado(
        ctx, c.id, "escrutini", "OBERTA", manual=True, motivo="Prova manual", confirmar=True
    )
    db.flush()
    assert _estats(conn, c.id) == ("PREPARACIO", "OBERTA")
    with pytest.raises(InvalidData):
        conv_svc.cambiar_estado(ctx, c.id, "escrutini", "OBERTA", manual=True, motivo="Prova", confirmar=True)


# ------------------------------------------------------------------ via HTTP (errors i auditoria)
@pytest.fixture
def http(db):
    app = create_app()
    admin = SessionUser("admin1", "Admin Prova", Role.ADMIN, "jti", "csrf", 0, 0)
    app.dependency_overrides[require_admin] = lambda: admin
    app.dependency_overrides[get_session] = lambda: db
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def test_wizard_over_http(http, conn, censo, partits):
    r = http.post(
        "/api/v1/admin/convocatories",
        json={
            "tipo_id": 4,
            "codigo": "H2099",
            "nombre": "Prova HTTP",
            "fecha": FUTURA.isoformat(),
            "num_avances": 3,
            "hora_avance1": "11:00",
            "hora_avance2": "14:00",
            "hora_avance3": "18:00",
        },
    )
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    _carrega_cens(conn, cid)
    assert r.json()["assistent"][1]["estat"] == "pendent"
    assert http.post(f"/api/v1/admin/convocatories/{cid}/vigent", json={}).status_code == 200
    r = http.post(f"/api/v1/admin/convocatories/{cid}/meses/generacio", json={})
    assert r.status_code == 200 and r.json()["meses"] == 90
    r = http.post(f"/api/v1/admin/convocatories/{cid}/meses/generacio", json={})
    assert r.status_code == 409 and r.json()["info"]["confirmacio"] == "confirmar"
    body = {"partits": [{"opcion_id": oid, "orden": n + 1} for n, oid in enumerate(partits[:5])]}
    assert http.put(f"/api/v1/admin/convocatories/{cid}/opcions", json=body).status_code == 200
    r = http.post(f"/api/v1/admin/convocatories/{cid}/estat", json={"estat": "PROVES"})
    assert r.status_code == 422  # the module is required
    r = http.post(
        f"/api/v1/admin/convocatories/{cid}/estat", json={"modul": "participacio", "estat": "PROVES"}
    )
    assert r.status_code == 200
    assert (r.json()["estado_participacio"], r.json()["estado_escrutini"]) == ("PROVES", "PREPARACIO")
    r = http.post(f"/api/v1/admin/convocatories/{cid}/estat", json={"modul": "escrutini", "estat": "PROVES"})
    assert r.status_code == 200 and r.json()["estado_escrutini"] == "PROVES"
    r = http.get(f"/api/v1/admin/convocatories/{cid}/inicialitzacions/INI-4")
    assert r.status_code == 200 and r.json()["meses"] == 90
    r = http.post(f"/api/v1/admin/convocatories/{cid}/inicialitzacions/INI-4", json={"codi_confirmacio": "X"})
    assert r.status_code == 422 and "codi" in r.json()["detail"]
    r = http.post(
        f"/api/v1/admin/convocatories/{cid}/inicialitzacions/INI-4", json={"codi_confirmacio": "H2099"}
    )
    assert r.status_code == 200
    acciones = (
        conn.execute(text("SELECT accion FROM auditoria WHERE convocatoria_id = :c ORDER BY id"), {"c": cid})
        .scalars()
        .all()
    )
    assert acciones == [
        "CREAR",
        "MARCAR_VIGENT",
        "GENERAR_MESES",
        "GUARDAR_PARTITS",
        "CANVI_ESTAT",
        "CANVI_ESTAT",
        "INICIALITZAR",
    ]
    r = http.get(f"/api/v1/admin/convocatories/{cid}/inicialitzacions/INI-4?modul=escrutini")
    assert r.status_code == 200 and r.json()["moduls"] == ["escrutini"]
    r = http.get(f"/api/v1/admin/convocatories/{cid}/inicialitzacions/INI-4?modul=altres")
    assert r.status_code == 422
    assert (
        http.post(
            "/api/v1/admin/convocatories",
            json={
                "tipo_id": 5,
                "codigo": "S2099",
                "nombre": "Senat",
                "fecha": FUTURA.isoformat(),
                "num_avances": 2,
                "hora_avance1": "11:00",
                "hora_avance2": "14:00",
            },
        ).status_code
        == 422
    )


def test_colegis_and_delete_over_http(http, conn, db, preparada):
    r = http.get(f"/api/v1/admin/convocatories/{preparada.id}/colegis")
    assert r.status_code == 200 and len(r.json()) == 3
    gid = r.json()[0]["id"]
    r = http.patch(
        f"/api/v1/admin/convocatories/{preparada.id}/colegis/{gid}", json={"direccion": "Plaça Nova, 2"}
    )
    assert r.status_code == 200 and r.json()["direccion"] == "Plaça Nova, 2"
    # Paperera → esborrat definitiu
    r = http.request("DELETE", f"/api/v1/admin/paperera/{preparada.id}", json={"codi_confirmacio": "C2099"})
    assert r.status_code == 409
    assert (
        http.post(f"/api/v1/admin/convocatories/{preparada.id}/paperera", json={}).status_code == 409
    )  # vigent
    conn.execute(text("UPDATE convocatoria SET vigente = FALSE WHERE id = :c"), {"c": preparada.id})
    db.expire_all()
    assert http.post(f"/api/v1/admin/convocatories/{preparada.id}/paperera", json={}).status_code == 200
    assert http.get(f"/api/v1/admin/convocatories/{preparada.id}").status_code == 404
    r = http.request("DELETE", f"/api/v1/admin/paperera/{preparada.id}", json={"codi_confirmacio": "X"})
    assert r.status_code == 422
    r = http.request("DELETE", f"/api/v1/admin/paperera/{preparada.id}", json={"codi_confirmacio": "C2099"})
    assert r.status_code == 200 and r.json()["meses"] == 90
    assert http.get("/api/v1/admin/paperera").json() == []
