# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Migration 0011: the seats are stored when the scrutiny is closed and published in od_resultados."""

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


@pytest.fixture(autouse=True)
def sense_cache():
    pub.CACHE.clear()
    yield
    pub.CACHE.clear()


def _obre(db, conn, conv_id):
    """The scrutiny goes to OBERTA (the normal way needs the initialisation, not what is tested here)."""
    conn.execute(text("UPDATE convocatoria SET estado_escrutini = 'OBERTA' WHERE id = :c"), {"c": conv_id})
    db.expire_all()


def _desats(conn, conv_id):
    return dict(
        conn.execute(
            text("SELECT opcion_id, regidores FROM convocatoria_opcion WHERE convocatoria_id = :c"),
            {"c": conv_id},
        ).all()
    )


def _od(conn, codi):
    return dict(
        conn.execute(
            text("SELECT CODI_PARTIT, TOTAL_REGIDORS FROM od_resultados WHERE CODI_CONVOCATORIA = :c"),
            {"c": codi},
        ).all()
    )


def _accions(conn, conv_id):
    return [
        r[0]
        for r in conn.execute(
            text(
                "SELECT accion FROM auditoria WHERE convocatoria_id = :c AND accion = 'REGIDORS_DESATS' ORDER BY id"
            ),
            {"c": conv_id},
        ).all()
    ]


def test_closing_the_scrutiny_stores_the_seats_and_reopening_removes_them(
    gestor, ctx, db, conn, municipal, partits
):
    a, b, c = partits[:3]
    f9._escruta(gestor, conn, municipal.id, 0, {a: 300, b: 100, c: 4})
    _obre(db, conn, municipal.id)
    assert set(_desats(conn, municipal.id).values()) == {None}
    assert set(_od(conn, municipal.codigo).values()) == {None}  # open: provisional, no seats

    conv_svc.cambiar_estado(ctx, municipal.id, "escrutini", "TANCADA", confirmar=True)
    db.flush()
    desats = _desats(conn, municipal.id)
    assert (desats[a], desats[b], desats[c]) == (4, 1, 0)
    assert all(v == 0 for k, v in desats.items() if k not in (a, b))
    assert {k: v for k, v in _od(conn, municipal.codigo).items() if v} == {a: 4, b: 1}
    assert _accions(conn, municipal.id) == ["REGIDORS_DESATS"]

    conv_svc.cambiar_estado(ctx, municipal.id, "escrutini", "OBERTA", motivo="Correcció d'una mesa")
    db.flush()
    assert set(_desats(conn, municipal.id).values()) == {None}
    assert set(_od(conn, municipal.codigo).values()) == {None}
    assert _accions(conn, municipal.id) == ["REGIDORS_DESATS", "REGIDORS_DESATS"]


def test_the_manual_change_also_stores_them(gestor, ctx, db, conn, municipal, partits):
    a, b = partits[:2]
    f9._escruta(gestor, conn, municipal.id, 0, {a: 300, b: 100})
    conv_svc.cambiar_estado(
        ctx, municipal.id, "escrutini", "TANCADA", manual=True, motivo="Tancament manual", confirmar=True
    )
    db.flush()
    assert {k: v for k, v in _desats(conn, municipal.id).items() if v} == {a: 4, b: 1}


def test_a_new_vigent_one_closes_the_previous_scrutiny_and_stores_its_seats(
    gestor, ctx, db, conn, municipal, partits
):
    a, b = partits[:2]
    f9._escruta(gestor, conn, municipal.id, 0, {a: 300, b: 100})
    _obre(db, conn, municipal.id)
    nova = f3._nova(ctx, codigo="C2098")
    conv_svc.marcar_vigente(ctx, nova.id, confirmar=True)
    db.flush()
    assert {k: v for k, v in _desats(conn, municipal.id).items() if v} == {a: 4, b: 1}


def test_other_types_keep_what_they_have(ctx, db, conn, preparada, partits):
    """A closed Congrés has no council: nothing is calculated, and migrated values are kept."""
    conn.execute(
        text("UPDATE convocatoria_opcion SET regidores = 0 WHERE convocatoria_id = :c"), {"c": preparada.id}
    )
    _obre(db, conn, preparada.id)
    conn.execute(
        text("UPDATE convocatoria_opcion SET regidores = 0 WHERE convocatoria_id = :c"), {"c": preparada.id}
    )
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "TANCADA", confirmar=True)
    db.flush()
    assert set(_desats(conn, preparada.id).values()) == {0}
    assert _accions(conn, preparada.id) == []
