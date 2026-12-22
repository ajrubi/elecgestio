# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Escrutini multi-user: temporary reservation of a mesa, on MySQL.

Two operators work at the same time on the synthetic convocatòria of test_f3 (no personal data).
"""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.deps import require_gestio
from elecgestio_api.auth.identity import Role
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.db.session import get_session
from elecgestio_api.domain.errors import Conflict
from elecgestio_api.main import create_app
from elecgestio_api.services import Ctx
from elecgestio_api.services import escrutini as svc
from tests.integration import test_f3 as f3
from tests.integration import test_f4b as f4b

pytestmark = pytest.mark.mysql

db, ctx, censo, colegios, partits, preparada = f3.db, f3.ctx, f3.censo, f3.colegios, f3.partits, f3.preparada
gestor, proves = f4b.gestor, f4b.proves
_mesa = f4b._mesa


@pytest.fixture
def maria(db):
    return Ctx(db=db, usuario="maria", auditor=Auditor(), nom="Maria Prova")


@pytest.fixture
def pere(db):
    return Ctx(db=db, usuario="pere", auditor=Auditor(), nom="Pere Prova")


def test_open_reserves_and_others_see_who_has_it(maria, pere, conn, proves):
    m = _mesa(conn, proves.id)
    r = svc.reservar(maria, m["id"])
    assert r["nom"] == "Maria Prova" and r["meva"]
    assert svc.reservar(maria, m["id"])["meva"]  # renewing is idempotent
    with pytest.raises(Conflict) as exc:
        svc.reservar(pere, m["id"])
    d = exc.value.detail
    assert d["codi"] == "MESA_RESERVADA" and d["reserva"]["nom"] == "Maria Prova" and not d["reserva"]["meva"]
    assert "Maria Prova" in exc.value.message
    assert svc.obtener(pere, m["id"])["reserva"] == {**r, "meva": False}
    fila = next(f for f in svc.listar(pere)["meses"] if f["id"] == m["id"])
    assert fila["reserva"]["nom"] == "Maria Prova"
    assert all(f["reserva"] is None for f in svc.listar(pere)["meses"] if f["id"] != m["id"])


def test_writes_are_refused_while_another_person_has_it(maria, pere, conn, proves, partits):
    m = _mesa(conn, proves.id)
    svc.reservar(maria, m["id"])
    with pytest.raises(Conflict) as exc:
        svc.guardar(pere, m["id"], version=m["version"], votos={partits[0]: 5}, votantes=5)
    assert exc.value.detail["codi"] == "MESA_RESERVADA"
    with pytest.raises(Conflict):
        svc.escrutar(pere, m["id"], version=m["version"], votos={partits[0]: 5}, votantes=5)
    r = svc.guardar(maria, m["id"], version=m["version"], votos={partits[0]: 5}, votantes=5)
    assert r["reserva"] is None  # saving frees it
    r = svc.guardar(pere, m["id"], version=r["version"], votos={partits[0]: 6}, votantes=6)
    assert r["total_votos"] == 6


def test_take_over_is_audited(maria, pere, db, conn, proves):
    m = _mesa(conn, proves.id)
    svc.reservar(maria, m["id"])
    r = svc.reservar(pere, m["id"], prendre=True)
    assert r["nom"] == "Pere Prova" and r["meva"]
    db.flush()
    with pytest.raises(Conflict) as exc:  # Maria's screen renews and finds it was taken
        svc.reservar(maria, m["id"])
    assert exc.value.detail["reserva"]["nom"] == "Pere Prova"
    row = conn.execute(
        text("SELECT usuario, valor_anterior, valor_nuevo FROM auditoria WHERE accion = 'PRENDRE_MESA'")
    ).one()
    assert row.usuario == "pere" and "maria" in row.valor_anterior and "pere" in row.valor_nuevo


def test_an_expired_reservation_does_not_count(maria, pere, db, conn, proves, partits):
    m = _mesa(conn, proves.id)
    svc.reservar(maria, m["id"])
    db.flush()
    conn.execute(
        text("UPDATE mesa_reserva SET des_de = des_de - INTERVAL 5 MINUTE, fins = fins - INTERVAL 5 MINUTE")
    )
    assert svc.obtener(pere, m["id"])["reserva"] is None
    assert svc.reservar(pere, m["id"])["nom"] == "Pere Prova"  # no take-over needed
    assert conn.execute(text("SELECT COUNT(*) FROM auditoria WHERE accion = 'PRENDRE_MESA'")).scalar() == 0
    assert svc.RESERVA_DURADA == timedelta(minutes=2)


def test_release_only_frees_your_own(maria, pere, conn, proves):
    m = _mesa(conn, proves.id)
    svc.reservar(maria, m["id"])
    svc.alliberar(pere, m["id"])  # not Pere's: nothing happens
    assert svc.obtener(pere, m["id"])["reserva"]["nom"] == "Maria Prova"
    svc.alliberar(maria, m["id"])
    assert svc.obtener(pere, m["id"])["reserva"] is None


def test_a_scrutinised_mesa_is_not_reserved(maria, conn, proves, partits):
    m = _mesa(conn, proves.id)
    r = svc.escrutar(maria, m["id"], version=m["version"], votos={partits[0]: 5}, votantes=5)
    assert r["comunicada"] and r["reserva"] is None  # scrutinising frees it too
    with pytest.raises(Conflict) as exc:
        svc.reservar(maria, m["id"])
    assert exc.value.detail["codi"] == "MESA_ESCRUTADA"


def test_reservation_over_http(db, conn, proves):
    m = _mesa(conn, proves.id)
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    base = f"/api/v1/gestio/meses/{m['id']}/reserva"
    with TestClient(app, base_url="https://testserver") as c:
        app.dependency_overrides[require_gestio] = lambda: SessionUser(
            "maria", "Maria Prova", Role.GESTIO, "j1", "csrf", 0, 0
        )
        r = c.post(base, json={})
        assert r.status_code == 200 and r.json()["meva"], r.text
        app.dependency_overrides[require_gestio] = lambda: SessionUser(
            "pere", "Pere Prova", Role.GESTIO, "j2", "csrf", 0, 0
        )
        r = c.post(base)
        assert r.status_code == 409 and r.json()["info"]["codi"] == "MESA_RESERVADA"
        r = c.post(base, json={"prendre": True})
        assert r.status_code == 200 and r.json()["nom"] == "Pere Prova"
        assert c.delete(base).status_code == 204
        assert c.get(f"/api/v1/gestio/meses/{m['id']}/escrutini").json()["reserva"] is None
