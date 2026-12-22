# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""/api/v1/public: public area of the intranet. No login, read only.

A short cache (PUBLIC_CACHE_SECONDS) is cleared on every write, so 200 clients polling every 10 s
(it was 30 s) do not load the data entry. Requests are limited per IP
(PUBLIC_MAX_REQUESTS_MINUTE).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from elecgestio_api.auth.ratelimit import LoginRateLimiter
from elecgestio_api.config import get_settings
from elecgestio_api.db.session import get_session
from elecgestio_api.services import publico as svc

from .auth import client_ip

MSG_MASSA = "Massa peticions. Torna-ho a provar d’aquí a un minut."


def limit_per_ip(request: Request) -> None:
    limiter: LoginRateLimiter | None = getattr(request.app.state, "public_limiter", None)
    if limiter is None:
        return
    key = f"public:{client_ip(request, get_settings().trusted_proxy_hops)}"
    if limiter.is_blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, MSG_MASSA)
    limiter.record_failure(key)  # here: one more request in the window


router = APIRouter(prefix="/api/v1/public", tags=["públic"], dependencies=[Depends(limit_per_ip)])

Districte = Query(default=None, ge=0, le=99)
Seccio = Query(default=None, ge=0, le=999)


@router.get("/convocatoria-actual")
def convocatoria_actual(db: Session = Depends(get_session)) -> dict:
    """The vigent convocatòria if it has public data; if not, the most recent one."""
    return svc.convocatoria_actual(db)


@router.get("/convocatoria-vigent", include_in_schema=False)
def convocatoria_vigent(db: Session = Depends(get_session)) -> dict:
    return svc.convocatoria_actual(db)  # same answer, kept for older clients


@router.get("/convocatories/{conv_id}/territori")
def territori(conv_id: int, db: Session = Depends(get_session)) -> dict:
    return svc.territori(db, conv_id)


@router.get("/convocatories/{conv_id}/resum")
def resum(
    conv_id: int,
    db: Session = Depends(get_session),
    districte: int | None = Districte,
    seccio: int | None = Seccio,
    mesa: int | None = Query(default=None, ge=1),
    collegi: int | None = Query(default=None, ge=1),
) -> dict:
    return svc.resum(db, conv_id, districte=districte, seccio=seccio, mesa=mesa, collegi=collegi)


@router.get("/convocatories/{conv_id}/avancos")
def avancos(conv_id: int, db: Session = Depends(get_session), districte: int | None = Districte) -> dict:
    return svc.avancos(db, conv_id, districte=districte)


@router.get("/convocatories/{conv_id}/comparativa")
def comparativa(conv_id: int, db: Session = Depends(get_session)) -> dict:
    """Participation of the public convocatòries of the same type."""
    return svc.comparativa(db, conv_id)


@router.get("/convocatories/{conv_id}/consistori")
def consistori(conv_id: int, db: Session = Depends(get_session)) -> dict:
    """Seats of the council by D'Hondt with the scrutinised mesas."""
    return svc.consistori(db, conv_id)


@router.get("/convocatories/{conv_id}/vots")
def vots(
    conv_id: int,
    referencia: int | None = None,
    districte: int | None = None,
    seccio: int | None = None,
    mesa: int | None = None,
    collegi: int | None = None,
    db: Session = Depends(get_session),
) -> dict:
    """Votes by party compared with another convocatòria of the same type."""
    return svc.vots(
        db, conv_id, referencia=referencia, districte=districte, seccio=seccio, mesa=mesa, collegi=collegi
    )


@router.get("/convocatories/{conv_id}/meses")
def meses(
    conv_id: int,
    db: Session = Depends(get_session),
    districte: int | None = Districte,
    seccio: int | None = Seccio,
    estat: str = Query(default="totes", pattern="^(totes|escrutades|pendents)$"),
) -> dict:
    return svc.meses(db, conv_id, districte=districte, seccio=seccio, estat=estat)
