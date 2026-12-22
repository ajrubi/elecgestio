# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Administració · Partits equivalents: relate options of the catalogue
that are the same political party with different siglas, so the public comparison of votes can match
them. It is an administration screen (administrators only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.consultes import consulta
from elecgestio_api.services import Ctx
from elecgestio_api.services import equivalencies as svc

from .deps_admin import admin_ctx

router = APIRouter(
    prefix="/api/v1/admin/partits-equivalents",
    tags=["administració: partits equivalents"],
    dependencies=[Depends(require_admin)],
)


class RelacionaIn(BaseModel):
    opcions: list[int] = Field(min_length=2, max_length=20)


@router.get("", dependencies=[consulta("partits_equivalents")])
def llista(ctx: Ctx = Depends(admin_ctx)) -> list[dict]:
    """Groups of equivalent parties."""
    return svc.llista(ctx.db)


@router.get("/parelles", dependencies=[consulta("partits_sense_parella")])
def parelles(
    convocatoria: int | None = None, referencia: int | None = None, ctx: Ctx = Depends(admin_ctx)
) -> dict:
    """Candidatures without partner between a convocatòria and another of the same type, with suggestions."""
    return svc.parelles(ctx.db, convocatoria, referencia)


@router.get("/opcions", dependencies=[consulta("cataleg")])
def cerca(q: str = Query("", max_length=80), ctx: Ctx = Depends(admin_ctx)) -> list[dict]:
    """Search the catalogue by siglas or name."""
    return svc.cerca(ctx.db, q)


@router.post("", status_code=status.HTTP_201_CREATED)
def relaciona(body: RelacionaIn, ctx: Ctx = Depends(admin_ctx)) -> dict:
    r = svc.relaciona(ctx, body.opcions)
    ctx.db.commit()
    return r


@router.delete("/opcions/{opcion_id}")
def treu(opcion_id: int, ctx: Ctx = Depends(admin_ctx)) -> dict | None:
    r = svc.treu(ctx, opcion_id)
    ctx.db.commit()
    return r


@router.delete("/{grup_id}", status_code=status.HTTP_204_NO_CONTENT)
def desfes(grup_id: int, ctx: Ctx = Depends(admin_ctx)) -> None:
    svc.desfes(ctx, grup_id)
    ctx.db.commit()
