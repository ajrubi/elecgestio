# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Public area of the intranet: read only, no login, with a short cache.

Visibility follows each module's state:
- PREPARACIO: never shown.
- PROVES: shown only for the vigent convocatòria, flagged as «DADES DE PROVA».
- OBERTA / TANCADA: shown (provisional / final).
Participació data (opened mark, advances) and escrutini data (votes, blancs, nuls, scrutinised mark)
are hidden separately: one module can be public while the other is not.

The public area shows the vigent convocatòria when it has public data and, if not, the most
recent one that has (``convocatoria_actual``). Its participation is compared with every public
convocatòria of the same type (``comparativa``), as the eleccions portal does.
«Vots a partits» compares the votes with another convocatòria of the same type (``vots``).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, select

from elecgestio_api import cache
from elecgestio_api.config import get_settings
from elecgestio_api.db.models import (
    Colegio,
    Convocatoria,
    ConvocatoriaOpcion,
    Mesa,
    Opcion,
    TipoConvocatoria,
    VotoMesa,
)
from elecgestio_api.domain import calculs
from elecgestio_api.domain.errors import NotFound
from elecgestio_api.domain.estados import Estado, Modulo, estado_de
from elecgestio_api.services import equivalencies, regidors

FILTRES_ESTAT = ("totes", "escrutades", "pendents")


# =================================================================== cache
class _Cache:
    """Tiny TTL cache: one API container. Cleared on every write (cache.invalidate_public)."""

    def __init__(self) -> None:
        self._data: dict[tuple, tuple[float, object]] = {}
        self._lock = threading.Lock()

    def get(self, key: tuple, ttl: float, fn):
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(key)
            if hit and now - hit[0] < ttl:
                return hit[1]
        value = fn()
        with self._lock:
            if len(self._data) > 2000:
                self._data.clear()
            self._data[key] = (now, value)
        return value

    def clear(self, _convocatoria_id: int | None = None) -> None:
        with self._lock:
            self._data.clear()


CACHE = _Cache()
cache.register(CACHE.clear)


def _cached(key: tuple, fn):
    return CACHE.get(key, get_settings().public_cache_seconds, fn)


# =================================================================== visibilitat
def _visible(conv: Convocatoria, mod: Modulo) -> bool:
    if conv.esborrada_en is not None:  # A convocatòria in the trash is never public
        return False
    e = estado_de(conv, mod)
    return e in (Estado.OBERTA, Estado.TANCADA) or (e == Estado.PROVES and bool(conv.vigente))


def _modul(conv: Convocatoria, mod: Modulo) -> dict:
    e = estado_de(conv, mod)
    return {"estat": e.value, "visible": _visible(conv, mod), "dades_de_prova": e == Estado.PROVES}


def _hora(t) -> str | None:
    return t.strftime("%H:%M") if t else None


def _conv_dict(db, conv: Convocatoria) -> dict:
    tipo = db.get(TipoConvocatoria, conv.tipo_id)
    return {
        "id": conv.id,
        "codigo": conv.codigo,
        "nombre": conv.nombre,
        "fecha": conv.fecha.isoformat(),
        "tipus": tipo.nombre if tipo else None,
        "vigent": bool(conv.vigente),
        "amb_regidors": bool(tipo and tipo.con_regidores and conv.num_regidores),
        "num_avances": conv.num_avances,
        "hores_avancos": [_hora(conv.hora_avance1), _hora(conv.hora_avance2)]
        + ([_hora(conv.hora_avance3)] if conv.num_avances == 3 else []),
        "participacio": _modul(conv, Modulo.PARTICIPACIO),
        "escrutini": _modul(conv, Modulo.ESCRUTINI),
        "actualitzat": datetime.now(ZoneInfo(get_settings().app_timezone)).strftime("%H:%M:%S"),
    }


def _conv_publica(db, conv_id: int) -> Convocatoria:
    conv = db.get(Convocatoria, conv_id)
    if conv is None or not (_visible(conv, Modulo.PARTICIPACIO) or _visible(conv, Modulo.ESCRUTINI)):
        raise NotFound("Convocatòria no trobada.")
    return conv


def _te_dades_publiques(conv: Convocatoria) -> bool:
    return _visible(conv, Modulo.PARTICIPACIO) or _visible(conv, Modulo.ESCRUTINI)


def convocatoria_actual(db) -> dict:
    """The convocatòria of the public area: the vigent one if it has public data; if not, the
    most recent one (by date) that has."""

    def load():
        vigent = db.scalar(select(Convocatoria).where(Convocatoria.vigente.is_(True)))
        if vigent is not None and _te_dades_publiques(vigent):
            return _conv_dict(db, vigent)
        for conv in db.scalars(
            select(Convocatoria).order_by(Convocatoria.fecha.desc(), Convocatoria.id.desc())
        ):
            if _te_dades_publiques(conv):
                return _conv_dict(db, conv)
        raise NotFound("Encara no hi ha cap convocatòria publicada.")

    return _cached(("actual",), load)


convocatoria_vigente = convocatoria_actual  # older name


# =================================================================== dades
def _partits(db, conv_id: int) -> list[dict]:
    rows = db.execute(
        select(ConvocatoriaOpcion, Opcion)
        .join(Opcion, Opcion.id == ConvocatoriaOpcion.opcion_id)
        .where(ConvocatoriaOpcion.convocatoria_id == conv_id)
        .order_by(ConvocatoriaOpcion.orden)
    ).all()
    return [
        {
            "opcion_id": o.id,
            "entel": co.orden,
            "siglas": o.siglas,
            "nombre": o.nombre,
            "color": co.color or o.color,
            "principal": bool(o.principal),
        }
        for co, o in rows
    ]


def _meses(db, conv_id: int) -> list[calculs.MesaCalc]:
    votos: dict[int, dict[int, int]] = defaultdict(dict)
    for mid, oid, v in db.execute(
        select(VotoMesa.mesa_id, VotoMesa.opcion_id, VotoMesa.votos).where(
            VotoMesa.convocatoria_id == conv_id
        )
    ).all():
        votos[mid][oid] = v
    return [
        calculs.MesaCalc(
            id=m.id,
            distrito=m.distrito,
            seccion=m.seccion,
            letra=m.letra,
            colegio_id=m.colegio_id,
            censo=m.censo,
            abierta=bool(m.abierta),
            avances=(m.avance1, m.avance2, m.avance3),
            blancos=m.blancos,
            nulos=m.nulos,
            total_votos=m.total_votos,
            comunicada=bool(m.comunicada),
            votos=votos.get(m.id, {}),
            hora_comunicada=_hora(m.hora_comunicada),
        )
        for m in db.scalars(
            select(Mesa)
            .where(Mesa.convocatoria_id == conv_id)
            .order_by(Mesa.distrito, Mesa.seccion, Mesa.letra)
        )
    ]


def _filtra(meses, districte=None, seccio=None, mesa=None, collegi=None):
    """``collegi``: one colegio id or the set of ids with the same name."""
    collegis = {collegi} if isinstance(collegi, int) else collegi
    return [
        m
        for m in meses
        if (districte is None or m.distrito == districte)
        and (seccio is None or m.seccion == seccio)
        and (mesa is None or m.id == mesa)
        and (collegis is None or m.colegio_id in collegis)
    ]


def _clau_nom(nom: str | None) -> str:
    return " ".join((nom or "").split()).casefold()


def _collegis_mateix_nom(db, collegi: int | None) -> set[int] | None:
    """A college can have several rows (one per local) with the same name; the filter takes them
    all, as the selector shows the name once."""
    if collegi is None:
        return None
    c = db.get(Colegio, collegi)
    if c is None:
        return {collegi}
    germans = db.scalars(select(Colegio).where(Colegio.convocatoria_id == c.convocatoria_id))
    return {x.id for x in germans if _clau_nom(x.nombre) == _clau_nom(c.nombre)} | {collegi}


def _dades(db, conv_id: int) -> tuple[Convocatoria, list[calculs.MesaCalc], list[dict]]:
    conv = _conv_publica(db, conv_id)
    return conv, _meses(db, conv.id), _partits(db, conv.id)


# =================================================================== endpoints
def territori(db, conv_id: int) -> dict:
    """Districts, sections, mesas and colleges, for the chained filters of the public pages."""

    def load():
        conv = _conv_publica(db, conv_id)
        meses = _meses(db, conv.id)
        ids = {m.colegio_id for m in meses if m.colegio_id}
        # One entry per name (a college can have one row per local with the same name)
        colegios: dict[str, dict] = {}
        if ids:
            for c in db.scalars(
                select(Colegio).where(Colegio.id.in_(ids)).order_by(Colegio.nombre, Colegio.id)
            ):
                colegios.setdefault(_clau_nom(c.nombre), {"id": c.id, "nombre": c.nombre})
        colegios = list(colegios.values())
        return {
            "meses": [
                {
                    "id": m.id,
                    "distrito": m.distrito,
                    "seccion": m.seccion,
                    "letra": m.letra,
                    "colegio_id": m.colegio_id,
                }
                for m in meses
            ],
            "collegis": colegios,
        }

    return _cached(("territori", conv_id), load)


def resum(db, conv_id: int, *, districte=None, seccio=None, mesa=None, collegi=None) -> dict:
    """Indicators and results by party for any territorial scope."""

    def load():
        conv, meses, partits = _dades(db, conv_id)
        sel = _filtra(meses, districte, seccio, mesa, _collegis_mateix_nom(db, collegi))
        if not _visible(conv, Modulo.ESCRUTINI):
            return {
                "convocatoria": _conv_dict(db, conv),
                "indicadors": None,
                "partits": [],
                "meses": len(sel),
                "cens": sum(m.censo for m in sel),
            }
        return {
            "convocatoria": _conv_dict(db, conv),
            "indicadors": calculs.escrutini(sel),
            "partits": calculs.resultats(sel, partits),
            "meses": len(sel),
            "cens": sum(m.censo for m in sel),
        }

    return _cached(("resum", conv_id, districte, seccio, mesa, collegi), load)


def avancos(db, conv_id: int, *, districte=None) -> dict:
    """Participation at each advance and the final one, for the municipality and by district."""

    def load():
        conv, meses, _ = _dades(db, conv_id)
        sel = _filtra(meses, districte)
        p_vis, e_vis = _visible(conv, Modulo.PARTICIPACIO), _visible(conv, Modulo.ESCRUTINI)

        def ambit(ms):
            return {
                "avancos": calculs.avancos(ms, conv.num_avances) if p_vis else None,
                "final": calculs.escrutini(ms) if e_vis else None,
            }

        districtes = sorted({m.distrito for m in sel})
        return {
            "convocatoria": _conv_dict(db, conv),
            "total": ambit(sel),
            "districtes": [
                {"districte": d, **ambit([m for m in sel if m.distrito == d])} for d in districtes
            ],
        }

    return _cached(("avancos", conv_id, districte), load)


def meses(db, conv_id: int, *, districte=None, seccio=None, estat: str = "totes") -> dict:
    """State of the mesas: summary cards and one row per mesa. Hidden modules come as null.

    Also the votes of each party in each scrutinised mesa (``vots``, opcion_id → votes) and the
    parties, most voted in the municipality first (as the eleccions portal, «Resultats per mesa»).
    """

    def load():
        conv, todas, partits_conv = _dades(db, conv_id)
        p_vis, e_vis = _visible(conv, Modulo.PARTICIPACIO), _visible(conv, Modulo.ESCRUTINI)
        ids = {m.colegio_id for m in todas if m.colegio_id}
        nombres = (
            {c.id: c.nombre for c in db.scalars(select(Colegio).where(Colegio.id.in_(ids)))} if ids else {}
        )
        sel = _filtra(todas, districte, seccio)
        if e_vis and estat != "totes":
            sel = [m for m in sel if m.comunicada == (estat == "escrutades")]
        fetes = sum(1 for m in todas if m.comunicada)
        files = []
        for m in sel:
            files.append(
                {
                    "id": m.id,
                    "distrito": m.distrito,
                    "seccion": m.seccion,
                    "letra": m.letra,
                    "colegi": nombres.get(m.colegio_id),
                    "censo": m.censo,
                    "oberta": m.abierta if p_vis else None,
                    "avance1": m.avances[0] if p_vis else None,
                    "avance2": m.avances[1] if p_vis else None,
                    "avance3": m.avances[2] if p_vis else None,  # = avanç 2 with 2 advances
                    "comunicada": m.comunicada if e_vis else None,
                    "hora_comunicada": m.hora_comunicada if e_vis else None,
                    "vots_partits": m.votos_partidos if e_vis and m.comunicada else None,
                    "nuls": m.nulos if e_vis and m.comunicada else None,
                    "blancs": m.blancos if e_vis and m.comunicada else None,
                    "total_vots": m.total_votos if e_vis and m.comunicada else None,
                    "vots": {str(k): v for k, v in m.votos.items()} if e_vis and m.comunicada else None,
                }
            )
        partits = []
        if e_vis:
            totals: dict[int, int] = defaultdict(int)
            for m in todas:
                if m.comunicada:
                    for k, v in m.votos.items():
                        totals[k] += v
            partits = [
                {k: p[k] for k in ("opcion_id", "entel", "siglas", "nombre", "color")}
                | {"vots": totals[p["opcion_id"]]}
                for p in sorted(partits_conv, key=lambda p: (-totals[p["opcion_id"]], p["entel"]))
            ]
        return {
            "convocatoria": _conv_dict(db, conv),
            "resum": {
                "meses": len(todas),
                "obertes": sum(1 for m in todas if m.abierta) if p_vis else None,
                "escrutades": fetes if e_vis else None,
                "pendents": len(todas) - fetes if e_vis else None,
                "pct_escrutades": calculs.pct(fetes, len(todas)) if e_vis else None,
                "pct_pendents": calculs.pct(len(todas) - fetes, len(todas)) if e_vis else None,
            },
            "partits": partits,
            "meses": files,
        }

    return _cached(("meses", conv_id, districte, seccio, estat), load)


# =================================================================== comparativa
def _agregats(db, conv_ids: list[int]) -> dict[int, dict]:
    """Census, advances and scrutiny totals of several convocatòries, with two grouped queries."""
    if not conv_ids:
        return {}
    esc = Mesa.comunicada.is_(True)
    cols = [
        Mesa.convocatoria_id,
        func.count(Mesa.id),
        func.coalesce(func.sum(Mesa.censo), 0),
        func.coalesce(func.sum(case((esc, Mesa.censo), else_=0)), 0),
        func.coalesce(func.sum(case((esc, Mesa.blancos + Mesa.nulos), else_=0)), 0),
    ]
    for n in (1, 2, 3):
        av = getattr(Mesa, f"avance{n}")
        cols += [
            func.coalesce(func.sum(case((av > 0, av), else_=0)), 0),
            func.coalesce(func.sum(case((av > 0, Mesa.censo), else_=0)), 0),
        ]
    out: dict[int, dict] = {}
    for r in db.execute(
        select(*cols).where(Mesa.convocatoria_id.in_(conv_ids)).group_by(Mesa.convocatoria_id)
    ):
        out[r[0]] = {
            "meses": int(r[1]),
            "cens": int(r[2]),
            "cens_escrutat": int(r[3]),
            "blancs_nuls": int(r[4]),
            "avancos": [(int(r[5 + 2 * i]), int(r[6 + 2 * i])) for i in range(3)],
            "vots_partits": 0,
        }
    vots = db.execute(
        select(Mesa.convocatoria_id, func.coalesce(func.sum(VotoMesa.votos), 0))
        .join(VotoMesa, VotoMesa.mesa_id == Mesa.id)
        .where(Mesa.convocatoria_id.in_(conv_ids), Mesa.comunicada.is_(True))
        .group_by(Mesa.convocatoria_id)
    )
    for cid, v in vots:
        if cid in out:
            out[cid]["vots_partits"] = int(v)
    return out


def comparativa(db, conv_id: int) -> dict:
    """Participation of every public convocatòria of the same type as ``conv_id``.

    For each one: census, final participation and abstention (total of votes / census of the
    scrutinised mesas, as in the indicators) and the % of each advance (over the census of the mesas
    that informed it). Each figure is shown only if its module is public. Ordered by date; ``destacada`` marks
    ``conv_id``.
    """

    def load():
        actual = _conv_publica(db, conv_id)
        tipo = db.get(TipoConvocatoria, actual.tipo_id)
        convs = [
            c
            for c in db.scalars(
                select(Convocatoria)
                .where(Convocatoria.tipo_id == actual.tipo_id)
                .order_by(Convocatoria.fecha, Convocatoria.id)
            )
            if c.id == actual.id or _te_dades_publiques(c)
        ]
        ag = _agregats(db, [c.id for c in convs])
        files = []
        for c in convs:
            a = ag.get(c.id)
            p_vis, e_vis = _visible(c, Modulo.PARTICIPACIO), _visible(c, Modulo.ESCRUTINI)
            votants = (a["vots_partits"] + a["blancs_nuls"]) if a else 0
            cens_esc = a["cens_escrutat"] if a else 0
            participacio = calculs.pct(votants, cens_esc) if (a and e_vis) else None
            avancos = None
            if a and p_vis:
                avancos = [
                    {"avanc": i + 1, "votants": v, "pct": calculs.pct(v, cens)}
                    for i, (v, cens) in enumerate(a["avancos"][: c.num_avances])
                ]
            files.append(
                {
                    "id": c.id,
                    "codigo": c.codigo,
                    "nombre": c.nombre,
                    "fecha": c.fecha.isoformat(),
                    "any": c.fecha.year,
                    "destacada": c.id == actual.id,
                    "num_avances": c.num_avances,
                    "cens": a["cens"] if a else 0,
                    "cens_escrutat": cens_esc,
                    "pct_escrutat_cens": calculs.pct(cens_esc, a["cens"]) if (a and e_vis) else None,
                    "votants": votants if participacio is not None else None,
                    "abstents": (cens_esc - votants) if participacio is not None else None,
                    "participacio": participacio,
                    "abstencio": None if participacio is None else round(100 - participacio, 2),
                    "avancos": avancos,
                    "dades_de_prova": (p_vis and estado_de(c, Modulo.PARTICIPACIO) == Estado.PROVES)
                    or (e_vis and estado_de(c, Modulo.ESCRUTINI) == Estado.PROVES),
                }
            )
        return {
            "convocatoria": _conv_dict(db, actual),
            "tipus": tipo.nombre if tipo else None,
            "max_avancos": max((c.num_avances for c in convs), default=2),
            "convocatories": files,
        }

    return _cached(("comparativa", conv_id), load)


# =================================================================== vots a partits
_clau_sigles = equivalencies.clau_sigles


def _referencies(db, actual: Convocatoria) -> list[Convocatoria]:
    """Convocatòries of the same type with a public scrutiny, most recent first."""
    return [
        c
        for c in db.scalars(
            select(Convocatoria)
            .where(Convocatoria.tipo_id == actual.tipo_id, Convocatoria.id != actual.id)
            .order_by(Convocatoria.fecha.desc(), Convocatoria.id.desc())
        )
        if _visible(c, Modulo.ESCRUTINI)
    ]


def _ambit_referencia(db, meses_act, meses_ref, districte, seccio, mesa, collegi):
    """The same scope in the reference convocatòria: district and section by number, the mesa by
    district-section-letter and the college by name. Returns None when it has no equivalent."""
    sel = _filtra(meses_ref, districte, seccio)
    if mesa is not None:
        m = next((x for x in meses_act if x.id == mesa), None)
        if m is None:
            return None
        sel = [x for x in sel if (x.distrito, x.seccion, x.letra) == (m.distrito, m.seccion, m.letra)]
    if collegi is not None:
        nom = db.scalar(select(Colegio.nombre).where(Colegio.id == collegi))
        ids = {x.colegio_id for x in meses_ref if x.colegio_id}
        noms = {c.id: c.nombre for c in db.scalars(select(Colegio).where(Colegio.id.in_(ids)))} if ids else {}
        clau = (nom or "").strip().casefold()
        sel = [x for x in sel if x.colegio_id and noms.get(x.colegio_id, "").strip().casefold() == clau]
    return sel or None


def vots(db, conv_id: int, *, referencia=None, districte=None, seccio=None, mesa=None, collegi=None) -> dict:
    """Votes by party compared with another convocatòria of the same type.

    By default the reference is the previous one (the most recent public one before ``conv_id``).
    Parties are matched by option, then by group of equivalent parties (set in gestió) and
    then by normalised siglas. The deltas are in votes and in
    percentage points over the valid votes (LOREG).
    """

    def load():
        conv, meses_act, partits_act = _dades(db, conv_id)
        refs = _referencies(db, conv)
        if referencia is not None:
            ref = next((c for c in refs if c.id == referencia), None)
            if ref is None:
                raise NotFound("Convocatòria de referència no trobada.")
        else:
            ref = next((c for c in refs if c.fecha < conv.fecha), refs[0] if refs else None)

        sel_act = _filtra(meses_act, districte, seccio, mesa, _collegis_mateix_nom(db, collegi))
        e_vis = _visible(conv, Modulo.ESCRUTINI)
        ind_act = calculs.escrutini(sel_act) if e_vis else None
        res_act = calculs.resultats(sel_act, partits_act) if e_vis else []

        # The council only for the whole municipality (no territorial filter)
        municipi = all(x is None for x in (districte, seccio, mesa, collegi))
        cons_act = regidors.consistori(db, conv, meses_act, partits_act) if e_vis and municipi else None

        ind_ref, res_ref, equivalent, cons_ref = None, [], None, None
        if ref is not None:
            meses_ref = _meses(db, ref.id)
            partits_ref = _partits(db, ref.id)
            sel_ref = _ambit_referencia(db, meses_act, meses_ref, districte, seccio, mesa, collegi)
            equivalent = sel_ref is not None
            if sel_ref:
                ind_ref = calculs.escrutini(sel_ref)
                res_ref = calculs.resultats(sel_ref, partits_ref)
            if cons_act is not None:
                cons_ref = regidors.consistori(db, ref, meses_ref, partits_ref)
        reg_act = {f["opcion_id"]: f["regidors"] for f in cons_act["partits"]} if cons_act else None
        reg_ref = {f["opcion_id"]: f["regidors"] for f in cons_ref["partits"]} if cons_ref else None

        # The same option, then the same group of equivalent parties, then the same siglas
        grups = equivalencies.grups(db)
        per_id = {p["opcion_id"]: p for p in res_ref}
        per_grup: dict[int, dict] = {}
        for p in res_ref:  # most voted first
            if p["opcion_id"] in grups:
                per_grup.setdefault(grups[p["opcion_id"]], p)
        per_sigles = {_clau_sigles(p["siglas"]): p for p in res_ref}
        usats: set[int] = set()
        files = []
        for p in res_act:
            g = grups.get(p["opcion_id"])
            a = (
                per_id.get(p["opcion_id"])
                or (per_grup.get(g) if g is not None else None)
                or per_sigles.get(_clau_sigles(p["siglas"]))
            )
            if a is not None and a["opcion_id"] in usats:
                a = None
            if a is not None:
                usats.add(a["opcion_id"])
            ant = None
            if a is not None:
                ant = {
                    "siglas": a["siglas"],
                    "nombre": a["nombre"],
                    "vots": a["vots"],
                    "pct_valids": a["pct_valids"],
                    "regidors": reg_ref.get(a["opcion_id"], 0) if reg_ref is not None else None,
                }
            files.append(
                {
                    **p,
                    "regidors": reg_act.get(p["opcion_id"], 0) if reg_act is not None else None,
                    "anterior": ant,
                    "dif_vots": (p["vots"] - a["vots"]) if a else None,
                    "dif_pp": round(p["pct_valids"] - a["pct_valids"], 2)
                    if a and p["pct_valids"] is not None and a["pct_valids"] is not None
                    else None,
                }
            )
        desapareguts = [
            {
                **{k: p[k] for k in ("opcion_id", "siglas", "nombre", "color", "vots", "pct_valids")},
                "regidors": reg_ref.get(p["opcion_id"], 0) if reg_ref is not None else None,
            }
            for p in res_ref
            if p["opcion_id"] not in usats and p["vots"] > 0
        ]

        def curt(c):
            return {
                "id": c.id,
                "codigo": c.codigo,
                "nombre": c.nombre,
                "fecha": c.fecha.isoformat(),
                "any": c.fecha.year,
            }

        return {
            "convocatoria": _conv_dict(db, conv),
            "referencies": [curt(c) for c in refs],
            "referencia": curt(ref) if ref else None,
            "ambit_equivalent": equivalent,
            "meses": len(sel_act),
            "cens": sum(m.censo for m in sel_act),
            "indicadors": ind_act,
            "indicadors_referencia": ind_ref,
            "partits": files,
            "desapareguts": desapareguts,
            "regidors": cons_act,
            "regidors_referencia": None
            if cons_ref is None
            else {k: cons_ref[k] for k in ("total", "majoria", "assignats", "provisional", "sorteig")},
        }

    return _cached(("vots", conv_id, referencia, districte, seccio, mesa, collegi), load)


def consistori(db, conv_id: int) -> dict:
    """The council: seats by D'Hondt with the scrutinised mesas, for the whole municipality.
    ``regidors`` is None when the convocatòria elects no council or its scrutiny is not public."""

    def load():
        conv, meses_act, partits_act = _dades(db, conv_id)
        cons = None
        if _visible(conv, Modulo.ESCRUTINI):
            cons = regidors.consistori(db, conv, meses_act, partits_act)
        return {"convocatoria": _conv_dict(db, conv), "regidors": cons}

    return _cached(("consistori", conv_id), load)
