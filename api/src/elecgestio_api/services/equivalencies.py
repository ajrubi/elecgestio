# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Partits equivalents.

The same political party can run with different siglas in each convocatòria (JUNTS in 2023, JxCAT in
2026). Administration relates options of the catalogue in groups of two or more; the public comparison of
votes then treats every option of a group as the same party. An option is in one group at
most; removing the last-but-one member undoes the group. No result is changed.
"""

from __future__ import annotations

import unicodedata

from sqlalchemy import delete, func, select

from elecgestio_api import cache
from elecgestio_api.db.models import Convocatoria, ConvocatoriaOpcion, Opcion, OpcionEquivalencia
from elecgestio_api.domain.errors import InvalidData, NotFound
from elecgestio_api.domain.normalizacion import parecido
from elecgestio_api.services import Ctx

R_EQUIVALENCIA = "opcion_equivalencia"
RELACIONA = "RELACIONA_PARTITS"
TREU = "TREU_PARTIT_EQUIVALENT"
DESFES = "DESFES_PARTITS_EQUIVALENTS"
MIN_SUGGERIMENT = 0.6


def clau_sigles(siglas: str) -> str:
    """Siglas normalised to match a party between convocatòries (case, accents, dots, dashes, spaces)."""
    s = unicodedata.normalize("NFKD", siglas or "")
    return "".join(ch for ch in s if ch.isalnum()).upper()


def grups(db) -> dict[int, int]:
    """opcion_id → grup_id of every related option."""
    return dict(db.execute(select(OpcionEquivalencia.opcion_id, OpcionEquivalencia.grup_id)).all())


def _anys(db, opcion_ids: list[int]) -> dict[int, list[int]]:
    """Years of the convocatòries where each option ran."""
    if not opcion_ids:
        return {}
    out: dict[int, set[int]] = {}
    rows = db.execute(
        select(ConvocatoriaOpcion.opcion_id, Convocatoria.fecha)
        .join(Convocatoria, Convocatoria.id == ConvocatoriaOpcion.convocatoria_id)
        .where(ConvocatoriaOpcion.opcion_id.in_(opcion_ids), Convocatoria.esborrada_en.is_(None))
    )
    for oid, fecha in rows:
        out.setdefault(oid, set()).add(fecha.year)
    return {k: sorted(v) for k, v in out.items()}


def _opcio_dict(o: Opcion, anys: dict[int, list[int]], grup: int | None = None) -> dict:
    return {
        "id": o.id,
        "siglas": o.siglas,
        "nombre": o.nombre,
        "color": o.color,
        "anys": anys.get(o.id, []),
        "grup_id": grup,
    }


def llista(db) -> list[dict]:
    """Groups of equivalent parties, each with its options (oldest convocatòria first)."""
    g = grups(db)
    if not g:
        return []
    opcions = {o.id: o for o in db.scalars(select(Opcion).where(Opcion.id.in_(g.keys())))}
    anys = _anys(db, list(g))
    per_grup: dict[int, list[dict]] = {}
    for oid, gid in g.items():
        if oid in opcions:
            per_grup.setdefault(gid, []).append(_opcio_dict(opcions[oid], anys, gid))
    out = []
    for gid, membres in per_grup.items():
        membres.sort(key=lambda m: (m["anys"][0] if m["anys"] else 9999, m["siglas"]))
        out.append({"grup_id": gid, "opcions": membres})
    out.sort(key=lambda x: x["opcions"][0]["siglas"].casefold())
    return out


def _grup(db, gid: int) -> dict:
    return next((x for x in llista(db) if x["grup_id"] == gid), {"grup_id": gid, "opcions": []})


def relaciona(ctx: Ctx, opcion_ids: list[int]) -> dict:
    """Relate two or more options. If some are already in groups, the groups are merged."""
    ids = sorted(set(opcion_ids))
    if len(ids) < 2:
        raise InvalidData("Tria almenys dues candidatures per relacionar-les.")
    trobades = set(ctx.db.scalars(select(Opcion.id).where(Opcion.id.in_(ids))))
    if falten := [i for i in ids if i not in trobades]:
        raise NotFound(f"No existeix l'opció {falten[0]}.")
    g = grups(ctx.db)
    grups_previs = {g[i] for i in ids if i in g}
    if len(grups_previs) == 1 and all(i in g for i in ids):
        return _grup(ctx.db, grups_previs.pop())  # already related: nothing to do
    gid = min(grups_previs) if grups_previs else ids[0]
    antes = [_grup(ctx.db, x) for x in sorted(grups_previs)]
    membres = set(ids) | {o for o, gg in g.items() if gg in grups_previs}
    for oid in membres:
        fila = ctx.db.get(OpcionEquivalencia, oid)
        if fila is None:
            ctx.db.add(OpcionEquivalencia(opcion_id=oid, grup_id=gid, creado_por=ctx.usuario))
        else:
            fila.grup_id = gid
    ctx.db.flush()
    despues = _grup(ctx.db, gid)
    ctx.audit(
        RELACIONA,
        R_EQUIVALENCIA,
        id_recurso=str(gid),
        valor_anterior={"grups": [[m["siglas"] for m in x["opcions"]] for x in antes]} if antes else None,
        valor_nuevo={"sigles": [m["siglas"] for m in despues["opcions"]], "opcions": sorted(membres)},
    )
    cache.invalidate_public()
    return despues


def treu(ctx: Ctx, opcion_id: int) -> dict | None:
    """Take one option out of its group; with one member left, the group is undone."""
    fila = ctx.db.get(OpcionEquivalencia, opcion_id)
    if fila is None:
        raise NotFound("Aquesta candidatura no està relacionada amb cap altra.")
    gid = fila.grup_id
    antes = _grup(ctx.db, gid)
    ctx.db.delete(fila)
    ctx.db.flush()
    resta = ctx.db.scalar(select(func.count()).where(OpcionEquivalencia.grup_id == gid))
    if resta < 2:
        ctx.db.execute(delete(OpcionEquivalencia).where(OpcionEquivalencia.grup_id == gid))
        ctx.db.flush()
    despues = _grup(ctx.db, gid)
    ctx.audit(
        TREU,
        R_EQUIVALENCIA,
        id_recurso=str(gid),
        valor_anterior={"sigles": [m["siglas"] for m in antes["opcions"]]},
        valor_nuevo={"sigles": [m["siglas"] for m in despues["opcions"]], "tret": opcion_id},
    )
    cache.invalidate_public()
    return despues if despues["opcions"] else None


def desfes(ctx: Ctx, grup_id: int) -> None:
    antes = _grup(ctx.db, grup_id)
    if not antes["opcions"]:
        raise NotFound("Aquest grup de partits ja no existeix.")
    ctx.db.execute(delete(OpcionEquivalencia).where(OpcionEquivalencia.grup_id == grup_id))
    ctx.db.flush()
    ctx.audit(
        DESFES,
        R_EQUIVALENCIA,
        id_recurso=str(grup_id),
        valor_anterior={"sigles": [m["siglas"] for m in antes["opcions"]]},
    )
    cache.invalidate_public()


def cerca(db, q: str, limit: int = 30) -> list[dict]:
    """Options of the catalogue whose siglas or name contain every word of q (accents ignored)."""
    paraules = [p for p in clau_text(q).split() if p]
    if not paraules:
        return []
    g = grups(db)
    trobades = [
        o
        for o in db.scalars(select(Opcion).where(Opcion.clase == "P").order_by(Opcion.siglas))
        if all(p in clau_text(f"{o.siglas} {o.nombre}") for p in paraules)
    ][:limit]
    anys = _anys(db, [o.id for o in trobades])
    return [_opcio_dict(o, anys, g.get(o.id)) for o in trobades]


def clau_text(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()


def _opcions_conv(db, conv_id: int) -> list[Opcion]:
    return list(
        db.scalars(
            select(Opcion)
            .join(ConvocatoriaOpcion, ConvocatoriaOpcion.opcion_id == Opcion.id)
            .where(ConvocatoriaOpcion.convocatoria_id == conv_id, Opcion.clase == "P")
            .order_by(ConvocatoriaOpcion.orden)
        )
    )


def _curta(c: Convocatoria) -> dict:
    return {
        "id": c.id,
        "codigo": c.codigo,
        "nombre": c.nombre,
        "fecha": c.fecha.isoformat(),
        "any": c.fecha.year,
    }


def parelles(db, conv_id: int | None = None, ref_id: int | None = None) -> dict:
    """Candidatures of a convocatòria and of another of the same type that do not match yet.

    ``noves``: run now and have no partner in the reference; ``absents``: ran in the reference and
    have none now. ``suggeriments``: likely pairs by siglas or name. By default, the vigent (or the
    most recent) convocatòria and the previous one of its type.
    """
    convs = list(
        db.scalars(
            select(Convocatoria)
            .where(Convocatoria.esborrada_en.is_(None))
            .order_by(Convocatoria.fecha.desc(), Convocatoria.id.desc())
        )
    )
    if conv_id is None:
        conv = next((c for c in convs if c.vigente), convs[0] if convs else None)
    else:
        conv = next((c for c in convs if c.id == conv_id), None)
    if conv is None:
        raise NotFound("Convocatòria no trobada.")
    mateix_tipus = [c for c in convs if c.tipo_id == conv.tipo_id and c.id != conv.id]
    if ref_id is None:
        ref = next(
            (c for c in mateix_tipus if c.fecha < conv.fecha), mateix_tipus[0] if mateix_tipus else None
        )
    else:
        ref = next((c for c in mateix_tipus if c.id == ref_id), None)
        if ref is None:
            raise NotFound("Convocatòria de referència no trobada.")
    ara = _opcions_conv(db, conv.id)
    abans = _opcions_conv(db, ref.id) if ref else []
    g = grups(db)
    anys = _anys(db, [o.id for o in ara + abans])

    def claus(o: Opcion) -> set[str]:
        k = {f"o{o.id}", f"s{clau_sigles(o.siglas)}"}
        if o.id in g:
            k.add(f"g{g[o.id]}")
        return k

    claus_abans = set().union(*(claus(o) for o in abans)) if abans else set()
    claus_ara = set().union(*(claus(o) for o in ara)) if ara else set()
    noves = [o for o in ara if ref and not (claus(o) & claus_abans)]
    absents = [o for o in abans if not (claus(o) & claus_ara)]
    sugg = []
    for n in noves:
        for a in absents:
            score = max(
                parecido(n.nombre, a.nombre),
                parecido(n.siglas, a.siglas),
                parecido(n.siglas, a.nombre),
                parecido(n.nombre, a.siglas),
            )
            if score >= MIN_SUGGERIMENT:
                sugg.append((score, n, a))
    sugg.sort(key=lambda x: -x[0])
    usades: set[int] = set()
    suggeriments = []
    for score, n, a in sugg:
        if n.id in usades or a.id in usades:
            continue
        usades |= {n.id, a.id}
        suggeriments.append(
            {
                "puntuacio": round(score, 2),
                "nova": _opcio_dict(n, anys, g.get(n.id)),
                "absent": _opcio_dict(a, anys, g.get(a.id)),
            }
        )
    return {
        "convocatoria": _curta(conv),
        "referencia": _curta(ref) if ref else None,
        "convocatories": [_curta(c) for c in convs],
        "referencies": [_curta(c) for c in mateix_tipus],
        "noves": [_opcio_dict(o, anys, g.get(o.id)) for o in noves],
        "absents": [_opcio_dict(o, anys, g.get(o.id)) for o in absents],
        "suggeriments": suggeriments,
    }
