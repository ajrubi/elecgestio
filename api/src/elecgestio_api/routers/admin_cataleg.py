# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/admin: catalogue of parties (opcions). The col·legis belong to each convocatoria."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.consultes import consulta
from elecgestio_api.services import Ctx
from elecgestio_api.services import catalogo as svc
from elecgestio_api.services.csvio import MAX_BYTES

from .deps_admin import admin_ctx

router = APIRouter(prefix="/api/v1/admin", tags=["admin: catàleg"], dependencies=[Depends(require_admin)])


# ------------------------------------------------------------------ schemas
class OpcionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    clase: str
    nombre: str
    siglas: str
    color: str
    principal: bool
    activa: bool
    entel: int


class OpcionIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=255)
    siglas: str = Field(min_length=1, max_length=60)
    color: str = Field(min_length=3, max_length=7)
    principal: bool = False
    clase: str = Field(default="P", pattern="^[PN]$")
    confirmar_duplicat: bool = False


class OpcionPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    siglas: str | None = Field(default=None, min_length=1, max_length=60)
    color: str | None = Field(default=None, min_length=3, max_length=7)
    principal: bool | None = None
    clase: str | None = Field(default=None, pattern="^[PN]$")
    activa: bool | None = None


class SimilarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    siglas: str
    nombre: str
    activa: bool


class ImportacioIn(BaseModel):
    """CSV file content (the SPA reads the file and sends its text)."""

    contingut: str = Field(min_length=1, max_length=MAX_BYTES)


# ------------------------------------------------------------------ opcions
@router.get("/opcions", response_model=list[OpcionOut], dependencies=[consulta("cataleg")])
def llista_opcions(
    ctx: Ctx = Depends(admin_ctx),
    activa: bool | None = None,
    q: str | None = Query(default=None, max_length=100),
):
    return svc.listar_opciones(ctx, activa, q)


@router.get("/opcions/semblants", response_model=list[SimilarOut], dependencies=[consulta("cataleg")])
def opcions_semblants(
    ctx: Ctx = Depends(admin_ctx),
    siglas: str = Query("", max_length=60),
    nombre: str = Query("", max_length=255),
):
    return svc.similares(ctx, siglas, nombre)


@router.post("/opcions", response_model=OpcionOut, status_code=status.HTTP_201_CREATED)
def crea_opcio(body: OpcionIn, ctx: Ctx = Depends(admin_ctx)):
    o = svc.crear_opcion(ctx, **body.model_dump())
    ctx.db.commit()
    return o


@router.patch("/opcions/{opcion_id}", response_model=OpcionOut)
def modifica_opcio(opcion_id: int, body: OpcionPatch, ctx: Ctx = Depends(admin_ctx)):
    o = svc.modificar_opcion(ctx, opcion_id, body.model_dump(exclude_unset=True))
    ctx.db.commit()
    return o


# ------------------------------------------------------------------ col·legis
