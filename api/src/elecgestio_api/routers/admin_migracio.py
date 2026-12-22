# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/admin/migracio: migration of the Oracle data from CSV exports, step by step."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.consultes import consulta
from elecgestio_api.services import Ctx
from elecgestio_api.services import migracio as svc

from .deps_admin import admin_ctx

router = APIRouter(prefix="/api/v1/admin", tags=["admin: migració"], dependencies=[Depends(require_admin)])


class PasIn(BaseModel):
    """Text of the step's CSV file (the SPA reads the file and sends its text)."""

    contingut: str | None = Field(default=None, max_length=svc.MAX_BYTES)


@router.get("/migracio", dependencies=[consulta("migracio")])
def estat_migracio(ctx: Ctx = Depends(admin_ctx)) -> dict:
    return svc.estat(ctx)


@router.post("/migracio/{pas}")
def migra_pas(pas: str, body: PasIn, ctx: Ctx = Depends(admin_ctx), aplicar: bool = False) -> dict:
    """Validate the next step's file; with ``aplicar=true`` load it in one transaction."""
    resum = svc.migrar_pas(ctx, pas, body.contingut, aplicar=aplicar)
    if resum["aplicat"]:
        ctx.db.commit()
    return resum


@router.post("/migracio/{pas}/desfer")
def desfer_pas(pas: str, ctx: Ctx = Depends(admin_ctx)) -> dict:
    """Undo the last applied step."""
    out = svc.desfer_pas(ctx, pas)
    ctx.db.commit()
    return out
