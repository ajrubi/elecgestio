# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/admin: administrator-only endpoints."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from elecgestio_api.auth.deps import require_admin
from elecgestio_api.consultes import consulta
from elecgestio_api.db.models import Auditoria
from elecgestio_api.db.session import get_session
from elecgestio_api.services import auditoria as svc

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


class AuditoriaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: datetime
    usuario: str
    accion: str
    recurso: str
    id_recurso: str | None
    convocatoria_id: int | None
    valor_anterior: dict[str, Any] | None
    valor_nuevo: dict[str, Any] | None
    motivo: str | None
    correlation_id: str | None


@router.get("/auditoria", response_model=list[AuditoriaOut], dependencies=[consulta("auditoria")])
def llista_auditoria(
    db: Session = Depends(get_session),
    limit: int = Query(default=100, ge=1, le=500),
    abans_de: int | None = Query(default=None, ge=1, description="Paginació: id inferior a aquest"),
    usuari: str | None = Query(default=None, max_length=100),
) -> list[Auditoria]:
    stmt = select(Auditoria).order_by(Auditoria.id.desc()).limit(limit)
    if abans_de is not None:
        stmt = stmt.where(Auditoria.id < abans_de)
    if usuari:
        stmt = stmt.where(Auditoria.usuario == usuari)
    return list(db.scalars(stmt))


class PaginaAuditoria(BaseModel):
    items: list[dict[str, Any]]
    total: int
    pagina: int
    mida: int


class LiniaTemps(BaseModel):
    usuari: str
    items: list[dict[str, Any]]


def _filtres(
    usuari: str | None = Query(default=None, max_length=100),
    des_de: date | None = None,
    fins_a: date | None = None,
    tipus: str | None = Query(default=None, max_length=60),
    recurs: str | None = Query(default=None, max_length=255),
    resultat: Literal["ok", "error"] | None = None,
) -> svc.Filtres:
    return svc.Filtres(usuari, des_de, fins_a, tipus, recurs, resultat)


# Declared before /auditoria/{pestanya} so that the path is not taken as a tab name.
@router.get(
    "/auditoria/usuari/{usuari}", response_model=LiniaTemps, dependencies=[consulta("auditoria", "usuari")]
)
def linia_temps(
    usuari: str = Path(max_length=100),
    des_de: date | None = None,
    fins_a: date | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_session),
) -> dict:
    """Accesses, queries and changes of one user, together and newest first."""
    return svc.linia_temps(db, usuari.strip().lower(), des_de, fins_a, limit)


@router.get(
    "/auditoria/{pestanya}",
    response_model=PaginaAuditoria,
    dependencies=[consulta("auditoria", "pestanya")],
    responses={200: {"content": {"text/csv": {}}}},
)
def auditoria_pestanya(
    pestanya: Literal["accessos", "consultes", "canvis"],
    filtres: svc.Filtres = Depends(_filtres),
    pagina: int = Query(default=1, ge=1, le=100_000),
    mida: int = Query(default=50, ge=1, le=200),
    format: Literal["json", "csv"] = "json",
    db: Session = Depends(get_session),
):
    """One tab of the «Auditoria» screen, filtered and paginated; `format=csv` exports up to 100.000 rows."""
    if format == "csv":
        return StreamingResponse(
            svc.csv_iter(db, pestanya, filtres),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="auditoria_{pestanya}.csv"'},
        )
    return svc.pagina(db, pestanya, filtres, pagina, mida)


@router.get("/openapi.json", include_in_schema=False, dependencies=[consulta("openapi")])
def openapi(request: Request) -> dict:
    """The API contract, for administrators only (it is not published anonymously)."""
    return request.app.openapi()
