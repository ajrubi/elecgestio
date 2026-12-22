# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Escrutini module: votes, blancs, nuls and scrutinised mark of the vigent convocatòria.

Gestió and administrators work only on the vigent convocatòria, and only while the escrutini module is
in PROVES or OBERTA. Nothing here looks at the advances nor at the opened mark.

- Saving: total votants, votes, blancs and nuls of a mesa that is not scrutinised yet. The
  total votants is mandatory (≤ cens) and Σ partits + blancs + nuls must be exactly that total.
- Scrutinising: saves (optionally) and marks the mesa as comunicada, with the local time.
- Correcting a scrutinised mesa: un-mark it with a reason, edit it and scrutinise it again.
Every write checks the mesa's version and leaves an audit row with the old and new values.
- Multi-user: opening a pending mesa reserves it for a while (``reservar``), renewed while the
  screen is open. Others see who has it, can only read it, or take it over (audited). Writes are
  refused while another person holds a live reservation.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update
from sqlalchemy.orm.attributes import flag_modified

from elecgestio_api import cache
from elecgestio_api.config import get_settings
from elecgestio_api.db.models import Convocatoria, ConvocatoriaOpcion, Mesa, MesaReserva, Opcion, VotoMesa
from elecgestio_api.domain import escrutini as reglas
from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.domain.estados import ESTADOS_CON_ENTRADA, Modulo, estado_de
from elecgestio_api.services import Ctx, publico
from elecgestio_api.services import regidors as reg
from elecgestio_api.services.participacio import convocatoria_dict, convocatoria_vigente, mesa_vigente

R_MESA = "mesa"
FILTROS_ESTAT = ("totes", "pendents", "fetes")
voto_t = VotoMesa.__table__
RESERVA_DURADA = timedelta(minutes=2)  # the screen renews it every 30 s; it expires if the browser is gone


# =================================================================== helpers
def _comprobar_modulo(conv: Convocatoria) -> None:
    estat = estado_de(conv, Modulo.ESCRUTINI)
    if estat not in ESTADOS_CON_ENTRADA:
        raise Conflict(
            f"El mòdul d'escrutini està en {estat.value}: no s'hi poden introduir dades.",
            detail={"codi": "MODUL_NO_OBERT", "modul": Modulo.ESCRUTINI.value, "estat": estat.value},
        )


def _hora_local():
    return datetime.now(ZoneInfo(get_settings().app_timezone)).time().replace(microsecond=0)


def _partits(ctx: Ctx, conv_id: int, mesa_id: int) -> list[dict]:
    """Parties of the mesa in ENTEL order (the order of the official record), with their votes."""
    rows = ctx.db.execute(
        select(ConvocatoriaOpcion, Opcion, VotoMesa.votos)
        .join(Opcion, Opcion.id == ConvocatoriaOpcion.opcion_id)
        .join(
            VotoMesa,
            (VotoMesa.opcion_id == ConvocatoriaOpcion.opcion_id) & (VotoMesa.mesa_id == mesa_id),
            isouter=True,
        )
        .where(ConvocatoriaOpcion.convocatoria_id == conv_id)
        .order_by(ConvocatoriaOpcion.orden)
    ).all()
    return [
        {
            "opcion_id": o.id,
            "entel": co.orden,
            "siglas": o.siglas,
            "nombre": o.nombre,
            "color": co.color or o.color,
            "vots": int(v or 0),
        }
        for co, o, v in rows
    ]


def _hora(t) -> str | None:
    return t.strftime("%H:%M") if t else None


def _fila(m: Mesa) -> dict:
    return {
        "id": m.id,
        "distrito": m.distrito,
        "seccion": m.seccion,
        "letra": m.letra,
        "censo": m.censo,
        # participació, only to show it: the scrutiny never uses the advances
        "avance1": m.avance1,
        "avance2": m.avance2,
        "avance3": m.avance3,
        "hora_avance1": _hora(m.hora_avance1),
        "hora_avance2": _hora(m.hora_avance2),
        "hora_avance3": _hora(m.hora_avance3),
        "blancos": m.blancos,
        "nulos": m.nulos,
        "total_votantes": m.total_votantes,
        "total_votos": m.total_votos,
        "comunicada": bool(m.comunicada),
        "hora_comunicada": m.hora_comunicada.strftime("%H:%M") if m.hora_comunicada else None,
        "version": m.version,
    }


def _detalle(ctx: Ctx, conv: Convocatoria, m: Mesa) -> dict:
    return {
        **_fila(m),
        "partits": _partits(ctx, conv.id, m.id),
        "reserva": _reserva_dict(ctx, _reserva_activa(ctx, m.id)),
    }


# =================================================================== reserves
def _ara() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _reserva_activa(ctx: Ctx, mesa_id: int, *, lock: bool = False) -> MesaReserva | None:
    stmt = select(MesaReserva).where(MesaReserva.mesa_id == mesa_id, MesaReserva.fins > _ara())
    if lock:
        stmt = stmt.with_for_update()
    return ctx.db.scalar(stmt)


def _reserva_dict(ctx: Ctx, r: MesaReserva | None) -> dict | None:
    if r is None:
        return None
    local = ZoneInfo(get_settings().app_timezone)
    return {
        "nom": r.nom,
        "des_de": r.des_de.replace(tzinfo=UTC).astimezone(local).strftime("%H:%M"),
        "meva": r.usuario == ctx.usuario,
    }


def _ocupada(ctx: Ctx, r: MesaReserva) -> Conflict:
    d = _reserva_dict(ctx, r) or {}
    return Conflict(
        f"La mesa està en edició per {r.nom} des de les {d.get('des_de')}.",
        detail={"codi": "MESA_RESERVADA", "reserva": d},
    )


def _comprobar_reserva(ctx: Ctx, mesa_id: int) -> None:
    """Writes are refused while another person holds a live reservation of the mesa."""
    r = _reserva_activa(ctx, mesa_id, lock=True)
    if r is not None and r.usuario != ctx.usuario:
        raise _ocupada(ctx, r)


def _alliberar(ctx: Ctx, mesa_id: int) -> None:
    ctx.db.execute(
        delete(MesaReserva).where(MesaReserva.mesa_id == mesa_id, MesaReserva.usuario == ctx.usuario)
    )


def reservar(ctx: Ctx, mesa_id: int, *, prendre: bool = False) -> dict:
    """Reserve (or renew) a pending mesa for the current user for RESERVA_DURADA.

    If another person holds it: MESA_RESERVADA, unless ``prendre`` (take it over), which is audited.
    """
    conv = convocatoria_vigente(ctx)
    _comprobar_modulo(conv)
    mesa = mesa_vigente(ctx, conv, mesa_id, lock=True)  # serialises reservations of the same mesa
    if mesa.comunicada:
        raise Conflict("La mesa ja està escrutada.", detail={"codi": "MESA_ESCRUTADA"})
    ara = _ara()
    r = ctx.db.get(MesaReserva, mesa_id, with_for_update=True)
    viva = r is not None and r.fins > ara
    if r is not None and viva and r.usuario != ctx.usuario:
        if not prendre:
            raise _ocupada(ctx, r)
        ctx.audit(
            "PRENDRE_MESA",
            R_MESA,
            id_recurso=str(mesa.id),
            convocatoria_id=conv.id,
            valor_anterior={"reservada_per": r.usuario},
            valor_nuevo={"reservada_per": ctx.usuario},
        )
    nom = (ctx.nom or ctx.usuario)[:150]
    if r is None:
        r = MesaReserva(mesa_id=mesa.id, usuario=ctx.usuario, nom=nom, des_de=ara, fins=ara + RESERVA_DURADA)
        ctx.db.add(r)
    else:
        if not (viva and r.usuario == ctx.usuario):
            r.des_de = ara
        r.usuario, r.nom, r.fins = ctx.usuario, nom, ara + RESERVA_DURADA
    ctx.db.flush()
    return _reserva_dict(ctx, r) or {}


def alliberar(ctx: Ctx, mesa_id: int) -> None:
    """Release the current user's reservation of the mesa (nothing if it is someone else's)."""
    conv = convocatoria_vigente(ctx)
    mesa_vigente(ctx, conv, mesa_id)
    _alliberar(ctx, mesa_id)


def _bloquear(ctx: Ctx, conv: Convocatoria, mesa_id: int, version: int) -> Mesa:
    mesa = mesa_vigente(ctx, conv, mesa_id, lock=True)
    if mesa.version != version:
        raise Conflict(
            "Una altra persona ha modificat aquesta mesa. Recarrega-la abans de desar.",
            detail={"codi": "VERSIO_OBSOLETA", "mesa": _detalle(ctx, conv, mesa)},
        )
    return mesa


# =================================================================== consultes
def listar(
    ctx: Ctx, *, estat: str = "totes", districte: int | None = None, seccio: int | None = None
) -> dict:
    """Lists «pendents / fetes». The summary always counts every mesa of the convocatòria."""
    conv = convocatoria_vigente(ctx)
    todas = list(
        ctx.db.scalars(
            select(Mesa)
            .where(Mesa.convocatoria_id == conv.id)
            .order_by(Mesa.distrito, Mesa.seccion, Mesa.letra)
        )
    )
    filtradas = [
        m
        for m in todas
        if (estat == "totes" or (estat == "fetes") == bool(m.comunicada))
        and (districte is None or m.distrito == districte)
        and (seccio is None or m.seccion == seccio)
    ]
    fetes = [m for m in todas if m.comunicada]
    reserves = {
        r.mesa_id: _reserva_dict(ctx, r)
        for r in ctx.db.scalars(
            select(MesaReserva)
            .join(Mesa, Mesa.id == MesaReserva.mesa_id)
            .where(Mesa.convocatoria_id == conv.id, MesaReserva.fins > _ara())
        )
    }
    cens_total = sum(m.censo for m in todas)
    cens_escrutat = sum(m.censo for m in fetes)
    return {
        "convocatoria": convocatoria_dict(conv),
        "meses": [{**_fila(m), "reserva": reserves.get(m.id)} for m in filtradas],
        "resum": {
            "meses": len(todas),
            "escrutades": len(fetes),
            "pct_meses": round(100 * len(fetes) / len(todas), 1) if todas else 0.0,
            "cens_total": cens_total,
            "cens_escrutat": cens_escrutat,
            "pct_cens": round(100 * cens_escrutat / cens_total, 1) if cens_total else 0.0,
            "vots_escrutats": sum(m.total_votos for m in fetes),
        },
    }


def obtener(ctx: Ctx, mesa_id: int) -> dict:
    conv = convocatoria_vigente(ctx)
    return _detalle(ctx, conv, mesa_vigente(ctx, conv, mesa_id))


# =================================================================== escriptura
def _aplicar(
    ctx: Ctx,
    conv: Convocatoria,
    mesa: Mesa,
    votos: dict[int, int] | None,
    blancos: int | None,
    nulos: int | None,
    votantes: int | None,
    *,
    quadrar: bool,
) -> tuple[dict, dict]:
    """Validate and write the new values. Returns (before, after) with only what changed."""
    actuales = {
        oid: v
        for oid, v in ctx.db.execute(
            select(voto_t.c.opcion_id, voto_t.c.votos).where(voto_t.c.mesa_id == mesa.id)
        ).all()
    }
    votos = votos or {}
    desconocidas = sorted(set(votos) - set(actuales))
    if desconocidas:
        raise InvalidData(
            "Hi ha partits que no són d'aquesta convocatòria.",
            detail={"codi": "PARTIT_DESCONEGUT", "opcions": desconocidas},
        )
    nuevos = {**actuales, **votos}
    b = mesa.blancos if blancos is None else blancos
    n = mesa.nulos if nulos is None else nulos
    vt = mesa.total_votantes if votantes is None else votantes
    t = reglas.validar(mesa.censo, nuevos, b, n, vt, quadrar=quadrar)

    siglas = dict(ctx.db.execute(select(Opcion.id, Opcion.siglas).where(Opcion.id.in_(list(actuales)))).all())
    antes: dict = {}
    despues: dict = {}
    cambian = {oid: v for oid, v in nuevos.items() if v != actuales[oid]}
    for oid, v in cambian.items():
        ctx.db.execute(
            update(voto_t).where(voto_t.c.mesa_id == mesa.id, voto_t.c.opcion_id == oid).values(votos=v)
        )
    if cambian:
        antes["vots"] = {siglas[oid]: actuales[oid] for oid in cambian}
        despues["vots"] = {siglas[oid]: v for oid, v in cambian.items()}
    for campo, valor in (("total_votantes", vt), ("blancos", b), ("nulos", n), ("total_votos", t)):
        if getattr(mesa, campo) != valor:
            antes[campo], despues[campo] = getattr(mesa, campo), valor
            setattr(mesa, campo, valor)
    if despues:
        flag_modified(mesa, "total_votos")  # a new version even if only the votes table changed
    return antes, despues


def guardar(
    ctx: Ctx,
    mesa_id: int,
    *,
    version: int,
    votos: dict[int, int] | None = None,
    blancos: int | None = None,
    nulos: int | None = None,
    votantes: int | None = None,
) -> dict:
    """Save the scrutiny of a mesa without scrutinising it. Fields left as None do not change.

    It may be saved even if the votes do not add up with the total votants; the mesa stays
    pending until it is scrutinised, which does require them to add up.
    """
    conv = convocatoria_vigente(ctx)
    _comprobar_modulo(conv)
    mesa = _bloquear(ctx, conv, mesa_id, version)
    _comprobar_reserva(ctx, mesa.id)
    if mesa.comunicada:
        raise Conflict(
            "La mesa ja està escrutada. Per corregir-la, primer desmarca-la indicant el motiu.",
            detail={"codi": "MESA_ESCRUTADA"},
        )
    antes, despues = _aplicar(ctx, conv, mesa, votos, blancos, nulos, votantes, quadrar=False)
    _alliberar(ctx, mesa.id)  # saved: the mesa is free again (the screen reserves it if edited again)
    if despues:
        ctx.db.flush()
        ctx.audit(
            "VOTS",
            R_MESA,
            id_recurso=str(mesa.id),
            convocatoria_id=conv.id,
            valor_anterior=antes,
            valor_nuevo=despues,
        )
        cache.invalidate_public(conv.id)
    return _detalle(ctx, conv, mesa)


def escrutar(
    ctx: Ctx,
    mesa_id: int,
    *,
    version: int,
    votos: dict[int, int] | None = None,
    blancos: int | None = None,
    nulos: int | None = None,
    votantes: int | None = None,
) -> dict:
    """Save (if values are sent) and mark the mesa as scrutinised (comunicada) with the local time."""
    conv = convocatoria_vigente(ctx)
    _comprobar_modulo(conv)
    mesa = _bloquear(ctx, conv, mesa_id, version)
    _comprobar_reserva(ctx, mesa.id)
    if mesa.comunicada:
        raise Conflict("La mesa ja està escrutada.", detail={"codi": "MESA_ESCRUTADA"})
    antes, despues = _aplicar(ctx, conv, mesa, votos, blancos, nulos, votantes, quadrar=True)
    _alliberar(ctx, mesa.id)
    mesa.comunicada = True
    mesa.hora_comunicada = _hora_local()
    ctx.db.flush()
    ctx.audit(
        "ESCRUTAR",
        R_MESA,
        id_recurso=str(mesa.id),
        convocatoria_id=conv.id,
        valor_anterior={**antes, "comunicada": False},
        valor_nuevo={
            **despues,
            "comunicada": True,
            "hora_comunicada": mesa.hora_comunicada.strftime("%H:%M"),
            "total_votos": mesa.total_votos,
        },
    )
    cache.invalidate_public(conv.id)
    return _detalle(ctx, conv, mesa)


def desmarcar(ctx: Ctx, mesa_id: int, *, version: int, motivo: str) -> dict:
    """Correction: the mesa stops being scrutinised (votes are kept) so it can be edited."""
    motivo = (motivo or "").strip()
    if not motivo:
        raise InvalidData("Cal indicar el motiu de la correcció.", detail={"codi": "MOTIU_OBLIGATORI"})
    conv = convocatoria_vigente(ctx)
    _comprobar_modulo(conv)
    mesa = _bloquear(ctx, conv, mesa_id, version)
    _comprobar_reserva(ctx, mesa.id)
    if not mesa.comunicada:
        raise Conflict("La mesa no està escrutada.", detail={"codi": "MESA_NO_ESCRUTADA"})
    hora = mesa.hora_comunicada.strftime("%H:%M") if mesa.hora_comunicada else None
    mesa.comunicada = False
    mesa.hora_comunicada = None
    ctx.db.flush()
    ctx.audit(
        "DESESCRUTAR",
        R_MESA,
        id_recurso=str(mesa.id),
        convocatoria_id=conv.id,
        valor_anterior={"comunicada": True, "hora_comunicada": hora, "total_votos": mesa.total_votos},
        valor_nuevo={"comunicada": False, "hora_comunicada": None},
        motivo=motivo[:500],
    )
    cache.invalidate_public(conv.id)
    return _detalle(ctx, conv, mesa)


def regidors(ctx: Ctx) -> dict:
    """The council of the vigent convocatòria with the mesas scrutinised so far.

    Gestió sees it in every state of the module (also PREPARACIO/PROVES); None if it elects no council."""
    conv = convocatoria_vigente(ctx)
    return {
        "convocatoria": convocatoria_dict(conv),
        "regidors": reg.consistori(
            ctx.db, conv, publico._meses(ctx.db, conv.id), publico._partits(ctx.db, conv.id)
        ),
    }
