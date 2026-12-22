# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""«Auditoria» screen: accesses, queries and changes, with filters, pages and CSV.

All local:
- Accessos: elecgestio.auditoria with recurso = 'sessio' (auth/access_log.py).
- Consultes: elecgestio.registre_consultes.
- Canvis: elecgestio.auditoria, every other recurso.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session

from elecgestio_api.auth.access_log import ERRORS, RECURS
from elecgestio_api.db.models import Auditoria, RegistreConsulta
from elecgestio_api.services.csvio import _safe_cell

MAX_CSV = 100_000
CHUNK = 5_000
PESTANYES = ("accessos", "consultes", "canvis")
JSON_COLS = ("valor_anterior", "valor_nuevo", "filtros")


@dataclass(frozen=True)
class Filtres:
    usuari: str | None = None
    des_de: date | None = None
    fins_a: date | None = None
    tipus: str | None = None
    recurs: str | None = None
    resultat: str | None = None  # ok | error


@dataclass(frozen=True)
class Font:
    """Where one tab reads from and how each filter maps onto it."""

    t: Any
    base: ColumnElement[bool] | None
    camps: tuple[str, ...]
    tipus: Any
    recurs: tuple[Any, ...]
    error: ColumnElement[bool] | None = None

    @property
    def id(self):
        return self.t.c.id

    @property
    def ts(self):
        return self.t.c.ts

    @property
    def usuari(self):
        return self.t.c.usuario


def font(pestanya: str) -> Font:
    a = Auditoria.__table__
    if pestanya == "accessos":
        return Font(
            a,
            a.c.recurso == RECURS,
            (
                "id",
                "ts",
                "usuario",
                "uor",
                "accion",
                "motivo",
                "ip",
                "user_agent",
                "valor_nuevo",
                "correlation_id",
            ),
            a.c.accion,
            (a.c.ip,),
            a.c.accion.in_(ERRORS),
        )
    if pestanya == "consultes":
        r = RegistreConsulta.__table__
        return Font(
            r,
            None,
            (
                "id",
                "ts",
                "usuario",
                "rol",
                "uor",
                "tipo",
                "recurso",
                "id_recurso",
                "filtros",
                "resultado",
                "n_registros",
                "ip",
                "user_agent",
                "correlation_id",
            ),
            r.c.tipo,
            (r.c.recurso, r.c.id_recurso),
            r.c.resultado >= 400,
        )
    if pestanya == "canvis":
        return Font(
            a,
            a.c.recurso != RECURS,
            (
                "id",
                "ts",
                "usuario",
                "accion",
                "recurso",
                "id_recurso",
                "convocatoria_id",
                "valor_anterior",
                "valor_nuevo",
                "motivo",
                "correlation_id",
            ),
            a.c.accion,
            (a.c.recurso, a.c.id_recurso),
        )
    raise ValueError(pestanya)


def _where(f: Font, q: Filtres, stmt: Select) -> Select:
    if f.base is not None:
        stmt = stmt.where(f.base)
    if q.usuari:
        stmt = stmt.where(f.usuari == q.usuari.strip().lower())
    if q.des_de:
        stmt = stmt.where(f.ts >= datetime.combine(q.des_de, datetime.min.time()))
    if q.fins_a:
        stmt = stmt.where(f.ts < datetime.combine(q.fins_a + timedelta(days=1), datetime.min.time()))
    if q.tipus:
        stmt = stmt.where(f.tipus == q.tipus)
    if q.recurs:
        stmt = stmt.where(or_(*(c == q.recurs for c in f.recurs)))
    if f.error is not None and q.resultat == "ok":
        stmt = stmt.where(~f.error)
    elif f.error is not None and q.resultat == "error":
        stmt = stmt.where(f.error)
    return stmt


def _cols(f: Font):
    return [f.t.c[n] for n in f.camps]


def _row(f: Font, r) -> dict[str, Any]:
    out = {}
    for n, v in zip(f.camps, r, strict=True):
        if isinstance(v, str) and n in JSON_COLS:
            try:
                v = json.loads(v)
            except ValueError:
                pass
        out[n] = v
    return out


def pagina(db: Session, pestanya: str, q: Filtres, pagina: int, mida: int) -> dict[str, Any]:
    f = font(pestanya)
    total = db.scalar(_where(f, q, select(func.count()).select_from(f.t)))
    rows = db.execute(
        _where(f, q, select(*_cols(f))).order_by(f.id.desc()).offset((pagina - 1) * mida).limit(mida)
    ).all()
    return {"items": [_row(f, r) for r in rows], "total": total, "pagina": pagina, "mida": mida}


def csv_iter(db: Session, pestanya: str, q: Filtres) -> Iterator[str]:
    """CSV of what is filtered, at most MAX_CSV rows, read in chunks (keyset by id)."""
    f = font(pestanya)

    def gen() -> Iterator[str]:
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerow(f.camps)
        yield "﻿" + buf.getvalue()
        sent, last = 0, None
        while sent < MAX_CSV:
            stmt = _where(f, q, select(*_cols(f)))
            if last is not None:
                stmt = stmt.where(f.id < last)
            rows = db.execute(stmt.order_by(f.id.desc()).limit(min(CHUNK, MAX_CSV - sent))).all()
            if not rows:
                break
            buf.seek(0)
            buf.truncate()
            for r in rows:
                w.writerow([_safe_cell(_csv_value(v)) for v in r])
            sent += len(rows)
            last = rows[-1][0]
            yield buf.getvalue()
        db.close()

    return gen()


def _csv_value(v):
    if isinstance(v, dict | list):
        return json.dumps(v, ensure_ascii=False, default=str)
    if isinstance(v, datetime):
        return v.isoformat(sep=" ", timespec="seconds")
    return v


def linia_temps(db: Session, usuari: str, des_de: date | None, fins_a: date | None, limit: int) -> dict:
    """Accesses, queries and changes of one user together, newest first («vista per usuari»)."""
    q = Filtres(usuari=usuari, des_de=des_de, fins_a=fins_a)
    out: list[dict[str, Any]] = []
    for pestanya in PESTANYES:
        f = font(pestanya)
        rows = db.execute(_where(f, q, select(*_cols(f))).order_by(f.id.desc()).limit(limit)).all()
        for r in rows:
            d = _row(f, r)
            if pestanya == "accessos":
                resultat: Any = "error" if d["accion"] in ERRORS else "ok"
                recurs = d.get("ip")
            else:
                resultat = d.get("resultado")
                recurs = d.get("recurso")
            out.append(
                {
                    "font": pestanya,
                    "ts": d["ts"],
                    "tipus": d.get("tipo") or d.get("accion"),
                    "recurs": recurs,
                    "id_recurs": d.get("id_recurso"),
                    "resultat": resultat,
                    "detall": d.get("motivo"),
                }
            )
    out.sort(key=lambda e: e["ts"] or datetime.min, reverse=True)
    return {"usuari": usuari, "items": out[:limit]}
