# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/admin/convocatories: creation wizard, states and initialisations."""

from __future__ import annotations

from datetime import date, datetime, time

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.consultes import consulta
from elecgestio_api.domain.entel import OpcionOrden
from elecgestio_api.services import Ctx
from elecgestio_api.services import cens as cens_svc
from elecgestio_api.services import colegis as colegis_svc
from elecgestio_api.services import convocatorias as svc
from elecgestio_api.services import inicializaciones as ini
from elecgestio_api.services import participacio_fitxer as part_svc

from .admin_cataleg import ImportacioIn
from .deps_admin import admin_ctx

router = APIRouter(
    prefix="/api/v1/admin",
    tags=["admin: convocatòries"],
    dependencies=[Depends(require_admin)],
)


# ------------------------------------------------------------------ schemas
class TipusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str
    clase_opcion: str
    con_regidores: bool
    permite_nuevas: bool


class ConvocatoriaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tipo_id: int
    codigo: str
    nombre: str
    fecha: date
    estado_participacio: str
    estado_escrutini: str
    vigente: bool
    num_avances: int
    hora_avance1: time | None
    hora_avance2: time | None
    hora_avance3: time | None
    num_regidores: int | None
    notas: str | None
    ini_participacio_ts: datetime | None = None
    ini_escrutini_ts: datetime | None = None


class PasOut(BaseModel):
    pas: int
    nom: str
    estat: str
    missatge: str


class ConvocatoriaDetall(ConvocatoriaOut):
    assistent: list[PasOut]


class ConvocatoriaIn(BaseModel):
    tipo_id: int
    codigo: str = Field(min_length=1, max_length=20)
    nombre: str = Field(min_length=1, max_length=255)
    fecha: date
    num_avances: int = Field(ge=2, le=3)
    hora_avance1: time | None = None
    hora_avance2: time | None = None
    hora_avance3: time | None = None
    num_regidores: int | None = None
    notas: str | None = Field(default=None, max_length=1000)
    confirmar_data_passada: bool = False


class ConvocatoriaPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    fecha: date | None = None
    num_avances: int | None = Field(default=None, ge=2, le=3)
    hora_avance1: time | None = None
    hora_avance2: time | None = None
    hora_avance3: time | None = None
    num_regidores: int | None = None
    notas: str | None = Field(default=None, max_length=1000)
    confirmar_data_passada: bool = False


class Confirmacio(BaseModel):
    confirmar: bool = False


class MesaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    distrito: int
    seccion: int
    letra: str
    colegio_id: int | None
    censo: int
    abierta: bool
    avance1: int
    avance2: int
    avance3: int
    blancos: int
    nulos: int
    total_votos: int
    comunicada: bool
    hora_comunicada: time | None
    version: int


class CensMesaIn(BaseModel):
    censo: int = Field(ge=0, le=100000)
    motivo: str = Field(min_length=1, max_length=500)


class OpcioConvIn(BaseModel):
    opcion_id: int
    orden: int = Field(ge=1, le=999)
    color: str | None = Field(default=None, min_length=3, max_length=7)


class LlistaPartitsIn(BaseModel):
    partits: list[OpcioConvIn] = Field(max_length=200)


class OpcioConvOut(BaseModel):
    opcion_id: int
    orden: int
    siglas: str
    nombre: str
    color: str | None
    color_cataleg: str
    color_efectiu: str
    principal: bool
    activa: bool


class EstatIn(BaseModel):
    modul: str = Field(pattern="^(participacio|escrutini)$")
    estat: str = Field(pattern="^(PREPARACIO|PROVES|OBERTA|TANCADA)$")
    motivo: str | None = Field(default=None, max_length=500)
    confirmar: bool = False
    # Any state, without the rules of the normal transitions (reason + confirmation)
    manual: bool = False


class EsborratIn(BaseModel):
    codi_confirmacio: str = Field(max_length=20)
    motivo: str | None = Field(default=None, max_length=500)


class ColegiOut(BaseModel):
    id: int
    nombre: str
    direccion: str | None
    url_mapa: str | None
    meses: int
    cens: int


class ColegiPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=255)
    direccion: str | None = Field(default=None, max_length=255)
    url_mapa: str | None = Field(default=None, max_length=2000)


class InicialitzacioIn(BaseModel):
    codi_confirmacio: str = Field(max_length=20)
    motivo: str | None = Field(default=None, max_length=500)
    doble_confirmacio: bool = False
    mesa_id: int | None = None
    modul: str | None = Field(default=None, pattern="^(participacio|escrutini|tots)$")


def _detall(ctx: Ctx, conv) -> dict:
    data = ConvocatoriaOut.model_validate(conv).model_dump()
    data["assistent"] = svc.asistente(ctx, conv.id)
    return data


# ------------------------------------------------------------------ consultes
@router.get("/tipus", response_model=list[TipusOut], dependencies=[consulta("cataleg")])
def llista_tipus(ctx: Ctx = Depends(admin_ctx)):
    return svc.listar_tipos(ctx)


@router.get(
    "/convocatories", response_model=list[ConvocatoriaOut], dependencies=[consulta("llista_convocatories")]
)
def llista_convocatories(ctx: Ctx = Depends(admin_ctx)):
    return svc.listar_convocatorias(ctx)


@router.get(
    "/convocatories/{conv_id}",
    response_model=ConvocatoriaDetall,
    dependencies=[consulta("convocatoria", "conv_id")],
)
def detall_convocatoria(conv_id: int, ctx: Ctx = Depends(admin_ctx)):
    return _detall(ctx, svc.get_conv(ctx, conv_id))


# ------------------------------------------------------------------ pas 1 · alta i canvis
@router.post("/convocatories", response_model=ConvocatoriaDetall, status_code=status.HTTP_201_CREATED)
def crea_convocatoria(body: ConvocatoriaIn, ctx: Ctx = Depends(admin_ctx)):
    conv = svc.crear(ctx, **body.model_dump())
    ctx.db.commit()
    return _detall(ctx, conv)


@router.patch("/convocatories/{conv_id}", response_model=ConvocatoriaDetall)
def modifica_convocatoria(conv_id: int, body: ConvocatoriaPatch, ctx: Ctx = Depends(admin_ctx)):
    cambios = body.model_dump(exclude_unset=True)
    confirmar = cambios.pop("confirmar_data_passada", False)
    conv = svc.modificar(ctx, conv_id, cambios, confirmar_data_passada=confirmar)
    ctx.db.commit()
    return _detall(ctx, conv)


# ------------------------------------------------------------------ pas 2 · vigent
@router.post("/convocatories/{conv_id}/vigent", response_model=ConvocatoriaDetall)
def marca_vigent(conv_id: int, body: Confirmacio, ctx: Ctx = Depends(admin_ctx)):
    conv = svc.marcar_vigente(ctx, conv_id, confirmar=body.confirmar)
    ctx.db.commit()
    return _detall(ctx, conv)


# ------------------------------------------------------------------ paperera
class PaperaIn(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)


class PaperaOut(BaseModel):
    id: int
    codigo: str
    nombre: str
    fecha: date
    tipus: str
    estado_participacio: str
    estado_escrutini: str
    esborrada_en: datetime
    esborrada_per: str | None
    esborrada_motiu: str | None
    meses: int
    meses_amb_dades: int
    historic: bool


@router.post("/convocatories/{conv_id}/paperera")
def envia_a_paperera(conv_id: int, body: PaperaIn, ctx: Ctx = Depends(admin_ctx)) -> dict:
    """Send a convocatòria (not the vigent one) to the trash; nothing is deleted."""
    conv = svc.a_paperera(ctx, conv_id, body.motivo)
    ctx.db.commit()
    return {"id": conv.id, "codigo": conv.codigo}


@router.get("/paperera", response_model=list[PaperaOut], dependencies=[consulta("paperera")])
def llista_paperera(ctx: Ctx = Depends(admin_ctx)):
    return svc.paperera(ctx)


@router.post("/paperera/{conv_id}/recupera", response_model=ConvocatoriaDetall)
def recupera_de_paperera(conv_id: int, ctx: Ctx = Depends(admin_ctx)):
    conv = svc.recupera(ctx, conv_id)
    ctx.db.commit()
    return _detall(ctx, conv)


@router.delete("/paperera/{conv_id}")
def esborra_definitivament(conv_id: int, body: EsborratIn, ctx: Ctx = Depends(admin_ctx)) -> dict:
    """Delete for good a convocatòria of the trash (confirmation: its code)."""
    resum = svc.eliminar(ctx, conv_id, body.codi_confirmacio, body.motivo)
    ctx.db.commit()
    return resum


# ------------------------------------------------------------------ col·legis de la convocatòria
@router.get(
    "/convocatories/{conv_id}/colegis",
    response_model=list[ColegiOut],
    dependencies=[consulta("colegis", "conv_id")],
)
def llista_colegis(conv_id: int, ctx: Ctx = Depends(admin_ctx)):
    return colegis_svc.listar(ctx, conv_id)


@router.patch("/convocatories/{conv_id}/colegis/{colegio_id}", response_model=ColegiOut)
def modifica_colegi(conv_id: int, colegio_id: int, body: ColegiPatch, ctx: Ctx = Depends(admin_ctx)):
    colegis_svc.modificar(ctx, conv_id, colegio_id, body.model_dump(exclude_unset=True))
    ctx.db.commit()
    return next(c for c in colegis_svc.listar(ctx, conv_id) if c["id"] == colegio_id)


# ------------------------------------------------------------------ cens (CSV agregat per mesa)
class DistricteCens(BaseModel):
    districte: int
    meses: int
    electors: int


class CensImportacioOut(BaseModel):
    files: int
    errors: list[dict]
    aplicat: bool
    amb_local: int
    meses: int
    electors: int
    districtes: list[DistricteCens]


@router.post("/convocatories/{conv_id}/cens/importacio", response_model=CensImportacioOut)
def importa_cens(conv_id: int, body: ImportacioIn, ctx: Ctx = Depends(admin_ctx), aplicar: bool = False):
    """Census of the convocatoria from a CSV aggregated per mesa (validate, then apply)."""
    resum = cens_svc.importar_cens(ctx, conv_id, body.contingut, aplicar=aplicar)
    if resum["aplicat"]:
        ctx.db.commit()
    return resum


# ------------------------------------------------------------------ pas 7 · participació per fitxer
class ParticipacioFitxerIn(BaseModel):
    """CSV text (`contingut`) or Excel file in base64 (`xlsx`), as the SPA reads it."""

    nom: str = Field(default="", max_length=255)
    contingut: str | None = Field(default=None, max_length=part_svc.MAX_BYTES)
    xlsx: str | None = Field(default=None, max_length=part_svc.MAX_BYTES * 4 // 3 + 8)
    hora_constitucio: time | None = None


@router.post("/convocatories/{conv_id}/participacio/importacio")
def importa_participacio(
    conv_id: int, body: ParticipacioFitxerIn, ctx: Ctx = Depends(admin_ctx), aplicar: bool = False
) -> dict:
    """Participació of every mesa from a CSV or Excel file (validate, then apply; all or nothing)."""
    resum = part_svc.importar(
        ctx,
        conv_id,
        nom=body.nom,
        contingut=body.contingut,
        xlsx=body.xlsx,
        hora_constitucio=body.hora_constitucio,
        aplicar=aplicar,
    )
    if resum["aplicat"]:
        ctx.db.commit()
    return resum


# ------------------------------------------------------------------ pas 3 · meses
@router.post("/convocatories/{conv_id}/meses/generacio")
def genera_meses(conv_id: int, body: Confirmacio, ctx: Ctx = Depends(admin_ctx)) -> dict:
    resultat = svc.generar_mesas(ctx, conv_id, confirmar=body.confirmar)
    ctx.db.commit()
    return resultat


@router.get(
    "/convocatories/{conv_id}/meses",
    response_model=list[MesaOut],
    dependencies=[consulta("llista_meses", "conv_id")],
)
def llista_meses(conv_id: int, ctx: Ctx = Depends(admin_ctx)):
    return svc.listar_mesas(ctx, conv_id)


@router.patch("/convocatories/{conv_id}/meses/{mesa_id}/cens", response_model=MesaOut)
def corregeix_cens(conv_id: int, mesa_id: int, body: CensMesaIn, ctx: Ctx = Depends(admin_ctx)):
    mesa = svc.corregir_censo(ctx, conv_id, mesa_id, body.censo, body.motivo)
    ctx.db.commit()
    return mesa


# ------------------------------------------------------------------ pas 5 · partits
@router.get(
    "/convocatories/{conv_id}/opcions",
    response_model=list[OpcioConvOut],
    dependencies=[consulta("opcions_convocatoria", "conv_id")],
)
def llista_partits(conv_id: int, ctx: Ctx = Depends(admin_ctx)):
    return svc.listar_opciones_conv(ctx, conv_id)


@router.put("/convocatories/{conv_id}/opcions")
def desa_partits(conv_id: int, body: LlistaPartitsIn, ctx: Ctx = Depends(admin_ctx)) -> dict:
    items = [OpcionOrden(p.opcion_id, p.orden, p.color) for p in body.partits]
    resultat = svc.guardar_opciones(ctx, conv_id, items)
    ctx.db.commit()
    return resultat


# ------------------------------------------------------------------ pas 6 · vots
@router.post("/convocatories/{conv_id}/vots/generacio")
def genera_vots(conv_id: int, ctx: Ctx = Depends(admin_ctx)) -> dict:
    resultat = svc.generar_votos(ctx, conv_id)
    ctx.db.commit()
    return resultat


# ------------------------------------------------------------------ pas 7 · verificació i estats
@router.get("/convocatories/{conv_id}/verificacio", dependencies=[consulta("verificacio", "conv_id")])
def verificacio(conv_id: int, ctx: Ctx = Depends(admin_ctx)) -> dict:
    return svc.verificacion(ctx, conv_id)


@router.post("/convocatories/{conv_id}/estat", response_model=ConvocatoriaDetall)
def canvia_estat(conv_id: int, body: EstatIn, ctx: Ctx = Depends(admin_ctx)):
    conv = svc.cambiar_estado(
        ctx,
        conv_id,
        body.modul,
        body.estat,
        motivo=body.motivo,
        confirmar=body.confirmar,
        manual=body.manual,
    )
    ctx.db.commit()
    return _detall(ctx, conv)


# ------------------------------------------------------------------ inicialitzacions
@router.get(
    "/convocatories/{conv_id}/inicialitzacions/{proces}",
    dependencies=[consulta("inicialitzacio_resum", "conv_id")],
)
def resum_inicialitzacio(
    conv_id: int,
    proces: str,
    ctx: Ctx = Depends(admin_ctx),
    mesa_id: int | None = Query(default=None),
    modul: str | None = Query(default=None, pattern="^(participacio|escrutini|tots)$"),
) -> dict:
    return ini.resumen(ctx, conv_id, proces, mesa_id, modul)


@router.post("/convocatories/{conv_id}/inicialitzacions/{proces}")
def executa_inicialitzacio(
    conv_id: int, proces: str, body: InicialitzacioIn, ctx: Ctx = Depends(admin_ctx)
) -> dict:
    resultat = ini.ejecutar(
        ctx,
        conv_id,
        proces,
        codigo_confirmacion=body.codi_confirmacio,
        motivo=body.motivo,
        doble_confirmacion=body.doble_confirmacio,
        mesa_id=body.mesa_id,
        modul=body.modul,
    )
    ctx.db.commit()
    return resultat
