# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/gestio: participació module of the vigent convocatòria.

Gestió or administrator. Always the vigent convocatòria: a mesa of another one is not found (404).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from elecgestio_api.audit import Auditor
from elecgestio_api.auth.deps import get_auditor, require_gestio
from elecgestio_api.auth.session import SessionUser
from elecgestio_api.consultes import consulta
from elecgestio_api.db.session import get_session
from elecgestio_api.services import Ctx
from elecgestio_api.services import participacio as svc

router = APIRouter(
    prefix="/api/v1/gestio", tags=["gestió: participació"], dependencies=[Depends(require_gestio)]
)

MAX_VOTANTS = 100_000


def gestio_ctx(
    user: SessionUser = Depends(require_gestio),
    db: Session = Depends(get_session),
    auditor: Auditor = Depends(get_auditor),
) -> Ctx:
    return Ctx(db=db, usuario=user.username, auditor=auditor, nom=user.display_name)


class ConvocatoriaGestio(BaseModel):
    id: int
    codigo: str
    nombre: str
    fecha: str
    num_avances: int
    hores_avancos: list[str | None]
    estado_participacio: str
    estado_escrutini: str
    entrada_participacio: bool
    dades_de_prova: bool
    entrada_escrutini: bool
    dades_de_prova_escrutini: bool


class MesaParticipacio(BaseModel):
    id: int
    distrito: int
    seccion: int
    letra: str
    colegio: str | None = None  # polling station
    censo: int
    abierta: bool
    avance1: int
    avance2: int
    avance3: int
    escrutada: bool = False  # read only, from the scrutiny module
    total_votantes: int | None = None  # read only: «Total votants» of the acta
    version: int


class ResumAvanc(BaseModel):
    avanc: int
    meses_informades: int
    pct_meses: float
    votants: int
    cens_informades: int


class Resum(BaseModel):
    meses: int
    obertes: int
    avancos: list[ResumAvanc]


class LlistaParticipacio(BaseModel):
    convocatoria: ConvocatoriaGestio
    meses: list[MesaParticipacio]
    resum: Resum


class AvancosIn(BaseModel):
    """One grid row. Fields left out (or null) do not change. `version` is mandatory."""

    version: int = Field(ge=0)
    oberta: bool | None = None
    avanc1: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)
    avanc2: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)
    avanc3: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)


@router.get("/convocatoria", response_model=ConvocatoriaGestio, dependencies=[consulta("convocatoria")])
def convocatoria_vigent(ctx: Ctx = Depends(gestio_ctx)):
    return svc.convocatoria_dict(svc.convocatoria_vigente(ctx))


@router.get("/meses", response_model=LlistaParticipacio, dependencies=[consulta("llista_meses")])
def llista_meses(
    ctx: Ctx = Depends(gestio_ctx),
    estat: str = Query(default="totes", pattern="^(totes|obertes|tancades)$"),
    districte: int | None = Query(default=None, ge=0, le=99),
    seccio: int | None = Query(default=None, ge=0, le=999),
):
    return svc.listar(ctx, estat=estat, districte=districte, seccio=seccio)


@router.get("/meses/{mesa_id}", response_model=MesaParticipacio, dependencies=[consulta("mesa", "mesa_id")])
def detall_mesa(mesa_id: int, ctx: Ctx = Depends(gestio_ctx)):
    return svc.obtener(ctx, mesa_id)


@router.patch("/meses/{mesa_id}/avancos", response_model=MesaParticipacio)
def desa_avancos(mesa_id: int, body: AvancosIn, ctx: Ctx = Depends(gestio_ctx)):
    mesa = svc.guardar(
        ctx,
        mesa_id,
        version=body.version,
        abierta=body.oberta,
        avanc1=body.avanc1,
        avanc2=body.avanc2,
        avanc3=body.avanc3,
    )
    ctx.db.commit()
    return mesa
