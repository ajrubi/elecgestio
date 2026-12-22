# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Seats of the municipal council during the scrutiny.

Only convocatòries of a type with seats (``con_regidores``) and a number of seats. The D'Hondt is
always done over the whole municipality (districts and sections are not constituencies) and with the
mesas scrutinised so far: it is provisional until the last one. Shared by gestió and the public area.
"""

from __future__ import annotations

from sqlalchemy import select, update

from elecgestio_api.db.models import Convocatoria, ConvocatoriaOpcion, Opcion, TipoConvocatoria
from elecgestio_api.domain import calculs
from elecgestio_api.domain.estados import Estado
from elecgestio_api.domain.regidors import LLINDAR_PCT, reparteix


def te_regidors(db, conv: Convocatoria) -> bool:
    tipo = db.get(TipoConvocatoria, conv.tipo_id)
    return bool(tipo and tipo.con_regidores and conv.num_regidores)


def consistori(db, conv: Convocatoria, meses: list[calculs.MesaCalc], partits: list[dict]) -> dict | None:
    """The allocation with the scrutinised mesas, or None if the convocatòria elects no council."""
    if not te_regidors(db, conv):
        return None
    ind = calculs.escrutini(meses)
    res = calculs.resultats(meses, partits)
    r = reparteix({p["opcion_id"]: p["vots"] for p in res}, ind["vots_valids"], conv.num_regidores)
    per_id = {p["opcion_id"]: p for p in res}

    def nom(oid):
        return per_id[oid]["siglas"]

    files = [
        {
            "opcion_id": p["opcion_id"],
            "siglas": p["siglas"],
            "nombre": p["nombre"],
            "color": p["color"],
            "vots": p["vots"],
            "pct_valids": p["pct_valids"],
            "regidors": r.regidors.get(p["opcion_id"], 0),
            "supera_llindar": p["opcion_id"] in r.elegibles,
            "sorteig": bool(r.sorteig and p["opcion_id"] in r.sorteig["opcions"]),
        }
        for p in res
        if p["vots"] > 0
    ]
    files.sort(key=lambda f: (-f["regidors"], -f["vots"], f["siglas"]))
    return {
        "total": r.total,
        "majoria": r.majoria,
        "assignats": r.assignats,
        "llindar_pct": LLINDAR_PCT,
        "llindar_vots": r.llindar_vots if ind["vots_valids"] else None,
        "vots_valids": ind["vots_valids"],
        "meses": ind["meses"],
        "meses_escrutades": ind["meses_escrutades"],
        "pct_escrutat": ind["pct_escrutat_meses"],
        "provisional": ind["meses_escrutades"] < ind["meses"],
        "partits": files,
        "sorteig": {
            "regidors": r.sorteig["regidors"],
            "partits": [nom(o) for o in r.sorteig["opcions"]],
        }
        if r.sorteig
        else None,
        "darrer": {
            "siglas": nom(r.darrer["opcio"]),
            "regidor": r.darrer["regidor"],
            "quocient": r.darrer["quocient"],
        }
        if r.darrer
        else None,
        "seguent": {
            "siglas": nom(r.seguent["opcio"]),
            "quocient": r.seguent["quocient"],
            "vots_falten": r.seguent["vots_falten"],
        }
        if r.seguent
        else None,
    }


# --------------------------------------------------------------------------- desats (migració 0011)
REGIDORS_DESATS = "REGIDORS_DESATS"


def _desats(db, conv_id: int) -> dict[str, int | None]:
    rows = db.execute(
        select(Opcion.siglas, ConvocatoriaOpcion.regidores)
        .join(Opcion, Opcion.id == ConvocatoriaOpcion.opcion_id)
        .where(ConvocatoriaOpcion.convocatoria_id == conv_id)
        .order_by(ConvocatoriaOpcion.orden)
    ).all()
    return {s: r for s, r in rows}


def desa(ctx, conv: Convocatoria) -> None:
    """Keep ``convocatoria_opcion.regidores`` in step with the scrutiny state (open data, od_resultados).

    Scrutiny TANCADA and a convocatòria with seats: the D'Hondt of all the mesas is stored (0 for the
    parties without seats). Any other state: the stored seats are removed (NULL), because they could
    change. A closed convocatòria without seats (other types) keeps what it has (the migrated values).
    Called after every change of the scrutiny state; it audits only when something changes.
    """
    from elecgestio_api.services import publico  # publico imports this module

    db = ctx.db
    tancada = conv.estado_escrutini == Estado.TANCADA.value
    if tancada and not te_regidors(db, conv):
        return
    antes = _desats(db, conv.id)
    if tancada:
        cons = consistori(db, conv, publico._meses(db, conv.id), publico._partits(db, conv.id))
        per_id = {p["opcion_id"]: p["regidors"] for p in (cons or {}).get("partits", [])}
        for oid in db.scalars(
            select(ConvocatoriaOpcion.opcion_id).where(ConvocatoriaOpcion.convocatoria_id == conv.id)
        ):
            db.execute(
                update(ConvocatoriaOpcion)
                .where(ConvocatoriaOpcion.convocatoria_id == conv.id, ConvocatoriaOpcion.opcion_id == oid)
                .values(regidores=per_id.get(oid, 0))
            )
    else:
        db.execute(
            update(ConvocatoriaOpcion)
            .where(ConvocatoriaOpcion.convocatoria_id == conv.id)
            .values(regidores=None)
        )
    db.flush()
    despues = _desats(db, conv.id)
    if despues != antes:
        ctx.audit(
            REGIDORS_DESATS,
            "convocatoria",
            id_recurso=str(conv.id),
            convocatoria_id=conv.id,
            valor_anterior={"regidors": {k: v for k, v in antes.items() if v is not None} or None},
            valor_nuevo={"regidors": {k: v for k, v in despues.items() if v is not None} or None},
            motivo="Escrutini tancat: repartiment final"
            if tancada
            else "Escrutini reobert: regidors pendents",
        )
