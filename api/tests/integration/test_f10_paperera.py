# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Paperera de convocatòries on MySQL: send, hide everywhere, restore, purge."""

import pytest
from sqlalchemy import text

from elecgestio_api.domain.errors import Conflict, NotFound
from elecgestio_api.services import convocatorias as conv_svc
from elecgestio_api.services import publico as pub
from tests.integration import test_f3 as f3
from tests.integration import test_f4b as f4b
from tests.integration import test_f5 as f5

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada
gestor = f4b.gestor


def _no_vigent(db, conn, conv_id):
    conn.execute(text("UPDATE convocatoria SET vigente = FALSE WHERE id = :c"), {"c": conv_id})
    db.expire_all()


@pytest.fixture(autouse=True)
def sense_cache():
    pub.CACHE.clear()
    yield
    pub.CACHE.clear()


def test_the_trash_hides_a_closed_convocatoria_with_data_and_keeps_everything(ctx, db, conn, preparada):
    f3._estats(conn, preparada.id, "TANCADA", "TANCADA")
    _no_vigent(db, conn, preparada.id)
    meses = conn.execute(
        text("SELECT COUNT(*) FROM mesa WHERE convocatoria_id = :c"), {"c": preparada.id}
    ).scalar()
    conv_svc.a_paperera(ctx, preparada.id, "Duplicada")
    db.flush()
    assert preparada.id not in [c.id for c in conv_svc.listar_convocatorias(ctx)]
    with pytest.raises(NotFound):
        conv_svc.get_conv(ctx, preparada.id)
    with pytest.raises(NotFound):  # cannot be marked vigent or changed while in the trash
        conv_svc.marcar_vigente(ctx, preparada.id)
    with pytest.raises(NotFound):
        pub.vots(db, preparada.id)
    (fila,) = conv_svc.paperera(ctx)
    assert (fila["codigo"], fila["esborrada_per"], fila["esborrada_motiu"], fila["meses"]) == (
        "C2099",
        ctx.usuario,
        "Duplicada",
        meses,
    )
    # nothing deleted, out of open data
    assert (
        conn.execute(
            text("SELECT COUNT(*) FROM mesa WHERE convocatoria_id = :c"), {"c": preparada.id}
        ).scalar()
        == meses
    )
    assert (
        conn.execute(text("SELECT COUNT(*) FROM od_convocatorias WHERE CODI_CONVOCATORIA = 'C2099'")).scalar()
        == 0
    )
    assert conn.execute(text("SELECT COUNT(*) FROM od_mesas WHERE CODI_CONVOCATORIA = 'C2099'")).scalar() == 0

    conv_svc.recupera(ctx, preparada.id)
    db.flush()
    assert conv_svc.get_conv(ctx, preparada.id).esborrada_en is None
    assert (
        conn.execute(text("SELECT COUNT(*) FROM od_mesas WHERE CODI_CONVOCATORIA = 'C2099'")).scalar()
        == meses
    )
    accions = [
        r[0]
        for r in conn.execute(
            text("SELECT accion FROM auditoria WHERE convocatoria_id = :c ORDER BY id"), {"c": preparada.id}
        )
    ]
    assert accions[-2:] == ["PAPERERA", "RECUPERA_PAPERERA"]


def test_the_vigent_one_cannot_go_to_the_trash(ctx, db, preparada):
    assert preparada.vigente
    with pytest.raises(Conflict):
        conv_svc.a_paperera(ctx, preparada.id)
    with pytest.raises(Conflict):  # not in the trash
        conv_svc.recupera(ctx, preparada.id)


def test_a_code_in_the_trash_cannot_be_reused(ctx, db, conn, preparada):
    _no_vigent(db, conn, preparada.id)
    conv_svc.a_paperera(ctx, preparada.id)
    db.flush()
    with pytest.raises(Conflict, match="paperera"):
        f3._nova(ctx, codigo="C2099")


def test_a_reference_in_the_trash_disappears_from_the_comparison(gestor, ctx, db, conn, preparada, partits):
    m0 = f4b._mesa(conn, preparada.id, 0)
    ref = f5._historica_vots(conn, "HREF", 2095, f5._codi_mesa(conn, m0["id"]), {partits[0]: 10})
    conv_svc.cambiar_estado(ctx, preparada.id, "escrutini", "PROVES")
    db.flush()
    assert ref in [r["id"] for r in pub.vots(db, preparada.id)["referencies"]]
    conv_svc.a_paperera(ctx, ref)
    db.flush()
    pub.CACHE.clear()
    assert ref not in [r["id"] for r in pub.vots(db, preparada.id)["referencies"]]
