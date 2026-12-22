# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Participació module: opened mesas and advances of the vigent convocatòria.

Gestió and administrators work only on the vigent convocatòria. Data can be written only while the
participació module is in PROVES or OBERTA; its rules never look at the scrutiny.
Each mesa also carries its polling station and, read only, whether it is scrutinised and its
total of voters, so the grid can show the final turnout. No rule of this module uses them.
"""

from __future__ import annotations

from sqlalchemy import select

from elecgestio_api import cache
from elecgestio_api.db.models import Colegio, Convocatoria, Mesa
from elecgestio_api.domain import participacio as reglas
from elecgestio_api.domain.errors import Conflict, NotFound
from elecgestio_api.domain.estados import ESTADOS_CON_ENTRADA, Estado, Modulo, estado_de
from elecgestio_api.services import Ctx

R_MESA = "mesa"
ACCION = "AVANCOS"
FILTROS_ESTAT = ("totes", "obertes", "tancades")


def convocatoria_vigente(ctx: Ctx) -> Convocatoria:
    conv = ctx.db.scalar(select(Convocatoria).where(Convocatoria.vigente.is_(True)))
    if conv is None:
        raise NotFound("No hi ha cap convocatòria vigent.")
    return conv


def _hora(t) -> str | None:
    return t.strftime("%H:%M") if t else None


def convocatoria_dict(conv: Convocatoria) -> dict:
    """The vigent convocatòria as gestió sees it: both modules, each with its own state."""
    estat = estado_de(conv, Modulo.PARTICIPACIO)
    estat_esc = estado_de(conv, Modulo.ESCRUTINI)
    return {
        "id": conv.id,
        "codigo": conv.codigo,
        "nombre": conv.nombre,
        "fecha": conv.fecha.isoformat(),
        "num_avances": conv.num_avances,
        "hores_avancos": [_hora(conv.hora_avance1), _hora(conv.hora_avance2)]
        + ([_hora(conv.hora_avance3)] if conv.num_avances == 3 else []),
        "estado_participacio": conv.estado_participacio,
        "estado_escrutini": conv.estado_escrutini,
        "entrada_participacio": estat in ESTADOS_CON_ENTRADA,
        "dades_de_prova": estat == Estado.PROVES,
        "entrada_escrutini": estat_esc in ESTADOS_CON_ENTRADA,
        "dades_de_prova_escrutini": estat_esc == Estado.PROVES,
    }


def mesa_dict(m: Mesa, colegio: str | None = None) -> dict:
    return {
        "id": m.id,
        "distrito": m.distrito,
        "seccion": m.seccion,
        "letra": m.letra,
        "colegio": colegio,
        "censo": m.censo,
        "abierta": bool(m.abierta),
        "avance1": m.avance1,
        "avance2": m.avance2,
        "avance3": m.avance3,
        # read only, from the scrutiny module: final turnout and state of the mesa
        "escrutada": bool(m.comunicada),
        "total_votantes": m.total_votantes,
        "version": m.version,
    }


def _nom_colegio(ctx: Ctx, m: Mesa) -> str | None:
    c = ctx.db.get(Colegio, m.colegio_id) if m.colegio_id is not None else None
    return c.nombre if c else None


def _mesa(ctx: Ctx, m: Mesa) -> dict:
    return mesa_dict(m, _nom_colegio(ctx, m))


def _resum(meses: list[Mesa], num_avances: int) -> dict:
    total = len(meses)
    out = {"meses": total, "obertes": sum(1 for m in meses if m.abierta), "avancos": []}
    for n in range(1, num_avances + 1):
        informades = [m for m in meses if getattr(m, f"avance{n}") > 0]
        out["avancos"].append(
            {
                "avanc": n,
                "meses_informades": len(informades),
                "pct_meses": round(100 * len(informades) / total, 1) if total else 0.0,
                "votants": sum(getattr(m, f"avance{n}") for m in informades),
                "cens_informades": sum(m.censo for m in informades),
            }
        )
    return out


def listar(
    ctx: Ctx, *, estat: str = "totes", districte: int | None = None, seccio: int | None = None
) -> dict:
    """Grid of the participació module: filters «tancades / obertes / totes», district, section.

    The summary (`resum`) always counts every mesa of the convocatòria, whatever the filter.
    """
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
        if (estat == "totes" or (estat == "obertes") == bool(m.abierta))
        and (districte is None or m.distrito == districte)
        and (seccio is None or m.seccion == seccio)
    ]
    colegios = dict(
        ctx.db.execute(select(Colegio.id, Colegio.nombre).where(Colegio.convocatoria_id == conv.id)).all()
    )
    return {
        "convocatoria": convocatoria_dict(conv),
        "meses": [mesa_dict(m, colegios.get(m.colegio_id)) for m in filtradas],
        "resum": _resum(todas, conv.num_avances),
    }


def mesa_vigente(ctx: Ctx, conv: Convocatoria, mesa_id: int, *, lock: bool = False) -> Mesa:
    stmt = select(Mesa).where(Mesa.id == mesa_id, Mesa.convocatoria_id == conv.id)
    if lock:
        stmt = stmt.with_for_update()
    mesa = ctx.db.scalar(stmt)
    if mesa is None:  # also a mesa of another convocatòria: never reachable from /gestio (IDOR)
        raise NotFound("Mesa no trobada a la convocatòria vigent.")
    return mesa


def obtener(ctx: Ctx, mesa_id: int) -> dict:
    conv = convocatoria_vigente(ctx)
    return _mesa(ctx, mesa_vigente(ctx, conv, mesa_id))


def guardar(
    ctx: Ctx,
    mesa_id: int,
    *,
    version: int,
    abierta: bool | None = None,
    avanc1: int | None = None,
    avanc2: int | None = None,
    avanc3: int | None = None,
) -> dict:
    """Save the participació data of one mesa (one grid row). Fields left as None do not change."""
    conv = convocatoria_vigente(ctx)
    estat = estado_de(conv, Modulo.PARTICIPACIO)
    if estat not in ESTADOS_CON_ENTRADA:
        raise Conflict(
            f"El mòdul de participació està en {estat.value}: no s'hi poden introduir dades.",
            detail={"codi": "MODUL_NO_OBERT", "modul": Modulo.PARTICIPACIO.value, "estat": estat.value},
        )
    mesa = mesa_vigente(ctx, conv, mesa_id, lock=True)
    if mesa.version != version:
        raise Conflict(
            "Una altra persona ha modificat aquesta mesa. Recarrega-la abans de desar.",
            detail={"codi": "VERSIO_OBSOLETA", "mesa": _mesa(ctx, mesa)},
        )

    nuevos = reglas.validar(
        mesa.censo,
        conv.num_avances,
        mesa.avance1 if avanc1 is None else avanc1,
        mesa.avance2 if avanc2 is None else avanc2,
        mesa.avance3 if avanc3 is None else avanc3,
    )
    antes = _mesa(ctx, mesa)
    mesa.abierta = mesa.abierta if abierta is None else abierta
    mesa.avance1, mesa.avance2, mesa.avance3 = nuevos.avanc1, nuevos.avanc2, nuevos.avanc3
    despues = {
        **antes,
        "abierta": bool(mesa.abierta),
        **{f"avance{i}": getattr(nuevos, f"avanc{i}") for i in (1, 2, 3)},
    }
    cambios = [k for k in ("abierta", "avance1", "avance2", "avance3") if antes[k] != despues[k]]
    if not cambios:
        return antes  # nothing to save: no new version, no audit row

    ctx.db.flush()  # the ORM bumps `version` (optimistic lock)
    ctx.audit(
        ACCION,
        R_MESA,
        id_recurso=str(mesa.id),
        convocatoria_id=conv.id,
        valor_anterior={k: antes[k] for k in cambios},
        valor_nuevo={k: despues[k] for k in cambios},
    )
    cache.invalidate_public(conv.id)
    return _mesa(ctx, mesa)
