# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Catalogue maintenance: parties/options. The col·legis belong to each convocatoria."""

from __future__ import annotations

from sqlalchemy import exists, select

from elecgestio_api import audit
from elecgestio_api.db.models import ConvocatoriaOpcion, Opcion
from elecgestio_api.domain.colors import normalize_color
from elecgestio_api.domain.errors import ConfirmationRequired, Conflict, InvalidData, NotFound
from elecgestio_api.domain.normalizacion import UMBRAL_PARECIDO, parecido
from elecgestio_api.services import Ctx

R_OPCION = "opcion"


def _opcion_dict(o: Opcion) -> dict:
    return {
        "nombre": o.nombre,
        "siglas": o.siglas,
        "clase": o.clase,
        "color": o.color,
        "principal": o.principal,
        "activa": o.activa,
    }


# =================================================================== opcions (partits)
def listar_opciones(ctx: Ctx, activa: bool | None = None, q: str | None = None) -> list[Opcion]:
    stmt = select(Opcion).order_by(Opcion.activa.desc(), Opcion.siglas)
    if activa is not None:
        stmt = stmt.where(Opcion.activa.is_(activa))
    opciones = list(ctx.db.scalars(stmt))
    if q:
        opciones = [o for o in opciones if parecido(q, o.siglas) >= 0.6 or parecido(q, o.nombre) >= 0.6]
    return opciones


def similares(ctx: Ctx, siglas: str, nombre: str, excluir_id: int | None = None) -> list[Opcion]:
    """Existing options whose acronym or name look like the given ones."""
    out = []
    for o in ctx.db.scalars(select(Opcion)):
        if o.id == excluir_id:
            continue
        score = max(parecido(siglas, o.siglas), parecido(nombre, o.nombre), parecido(siglas, o.nombre))
        if score >= UMBRAL_PARECIDO:
            out.append(o)
    return out


def _texto(value: str | None, campo: str, max_len: int) -> str:
    text = (value or "").strip()
    if not text:
        raise InvalidData(f"El camp {campo} és obligatori.")
    if len(text) > max_len:
        raise InvalidData(f"El camp {campo} és massa llarg (màxim {max_len}).")
    return text


def crear_opcion(
    ctx: Ctx,
    *,
    nombre: str,
    siglas: str,
    color: str,
    principal: bool = False,
    clase: str = "P",
    confirmar_duplicat: bool = False,
) -> Opcion:
    nombre = _texto(nombre, "nom", 255)
    siglas = _texto(siglas, "sigles", 60)
    if clase not in ("P", "N"):
        raise InvalidData("La classe ha de ser P (partit) o N (candidatura/resposta).")
    color = normalize_color(color)
    parecidas = similares(ctx, siglas, nombre)
    if parecidas and not confirmar_duplicat:
        raise ConfirmationRequired(
            "Ja hi ha formacions amb sigles o nom semblants. Comprova que no sigui un duplicat.",
            detail={
                "confirmacio": "confirmar_duplicat",
                "semblants": [{"id": o.id, "siglas": o.siglas, "nombre": o.nombre} for o in parecidas],
            },
        )
    o = Opcion(
        nombre=nombre, siglas=siglas, color=color, principal=principal, clase=clase, activa=True, entel=0
    )
    _check_siglas(ctx, o)
    ctx.db.add(o)
    ctx.db.flush()
    ctx.audit(audit.CREATE, R_OPCION, id_recurso=str(o.id), valor_nuevo=_opcion_dict(o))
    return o


def modificar_opcion(ctx: Ctx, opcion_id: int, cambios: dict) -> Opcion:
    o = ctx.db.get(Opcion, opcion_id)
    if o is None:
        raise NotFound("Formació no trobada.")
    antes = _opcion_dict(o)
    if "nombre" in cambios:
        o.nombre = _texto(cambios["nombre"], "nom", 255)
    if "siglas" in cambios:
        o.siglas = _texto(cambios["siglas"], "sigles", 60)
    if "color" in cambios:
        o.color = normalize_color(cambios["color"])
    if "principal" in cambios:
        o.principal = bool(cambios["principal"])
    if "clase" in cambios:
        if cambios["clase"] not in ("P", "N"):
            raise InvalidData("La classe ha de ser P o N.")
        o.clase = cambios["clase"]
    if "activa" in cambios:
        # Never deleted (history and old convocatòries point to it): only deactivated.
        o.activa = bool(cambios["activa"])
    _flush_unique(ctx, o)
    despues = _opcion_dict(o)
    if despues != antes:
        ctx.audit(audit.UPDATE, R_OPCION, id_recurso=str(o.id), valor_anterior=antes, valor_nuevo=despues)
    return o


def opcion_en_uso(ctx: Ctx, opcion_id: int) -> bool:
    return bool(ctx.db.scalar(select(exists().where(ConvocatoriaOpcion.opcion_id == opcion_id))))


def _check_siglas(ctx: Ctx, o: Opcion) -> None:
    """UNIQUE(siglas) among active options, checked before flushing (clear 409 instead of a DB error)."""
    if not o.activa:
        return
    with ctx.db.no_autoflush:
        stmt = select(Opcion.id).where(Opcion.activa.is_(True), Opcion.siglas == o.siglas)
        if o.id is not None:
            stmt = stmt.where(Opcion.id != o.id)
        if ctx.db.scalar(stmt) is not None:
            raise Conflict("Ja hi ha una formació activa amb aquestes sigles.")


def _flush_unique(ctx: Ctx, obj: Opcion) -> None:
    _check_siglas(ctx, obj)
    ctx.db.flush()
