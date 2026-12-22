# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Col·legis of a convocatoria: created from its census at step 3, editable afterwards."""

from __future__ import annotations

from sqlalchemy import func, select

from elecgestio_api import audit, cache
from elecgestio_api.db.models import Colegio, Mesa
from elecgestio_api.domain.errors import Conflict, InvalidData, NotFound
from elecgestio_api.domain.estados import tancada as _tancada
from elecgestio_api.services import Ctx
from elecgestio_api.services.convocatorias import get_conv

R_COLEGIO = "colegio"


def _dict(c: Colegio) -> dict:
    return {"nombre": c.nombre, "direccion": c.direccion, "url_mapa": c.url_mapa}


def listar(ctx: Ctx, conv_id: int) -> list[dict]:
    get_conv(ctx, conv_id)
    rows = ctx.db.execute(
        select(Colegio, func.count(Mesa.id), func.coalesce(func.sum(Mesa.censo), 0))
        .outerjoin(Mesa, Mesa.colegio_id == Colegio.id)
        .where(Colegio.convocatoria_id == conv_id)
        .group_by(Colegio.id)
        .order_by(Colegio.nombre)
    ).all()
    return [{"id": c.id, **_dict(c), "meses": n, "cens": int(cens)} for c, n, cens in rows]


def _url(valor: str | None) -> str | None:
    url = (valor or "").strip() or None
    if url and (not url.startswith("https://") or len(url) > 2000):
        raise InvalidData("L'enllaç del mapa ha de començar per https:// (màxim 2.000 caràcters).")
    return url


def modificar(ctx: Ctx, conv_id: int, colegio_id: int, cambios: dict) -> Colegio:
    conv = get_conv(ctx, conv_id)
    if _tancada(conv):
        raise Conflict("La convocatòria està tancada: els col·legis només es poden consultar.")
    c = ctx.db.get(Colegio, colegio_id)
    if c is None or c.convocatoria_id != conv_id:
        raise NotFound("Col·legi no trobat en aquesta convocatòria.")
    antes = _dict(c)
    nombre, direccion, url = c.nombre, c.direccion, c.url_mapa
    if "nombre" in cambios:
        nombre = (cambios["nombre"] or "").strip()
        if not nombre or len(nombre) > 255:
            raise InvalidData("El nom és obligatori (màxim 255 caràcters).")
    if "direccion" in cambios:
        direccion = (cambios["direccion"] or "").strip()[:255] or None
    if "url_mapa" in cambios:
        url = _url(cambios["url_mapa"])
    dup = ctx.db.scalar(
        select(Colegio.id).where(
            Colegio.convocatoria_id == conv_id,
            Colegio.id != c.id,
            Colegio.nombre == nombre,
            Colegio.direccion == direccion if direccion is not None else Colegio.direccion.is_(None),
        )
    )
    if dup:
        raise Conflict("Ja hi ha un col·legi amb aquest nom i aquesta adreça en la convocatòria.")
    c.nombre, c.direccion, c.url_mapa = nombre, direccion, url
    ctx.db.flush()
    despues = _dict(c)
    if despues != antes:
        ctx.audit(
            audit.UPDATE,
            R_COLEGIO,
            id_recurso=str(c.id),
            convocatoria_id=conv_id,
            valor_anterior={k: v for k, v in antes.items() if despues[k] != v},
            valor_nuevo={k: despues[k] for k in despues if despues[k] != antes[k]},
        )
        cache.invalidate_public(conv_id)
    return c
