# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/gestio: escrutini module of the vigent convocatòria.

Gestió or administrator. Always the vigent convocatòria: a mesa of another one is not found (404).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator

from elecgestio_api.auth.deps import require_gestio
from elecgestio_api.consultes import consulta
from elecgestio_api.services import Ctx
from elecgestio_api.services import escrutini as svc

from .gestio_participacio import MAX_VOTANTS, ConvocatoriaGestio, gestio_ctx

router = APIRouter(
    prefix="/api/v1/gestio", tags=["gestió: escrutini"], dependencies=[Depends(require_gestio)]
)


class PartitMesa(BaseModel):
    opcion_id: int
    entel: int
    siglas: str
    nombre: str
    color: str
    vots: int


class Reserva(BaseModel):
    """Who has the mesa open in the escrutini. `meva`: it is the current user."""

    nom: str
    des_de: str
    meva: bool


class ReservaIn(BaseModel):
    prendre: bool = False  # take it over from another operator (with confirmation on screen)


class FilaEscrutini(BaseModel):
    id: int
    distrito: int
    seccion: int
    letra: str
    censo: int
    avance1: int = 0
    avance2: int = 0
    avance3: int = 0
    hora_avance1: str | None = None
    hora_avance2: str | None = None
    hora_avance3: str | None = None
    blancos: int
    nulos: int
    total_votantes: int | None
    total_votos: int
    comunicada: bool
    hora_comunicada: str | None
    version: int
    reserva: Reserva | None = None


class MesaEscrutini(FilaEscrutini):
    partits: list[PartitMesa]


class ResumEscrutini(BaseModel):
    meses: int
    escrutades: int
    pct_meses: float
    cens_total: int
    cens_escrutat: int
    pct_cens: float
    vots_escrutats: int


class LlistaEscrutini(BaseModel):
    convocatoria: ConvocatoriaGestio
    meses: list[FilaEscrutini]
    resum: ResumEscrutini


class VotPartit(BaseModel):
    opcio_id: int
    vots: int = Field(ge=0, le=MAX_VOTANTS)


class VotsIn(BaseModel):
    """Scrutiny of one mesa. Fields left out (or null) do not change. `version` is mandatory."""

    version: int = Field(ge=0)
    vots: list[VotPartit] | None = Field(default=None, max_length=200)
    blancs: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)
    nuls: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)
    total_votants: int | None = Field(default=None, ge=0, le=MAX_VOTANTS)

    @field_validator("vots")
    @classmethod
    def sense_repetits(cls, v: list[VotPartit] | None) -> list[VotPartit] | None:
        if v is not None and len({p.opcio_id for p in v}) != len(v):
            raise ValueError("Hi ha partits repetits.")
        return v

    def votos(self) -> dict[int, int] | None:
        return None if self.vots is None else {p.opcio_id: p.vots for p in self.vots}


class CorreccioIn(BaseModel):
    version: int = Field(ge=0)
    motiu: str = Field(min_length=1, max_length=500)


@router.get("/escrutini/meses", response_model=LlistaEscrutini, dependencies=[consulta("llista_meses")])
def llista_escrutini(
    ctx: Ctx = Depends(gestio_ctx),
    estat: str = Query(default="totes", pattern="^(totes|pendents|fetes)$"),
    districte: int | None = Query(default=None, ge=0, le=99),
    seccio: int | None = Query(default=None, ge=0, le=999),
):
    return svc.listar(ctx, estat=estat, districte=districte, seccio=seccio)


@router.get("/escrutini/regidors", dependencies=[consulta("regidors")])
def regidors_escrutini(ctx: Ctx = Depends(gestio_ctx)) -> dict:
    """Seats of the council (D'Hondt) with the mesas scrutinised so far."""
    return svc.regidors(ctx)


@router.get(
    "/meses/{mesa_id}/escrutini", response_model=MesaEscrutini, dependencies=[consulta("mesa", "mesa_id")]
)
def detall_escrutini(mesa_id: int, ctx: Ctx = Depends(gestio_ctx)):
    return svc.obtener(ctx, mesa_id)


@router.put("/meses/{mesa_id}/vots", response_model=MesaEscrutini)
def desa_vots(mesa_id: int, body: VotsIn, ctx: Ctx = Depends(gestio_ctx)):
    mesa = svc.guardar(
        ctx,
        mesa_id,
        version=body.version,
        votos=body.votos(),
        blancos=body.blancs,
        nulos=body.nuls,
        votantes=body.total_votants,
    )
    ctx.db.commit()
    return mesa


@router.post("/meses/{mesa_id}/escrutini", response_model=MesaEscrutini)
def escruta(mesa_id: int, body: VotsIn, ctx: Ctx = Depends(gestio_ctx)):
    mesa = svc.escrutar(
        ctx,
        mesa_id,
        version=body.version,
        votos=body.votos(),
        blancos=body.blancs,
        nulos=body.nuls,
        votantes=body.total_votants,
    )
    ctx.db.commit()
    return mesa


@router.delete("/meses/{mesa_id}/escrutini", response_model=MesaEscrutini)
def desmarca(mesa_id: int, body: CorreccioIn, ctx: Ctx = Depends(gestio_ctx)):
    """Correction: un-mark a scrutinised mesa, with a reason, so that it can be edited."""
    mesa = svc.desmarcar(ctx, mesa_id, version=body.version, motivo=body.motiu)
    ctx.db.commit()
    return mesa


@router.post("/meses/{mesa_id}/reserva", response_model=Reserva)
def reserva(mesa_id: int, body: ReservaIn | None = None, ctx: Ctx = Depends(gestio_ctx)):
    """Reserve or renew a pending mesa for the current user. 409 MESA_RESERVADA if it is taken."""
    r = svc.reservar(ctx, mesa_id, prendre=bool(body and body.prendre))
    ctx.db.commit()
    return r


@router.delete("/meses/{mesa_id}/reserva", status_code=204)
def allibera(mesa_id: int, ctx: Ctx = Depends(gestio_ctx)):
    """Release the current user's reservation of the mesa (on changing mesa or closing the screen)."""
    svc.alliberar(ctx, mesa_id)
    ctx.db.commit()
