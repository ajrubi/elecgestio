# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Initialisation processes INI-1..INI-5: dry run and execution.

Each run happens in the caller's single transaction: either everything is cleared or nothing.
Bulk updates bump ``mesa.version`` so an operator with an old copy of a mesa gets a conflict
instead of overwriting the cleared data.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update

from elecgestio_api import cache
from elecgestio_api.db.models import Mesa
from elecgestio_api.domain.errors import NotFound
from elecgestio_api.domain.estados import CAMPO_ESTADO, CAMPO_INI, Modulo, estados_de
from elecgestio_api.domain.inicializaciones import Proceso, comprobar, definicion
from elecgestio_api.services import Ctx, regidors
from elecgestio_api.services.convocatorias import R_CONV, contadores, get_conv, mesa_t, voto_t

ACCION = "INICIALITZAR"


def _proceso(valor: str) -> Proceso:
    try:
        return Proceso(valor.upper())
    except ValueError:
        raise NotFound("Procés d'inicialització desconegut (INI-1 a INI-5).") from None


def _comprobar_mesa(ctx: Ctx, conv_id: int, mesa_id: int | None) -> None:
    if mesa_id is None:
        return
    if ctx.db.scalar(select(Mesa.id).where(Mesa.id == mesa_id, Mesa.convocatoria_id == conv_id)) is None:
        raise NotFound("Mesa no trobada en aquesta convocatòria.")


def _afectados(defn, c: dict) -> dict:
    """The counters that this process must leave at 0."""
    keys = []
    if defn.escrutinio:
        keys += ["votos", "blancos", "nulos", "total_votos", "comunicadas"]
    if defn.avances:
        keys += ["avance1", "avance2", "avance3"]
    if defn.apertura:
        keys += ["abiertas"]
    return {k: c[k] for k in keys}


def resumen(
    ctx: Ctx, conv_id: int, proceso: str, mesa_id: int | None = None, modul: str | None = None
) -> dict:
    """Dry run: what would be cleared, without touching anything."""
    conv = get_conv(ctx, conv_id)
    p = _proceso(proceso)
    defn = definicion(p, modul)
    _comprobar_mesa(ctx, conv.id, mesa_id)
    c = contadores(ctx, conv.id, mesa_id if defn.una_mesa else None)
    return {
        "proces": p.value,
        "nom": defn.nombre,
        "moduls": sorted(m.value for m in defn.modulos),
        "estats": {m.value: e.value for m, e in estados_de(conv).items()},
        "codi_convocatoria": conv.codigo,
        "meses": c["mesas"],
        "meses_amb_dades": c["mesas_con_datos"],
        "suma_vots": c["votos"],
        "suma_avancos": c["avances"],
        "a_zero": _afectados(defn, c),
        "conserva": {
            "escrutini": not defn.escrutinio,
            "avancos": not defn.avances,
            "obertura": not defn.apertura,
        },
    }


def ejecutar(
    ctx: Ctx,
    conv_id: int,
    proceso: str,
    *,
    codigo_confirmacion: str | None,
    motivo: str | None = None,
    doble_confirmacion: bool = False,
    mesa_id: int | None = None,
    modul: str | None = None,
) -> dict:
    conv = get_conv(ctx, conv_id, lock=True)
    p = _proceso(proceso)
    defn = definicion(p, modul)
    permiso = comprobar(
        p,
        defn,
        estados_de(conv),
        codigo_convocatoria=conv.codigo,
        codigo_confirmacion=codigo_confirmacion,
        motivo=motivo,
        doble_confirmacion=doble_confirmacion,
        mesa_id=mesa_id,
    )
    _comprobar_mesa(ctx, conv.id, mesa_id)
    scope_mesa = mesa_id if defn.una_mesa else None
    antes = contadores(ctx, conv.id, scope_mesa)

    mcond = [mesa_t.c.convocatoria_id == conv.id]
    vcond = [voto_t.c.convocatoria_id == conv.id]
    if scope_mesa is not None:
        mcond.append(mesa_t.c.id == scope_mesa)
        vcond.append(voto_t.c.mesa_id == scope_mesa)

    valores: dict = {}
    if defn.escrutinio:
        ctx.db.execute(update(voto_t).where(*vcond).values(votos=0))
        valores |= {
            "blancos": 0,
            "nulos": 0,
            "total_votantes": None,
            "total_votos": 0,
            "comunicada": False,
            "hora_comunicada": None,
        }
    if defn.avances:
        valores |= {
            "avance1": 0,
            "avance2": 0,
            "avance3": 0,
            "hora_avance1": None,
            "hora_avance2": None,
            "hora_avance3": None,
        }
    if defn.apertura:
        valores |= {"abierta": False, "hora_constitucion": None}
    ctx.db.execute(update(mesa_t).where(*mcond).values(**valores, version=mesa_t.c.version + 1))

    estados_antes = {m.value: e.value for m, e in estados_de(conv).items()}
    if defn.total:
        ahora = datetime.now()
        for mod in defn.modulos:
            setattr(conv, CAMPO_INI[mod], ahora)
    for mod, est in permiso.estado_despues.items():
        setattr(conv, CAMPO_ESTADO[mod], est.value)
    ctx.db.flush()
    ctx.db.expire_all()
    if Modulo.ESCRUTINI in defn.modulos or Modulo.ESCRUTINI in permiso.estado_despues:
        regidors.desa(ctx, conv)  # The votes changed, the stored seats too

    despues = contadores(ctx, conv.id, scope_mesa)
    restos = {k: v for k, v in _afectados(defn, despues).items() if v}
    if restos:  # never expected: the transaction is not committed
        raise RuntimeError(f"Inicialització incompleta: {restos}")

    ctx.audit(
        ACCION,
        R_CONV,
        id_recurso=str(conv_id),
        convocatoria_id=conv_id,
        valor_anterior={
            "proces": p.value,
            "moduls": sorted(m.value for m in defn.modulos),
            "mesa_id": mesa_id,
            "estados": estados_antes,
            **_afectados(defn, antes),
            "meses_amb_dades": antes["mesas_con_datos"],
        },
        valor_nuevo={
            "proces": p.value,
            "moduls": sorted(m.value for m in defn.modulos),
            "mesa_id": mesa_id,
            "estados": {m.value: e.value for m, e in estados_de(conv).items()},
            **_afectados(defn, despues),
        },
        motivo=(motivo or "").strip()[:500] or None,
    )
    cache.invalidate_public(conv_id)
    return {
        "proces": p.value,
        "abans": _afectados(defn, antes),
        "despres": _afectados(defn, despues),
        "meses_afectades": antes["mesas"],
        "moduls": sorted(m.value for m in defn.modulos),
        "estats": {m.value: e.value for m, e in estados_de(conv).items()},
    }
