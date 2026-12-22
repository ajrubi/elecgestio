# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Migration of the Oracle `ELEC` data from CSV exports, step by step.

Five CSV files, one per Oracle table, with the Oracle column names as header. They are loaded one
at a time, in a fixed order (each step depends on the previous ones):

1. `opcions`               ← TBOPCIONS  (party catalogue)
2. `convocatories`         ← TBELECCIONS
3. `opcions_convocatoria`  ← TBELEOPC   (order, colour and historical results)
4. `meses`                 ← TBTAULES   (one row per mesa, with census, avanços, blancs, nuls)
5. `vots`                  ← TBVOTS     (votes per mesa and option)

Each step is validated against what is already in ElecGestió (including the steps applied before)
and shows a sample of the records it will add. It is applied in its own transaction, only if the
step's control (file vs database) gives 0 differences. The last applied step can be undone.
Oracle identifiers are kept as primary keys (R3).

The state is rebuilt from the audit trail: `MIGRACIO_PAS` pushes a step and `MIGRACIO_DESFER`
pops it. The ids of the parties and convocatories created are kept in the `MIGRACIO_PAS` row; the
rest of the migrated data hangs from those convocatories.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from sqlalchemy import bindparam, delete, func, insert, select, text
from sqlalchemy.exc import IntegrityError

from elecgestio_api import cache
from elecgestio_api.db.models import (
    Auditoria,
    Convocatoria,
    ConvocatoriaOpcion,
    Mesa,
    Opcion,
    ResultadoHistorico,
    TipoConvocatoria,
    VotoMesa,
)
from elecgestio_api.domain.colors import normalize_color
from elecgestio_api.domain.errors import Conflict, InvalidData, NotFound
from elecgestio_api.domain.estados import Estado
from elecgestio_api.domain.normalizacion import letra_mesa
from elecgestio_api.services import Ctx
from elecgestio_api.services.csvio import read_rows

R_MIGRACIO = "migracio"
ACCIO = "MIGRACIO"  # earlier one-shot migration (kept only to read old audit rows)
ACCIO_PAS = "MIGRACIO_PAS"
ACCIO_DESFER = "MIGRACIO_DESFER"
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 300_000
MAX_MOSTRA = 100
COLOR_DEFECTE = "#BDBDBD"
_CODIGO = re.compile(r"^[A-Za-z0-9_-]{1,20}$")

# file key → (required, optional, ignored) Oracle columns (lowercase), in step order
FITXERS: dict[str, tuple[list[str], list[str], list[str]]] = {
    "opcions": (["idopc", "siglas", "nombre", "color"], ["tipoopc", "entel", "important"], ["logo"]),
    "convocatories": (
        ["idconv", "idtipo", "codconv", "nombre", "fecha", "cerrada"],
        ["regidors", "horaavance1", "horaavance2", "horaavance3", "pleno", "notaspleno"],
        ["estado", "numopc", "id_proceso"],
    ),
    "opcions_convocatoria": (
        ["idconv", "idopc", "orden"],
        ["color", "regidors", "numvot", "porvot", "poresc"],
        [],
    ),
    "meses": (
        ["idtaula", "idconv", "distrito", "seccion", "mesa", "censo"],
        ["abierta", "comunicada", "avance1", "avance2", "avance3", "nulos", "blancos", "hora", "votstaula"],
        ["representante", "digito"],
    ),
    "vots": (["idtaula", "idopc", "vots"], ["idconv"], ["orden"]),
}
PASSOS: list[str] = list(FITXERS)
ORACLE = {
    "opcions": "TBOPCIONS",
    "convocatories": "TBELECCIONS",
    "opcions_convocatoria": "TBELEOPC",
    "meses": "TBTAULES",
    "vots": "TBVOTS",
}
# step control: fields compared between the file and the database after inserting
CAMPS_PAS: dict[str, tuple[str, ...]] = {
    "opcions": ("opcions", "actives", "principals"),
    "convocatories": ("convocatories", "vigents"),
    "opcions_convocatoria": ("opcions", "resultats"),
    "meses": ("meses", "cens", "avanc1", "avanc2", "avanc3", "blancs", "nuls", "total"),
    "vots": ("registres", "vots"),
}


# ------------------------------------------------------------------ value parsers (R1, R2)
class _Fila(Exception):
    """A wrong value in a row (message for the report)."""


def _bool(v: str | None) -> bool:
    """R2: -1 or 1 → true; 0, empty or NULL → false."""
    s = (v or "").strip().lower()
    if s in ("", "0", "null", "false", "no", "n"):
        return False
    if s in ("-1", "1", "true", "si", "sí", "s", "yes"):
        return True
    raise _Fila(f"Valor booleà no vàlid: {v!r}")


def _int(v: str | None, nom: str, *, defecte: int | None = 0, minim: int | None = 0) -> int | None:
    s = (v or "").strip()
    if s == "" or s.lower() == "null":
        return defecte
    try:
        n = int(Decimal(s.replace(",", ".")))
        if Decimal(s.replace(",", ".")) != n:
            raise ValueError
    except InvalidOperation, ValueError:
        raise _Fila(f"{nom}: ha de ser un enter ({v!r})") from None
    if minim is not None and n < minim:
        raise _Fila(f"{nom}: no pot ser menor que {minim}")
    return n


def _dec(v: str | None, nom: str) -> Decimal | None:
    s = (v or "").strip()
    if s == "" or s.lower() == "null":
        return None
    try:
        d = Decimal(s.replace(",", "."))
    except InvalidOperation:
        raise _Fila(f"{nom}: ha de ser un número ({v!r})") from None
    if not (Decimal("-999.9999") <= d <= Decimal("999.9999")):
        raise _Fila(f"{nom}: fora de rang")
    return d.quantize(Decimal("0.0001"))


_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%Y/%m/%d")


def _date(v: str | None, nom: str, *, obligatori: bool = True) -> date | None:
    s = (v or "").strip()
    if s == "" or s.lower() == "null":
        if obligatori:
            raise _Fila(f"{nom}: obligatòria")
        return None
    s = s.split(" ")[0].split("T")[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise _Fila(f"{nom}: data no vàlida ({v!r})")


def _time(v: str | None, nom: str) -> time | None:
    """R1: '13:00', '13:00:00', '13.00' or an Access date-time '30/12/1899 13:00:00' → TIME."""
    s = (v or "").strip()
    if s == "" or s.lower() == "null":
        return None
    part = next((p for p in reversed(s.replace("T", " ").split(" ")) if ":" in p or "." in p), s)
    part = part.replace(".", ":")
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(part, fmt).time()
        except ValueError:
            continue
    raise _Fila(f"{nom}: hora no vàlida ({v!r})")


def _clau_siglas(s: str) -> str:
    """Same comparison as utf8mb4_0900_ai_ci: without case nor accents."""
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().strip().casefold()


# ------------------------------------------------------------------ report
@dataclass
class _Informe:
    errors: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def error(self, fitxer: str, linia: int | None, missatge: str) -> None:
        self.errors.append({"fitxer": fitxer, "linia": linia, "error": missatge})


def _llegir(inf: _Informe, pas: str, contingut: str | None) -> list[tuple[int, dict]]:
    req, opt, ign = FITXERS[pas]
    if not contingut or not contingut.strip():
        inf.error(pas, None, f"Falta el fitxer de {ORACLE[pas]}.")
        return []
    try:
        files = read_rows(contingut, req, opt, ignored=ign, max_bytes=MAX_BYTES, max_rows=MAX_ROWS)
    except InvalidData as exc:
        det = exc.detail or {}
        extra = ""
        if det.get("falten") or det.get("desconegudes"):
            falten = ", ".join(det.get("falten") or []) or "—"
            desconegudes = ", ".join(det.get("desconegudes") or []) or "—"
            extra = f" Falten: {falten}. Desconegudes: {desconegudes}."
        inf.error(pas, None, exc.message + extra)
        return []
    bones = []
    for linia, row in files:
        if "__error__" in row:
            inf.error(pas, linia, row["__error__"])
        else:
            bones.append((linia, row))
    return bones


# ------------------------------------------------------------------ state (from the audit trail)
def _aplicats(ctx: Ctx) -> list[dict]:
    """Applied steps, in order (replay of MIGRACIO_PAS / MIGRACIO_DESFER)."""
    rows = ctx.db.execute(
        select(Auditoria.ts, Auditoria.usuario, Auditoria.accion, Auditoria.id_recurso, Auditoria.valor_nuevo)
        .where(Auditoria.accion.in_([ACCIO_PAS, ACCIO_DESFER]))
        .order_by(Auditoria.id)
    ).all()
    pila: list[dict] = []
    for r in rows:
        if r.accion == ACCIO_PAS:
            v = r.valor_nuevo or {}
            pila.append(
                {
                    "pas": r.id_recurso,
                    "data": r.ts.isoformat(),
                    "usuari": r.usuario,
                    "files": v.get("files", 0),
                    "ids": v.get("ids") or [],
                }
            )
        elif pila and pila[-1]["pas"] == r.id_recurso:
            pila.pop()
    return pila


def _antiga(ctx: Ctx) -> dict | None:
    """Earlier one-shot migration, if it was ever applied (then everything is done)."""
    row = ctx.db.execute(
        select(Auditoria.ts, Auditoria.usuario)
        .where(Auditoria.accion == ACCIO)
        .order_by(Auditoria.id)
        .limit(1)
    ).first()
    return {"data": row.ts.isoformat(), "usuari": row.usuario} if row else None


def _ids(pila: list[dict], pas: str) -> list[int]:
    return next((p["ids"] for p in pila if p["pas"] == pas), [])


def _seguent(pila: list[dict]) -> str | None:
    return PASSOS[len(pila)] if len(pila) < len(PASSOS) else None


def _codis(ctx: Ctx, conv_ids: list[int]) -> dict[int, str]:
    if not conv_ids:
        return {}
    return dict(
        ctx.db.execute(
            select(Convocatoria.id, Convocatoria.codigo).where(Convocatoria.id.in_(conv_ids))
        ).all()
    )


# ------------------------------------------------------------------ step validators
# Each returns {"taules": [(model, rows), ...], "mostra": [...], "origen": {key: {camp: n}}}.
def _pas_opcions(ctx: Ctx, inf: _Informe, files, pila) -> dict:
    ids_opcio_bd = set(ctx.db.scalars(select(Opcion.id)))
    siglas_actives_bd = {_clau_siglas(s) for s in ctx.db.scalars(select(Opcion.siglas).where(Opcion.activa))}
    opcions: dict[int, dict] = {}
    for linia, r in files:
        try:
            oid = _int(r["idopc"], "IDOPC", defecte=None, minim=1)
            if oid is None:
                raise _Fila("IDOPC obligatori")
            if oid in opcions:
                raise _Fila(f"IDOPC {oid} repetit")
            if oid in ids_opcio_bd:
                raise _Fila(f"IDOPC {oid} ja existeix al catàleg d'ElecGestió")
            nombre, siglas = r["nombre"].strip(), r["siglas"].strip()
            if not nombre or len(nombre) > 255 or not siglas or len(siglas) > 60:
                raise _Fila("NOMBRE (màx. 255) i SIGLAS (màx. 60) són obligatoris")
            clase = (r.get("tipoopc") or "P").strip().upper() or "P"
            if clase not in ("P", "N"):
                raise _Fila(f"TIPOOPC ha de ser P o N ({clase!r})")
            try:
                color = normalize_color(r["color"])
            except InvalidData:
                inf.avisos.append(
                    f"TBOPCIONS {oid} ({siglas}): color {r['color']!r} no vàlid → {COLOR_DEFECTE}"
                )
                color = COLOR_DEFECTE
            opcions[oid] = {
                "id": oid,
                "clase": clase,
                "nombre": nombre,
                "siglas": siglas,
                "entel": _int(r.get("entel"), "ENTEL"),
                "color": color,
                "principal": _bool(r.get("important")),
                "activa": True,
            }
        except _Fila as exc:
            inf.error("opcions", linia, str(exc))
    # active siglas must be unique: the option with the highest IDOPC keeps them active
    per_siglas: dict[str, list[int]] = defaultdict(list)
    for oid, o in opcions.items():
        per_siglas[_clau_siglas(o["siglas"])].append(oid)
    for clau, ids in per_siglas.items():
        ids.sort()
        actives = ids[-1:] if clau not in siglas_actives_bd else []
        for oid in ids:
            if oid not in actives:
                opcions[oid]["activa"] = False
        if len(ids) > 1 or clau in siglas_actives_bd:
            inf.avisos.append(
                f"Sigles «{opcions[ids[0]]['siglas']}» repetides (IDOPC {', '.join(map(str, ids))}): "
                + (
                    f"queda activa la {actives[0]}, la resta inactives."
                    if actives
                    else "ja n'hi ha una d'activa al catàleg; les migrades queden inactives."
                )
            )
    rows = list(opcions.values())
    return {
        "taules": [(Opcion, rows)],
        "mostra": rows,
        "origen": {
            None: {
                "opcions": len(rows),
                "actives": sum(o["activa"] for o in rows),
                "principals": sum(o["principal"] for o in rows),
            }
        },
        "ids": [o["id"] for o in rows],
    }


def _pas_convocatories(ctx: Ctx, inf: _Informe, files, pila) -> dict:
    tipus = {t.id for t in ctx.db.scalars(select(TipoConvocatoria))}
    convs_bd = ctx.db.execute(select(Convocatoria.id, Convocatoria.codigo, Convocatoria.vigente)).all()
    codis_bd = {c.codigo.lower() for c in convs_bd}
    ids_conv_bd = {c.id for c in convs_bd}
    vigent_bd = next((c.codigo for c in convs_bd if c.vigente), None)
    convs: dict[int, dict] = {}
    codis: set[str] = set()
    for linia, r in files:
        try:
            cid = _int(r["idconv"], "IDCONV", defecte=None, minim=1)
            if cid is None:
                raise _Fila("IDCONV obligatori")
            if cid in convs:
                raise _Fila(f"IDCONV {cid} repetit")
            if cid in ids_conv_bd:
                raise _Fila(f"IDCONV {cid} ja existeix a ElecGestió")
            tid = _int(r["idtipo"], "IDTIPO", defecte=None, minim=1)
            if tid not in tipus:
                raise _Fila(f"IDTIPO {r['idtipo']!r} desconegut")
            codigo = r["codconv"].strip()
            if not _CODIGO.match(codigo):
                raise _Fila("CODCONV: només lletres, números, guions i guions baixos (màx. 20)")
            if codigo.lower() in codis or codigo.lower() in codis_bd:
                raise _Fila(f"CODCONV {codigo} repetit o ja existent")
            nombre = r["nombre"].strip()
            if not nombre or len(nombre) > 255:
                raise _Fila("NOMBRE obligatori (màx. 255)")
            h1, h2, h3 = (_time(r.get(f"horaavance{i}"), f"HORAAVANCE{i}") for i in (1, 2, 3))
            if (h1 and h2 and h1 >= h2) or (h2 and h3 and h2 >= h3):
                raise _Fila("Les hores dels avanços han d'anar en ordre creixent")
            regidors = _int(r.get("regidors"), "REGIDORS", defecte=None)
            tancada = _bool(r["cerrada"])
            estat = Estado.TANCADA.value if tancada else Estado.OBERTA.value
            convs[cid] = {
                "id": cid,
                "tipo_id": tid,
                "codigo": codigo,
                "nombre": nombre,
                "fecha": _date(r["fecha"], "FECHA"),
                "estado_participacio": estat,
                "estado_escrutini": estat,
                "vigente": not tancada,
                "num_regidores": regidors or None,
                "num_avances": 3 if h3 else 2,
                "hora_avance1": h1,
                "hora_avance2": h2,
                "hora_avance3": h3,
                "fecha_pleno": _date(r.get("pleno"), "PLENO", obligatori=False),
                "notas": (r.get("notaspleno") or "").strip()[:1000] or None,
            }
            codis.add(codigo.lower())
        except _Fila as exc:
            inf.error("convocatories", linia, str(exc))
    vigents = [c["codigo"] for c in convs.values() if c["vigente"]]
    if len(vigents) > 1:
        inf.error(
            "convocatories", None, f"Com a màxim una convocatòria amb CERRADA = 0: {', '.join(vigents)}"
        )
    elif vigents and vigent_bd:
        inf.error(
            "convocatories",
            None,
            f"{vigents[0]} té CERRADA = 0, però la vigent ja és {vigent_bd}. Marca-la CERRADA = 1.",
        )
    rows = list(convs.values())
    return {
        "taules": [(Convocatoria, rows)],
        "mostra": rows,
        "origen": {None: {"convocatories": len(rows), "vigents": sum(c["vigente"] for c in rows)}},
        "ids": [c["id"] for c in rows],
    }


def _pas_opcions_convocatoria(ctx: Ctx, inf: _Informe, files, pila) -> dict:
    convs = set(_ids(pila, "convocatories"))
    ids_opcio_bd = set(ctx.db.scalars(select(Opcion.id)))
    conv_opc: dict[tuple[int, int], dict] = {}
    resultats: list[dict] = []
    mostra: list[dict] = []
    ordres: set[tuple[int, int]] = set()
    for linia, r in files:
        try:
            cid = _int(r["idconv"], "IDCONV", defecte=None)
            oid = _int(r["idopc"], "IDOPC", defecte=None)
            if cid not in convs:
                raise _Fila(f"IDCONV {cid} no és a les convocatòries migrades (TBELECCIONS)")
            if oid not in ids_opcio_bd:
                raise _Fila(f"IDOPC {oid} no és al catàleg de partits (TBOPCIONS)")
            if (cid, oid) in conv_opc:
                raise _Fila(f"Opció {oid} repetida a la convocatòria {cid}")
            orden = _int(r["orden"], "ORDEN", defecte=None, minim=1)
            if orden is None:
                raise _Fila("ORDEN obligatori")
            if (cid, orden) in ordres:
                raise _Fila(f"ORDEN {orden} repetit a la convocatòria {cid}")
            color = None
            if (r.get("color") or "").strip():
                try:
                    color = normalize_color(r["color"])
                except InvalidData:
                    inf.avisos.append(
                        f"TBELEOPC {cid}/{oid}: color {r['color']!r} no vàlid → color del catàleg"
                    )
            co = {"convocatoria_id": cid, "opcion_id": oid, "orden": orden, "color": color}
            res = {
                "regidores": _int(r.get("regidors"), "REGIDORS", defecte=None),
                "votos": _int(r.get("numvot"), "NUMVOT", defecte=None),
                "pct_votos": _dec(r.get("porvot"), "PORVOT"),
                "pct_escrutado": _dec(r.get("poresc"), "PORESC"),
            }
            co["regidores"] = res["regidores"]  # The seats of the open data (od_resultados)
            conv_opc[(cid, oid)] = co
            ordres.add((cid, orden))
            if any(v is not None for v in res.values()):
                resultats.append({"convocatoria_id": cid, "opcion_id": oid, **res})
            mostra.append({**co, **res})
        except _Fila as exc:
            inf.error("opcions_convocatoria", linia, str(exc))
    origen: dict = defaultdict(lambda: {"opcions": 0, "resultats": 0})
    for co in conv_opc.values():
        origen[co["convocatoria_id"]]["opcions"] += 1
    for res in resultats:
        origen[res["convocatoria_id"]]["resultats"] += 1
    return {
        "taules": [(ConvocatoriaOpcion, list(conv_opc.values())), (ResultadoHistorico, resultats)],
        "mostra": mostra,
        "origen": dict(origen),
    }


def _pas_meses(ctx: Ctx, inf: _Informe, files, pila) -> dict:
    convs = set(_ids(pila, "convocatories"))
    ids_mesa_bd = set(ctx.db.scalars(select(Mesa.id)))
    meses: dict[int, dict] = {}
    ubicacions: set[tuple[int, int, int, str]] = set()
    for linia, r in files:
        try:
            mid = _int(r["idtaula"], "IDTAULA", defecte=None, minim=1)
            if mid is None:
                raise _Fila("IDTAULA obligatori")
            if mid in meses or mid in ids_mesa_bd:
                raise _Fila(f"IDTAULA {mid} repetit o ja existent")
            cid = _int(r["idconv"], "IDCONV", defecte=None)
            if cid not in convs:
                raise _Fila(f"IDCONV {cid} no és a les convocatòries migrades (TBELECCIONS)")
            d = _int(r["distrito"], "DISTRITO", minim=1)
            s = _int(r["seccion"], "SECCION", minim=1)
            try:
                letra = letra_mesa(r["mesa"])
            except InvalidData:
                raise _Fila(f"MESA no vàlida ({r['mesa']!r})") from None
            if (cid, d, s, letra) in ubicacions:
                raise _Fila(f"Mesa {d}-{s}-{letra} repetida a la convocatòria {cid}")
            censo = _int(r["censo"], "CENSO")
            a1, a2, a3 = (_int(r.get(f"avance{i}"), f"AVANCE{i}") for i in (1, 2, 3))
            if (a2 and a2 < a1) or (a3 and a3 < a2):
                raise _Fila(f"Avanços en ordre incorrecte ({a1}, {a2}, {a3})")
            if max(a1, a2, a3) > censo:
                raise _Fila(f"Un avanç ({max(a1, a2, a3)}) supera el cens ({censo})")
            nulos, blancos = _int(r.get("nulos"), "NULOS"), _int(r.get("blancos"), "BLANCOS")
            total = _int(r.get("votstaula"), "VOTSTAULA")
            if total > censo:
                raise _Fila(f"VOTSTAULA ({total}) supera el cens ({censo})")
            meses[mid] = {
                "id": mid,
                "convocatoria_id": cid,
                "distrito": d,
                "seccion": s,
                "letra": letra,
                "colegio_id": None,  # historical col·legis are not migrated
                "censo": censo,
                "abierta": _bool(r.get("abierta")),
                "avance1": a1,
                "avance2": a2,
                "avance3": a3,
                "blancos": blancos,
                "nulos": nulos,
                "total_votos": total,
                "comunicada": _bool(r.get("comunicada")),
                "hora_comunicada": _time(r.get("hora"), "HORA"),
                "version": 0,
            }
            ubicacions.add((cid, d, s, letra))
        except _Fila as exc:
            inf.error("meses", linia, str(exc))
    origen: dict = defaultdict(lambda: dict.fromkeys(CAMPS_PAS["meses"], 0))
    for m in meses.values():
        t = origen[m["convocatoria_id"]]
        t["meses"] += 1
        t["cens"] += m["censo"]
        t["avanc1"] += m["avance1"]
        t["avanc2"] += m["avance2"]
        t["avanc3"] += m["avance3"]
        t["blancs"] += m["blancos"]
        t["nuls"] += m["nulos"]
        t["total"] += m["total_votos"]
    rows = list(meses.values())
    mostra = [{k: v for k, v in m.items() if k not in ("colegio_id", "version")} for m in rows[:MAX_MOSTRA]]
    return {"taules": [(Mesa, rows)], "mostra": mostra, "origen": dict(origen)}


def _pas_vots(ctx: Ctx, inf: _Informe, files, pila) -> dict:
    convs = _ids(pila, "convocatories")
    meses_bd = {
        m.id: m
        for m in ctx.db.execute(
            select(
                Mesa.id, Mesa.convocatoria_id, Mesa.comunicada, Mesa.total_votos, Mesa.blancos, Mesa.nulos
            ).where(Mesa.convocatoria_id.in_(convs or [-1]))
        )
    }
    conv_opc = {
        (c, o)
        for c, o in ctx.db.execute(
            select(ConvocatoriaOpcion.convocatoria_id, ConvocatoriaOpcion.opcion_id).where(
                ConvocatoriaOpcion.convocatoria_id.in_(convs or [-1])
            )
        )
    }
    vots: dict[tuple[int, int], dict] = {}
    for linia, r in files:
        try:
            mid = _int(r["idtaula"], "IDTAULA", defecte=None)
            oid = _int(r["idopc"], "IDOPC", defecte=None)
            if mid not in meses_bd:
                raise _Fila(f"IDTAULA {mid} no és a les meses migrades (TBTAULES)")
            cid = meses_bd[mid].convocatoria_id
            if r.get("idconv") and _int(r["idconv"], "IDCONV", defecte=None) != cid:
                raise _Fila(f"IDCONV no coincideix amb el de la mesa ({cid})")
            if (cid, oid) not in conv_opc:
                raise _Fila(f"L'opció {oid} no és a TBELEOPC per a la convocatòria {cid}")
            if (mid, oid) in vots:
                raise _Fila(f"Vots de l'opció {oid} repetits a la mesa {mid}")
            vots[(mid, oid)] = {
                "mesa_id": mid,
                "opcion_id": oid,
                "convocatoria_id": cid,
                "votos": _int(r["vots"], "VOTS"),
            }
        except _Fila as exc:
            inf.error("vots", linia, str(exc))

    # total of each scrutinised mesa = Σ votes + blancs + nuls (warning only: history is kept as it was)
    suma: Counter = Counter()
    for v in vots.values():
        suma[v["mesa_id"]] += v["votos"]
    descuadres = [
        m for m in meses_bd.values() if m.comunicada and m.total_votos != suma[m.id] + m.blancos + m.nulos
    ]
    if descuadres:
        inf.avisos.append(
            f"{len(descuadres)} meses escrutades amb VOTSTAULA diferent de vots + blancs + nuls "
            f"(es manté VOTSTAULA). Per exemple, IDTAULA {', '.join(str(m.id) for m in descuadres[:5])}."
        )
    origen: dict = defaultdict(lambda: {"registres": 0, "vots": 0})
    for v in vots.values():
        origen[v["convocatoria_id"]]["registres"] += 1
        origen[v["convocatoria_id"]]["vots"] += v["votos"]
    rows = list(vots.values())
    return {"taules": [(VotoMesa, rows)], "mostra": rows, "origen": dict(origen)}


_VALIDADORS = {
    "opcions": _pas_opcions,
    "convocatories": _pas_convocatories,
    "opcions_convocatoria": _pas_opcions_convocatoria,
    "meses": _pas_meses,
    "vots": _pas_vots,
}

# ------------------------------------------------------------------ step control (destination)
_SQL_PAS = {
    "opcions": "SELECT NULL AS clau, COUNT(*) AS opcions, COALESCE(SUM(activa), 0) AS actives, "
    "COALESCE(SUM(principal), 0) AS principals FROM opcion WHERE id IN :ids",
    "convocatories": "SELECT NULL AS clau, COUNT(*) AS convocatories, COALESCE(SUM(vigente), 0) AS vigents "
    "FROM convocatoria WHERE id IN :ids",
    "opcions_convocatoria": "SELECT c.id AS clau, "
    "(SELECT COUNT(*) FROM convocatoria_opcion o WHERE o.convocatoria_id = c.id) AS opcions, "
    "(SELECT COUNT(*) FROM resultado_historico r WHERE r.convocatoria_id = c.id) AS resultats "
    "FROM convocatoria c WHERE c.id IN :ids",
    "meses": "SELECT convocatoria_id AS clau, COUNT(*) AS meses, SUM(censo) AS cens, SUM(avance1) AS avanc1, "
    "SUM(avance2) AS avanc2, SUM(avance3) AS avanc3, SUM(blancos) AS blancs, SUM(nulos) AS nuls, "
    "SUM(total_votos) AS total FROM mesa WHERE convocatoria_id IN :ids GROUP BY convocatoria_id",
    "vots": "SELECT convocatoria_id AS clau, COUNT(*) AS registres, SUM(votos) AS vots "
    "FROM voto_mesa WHERE convocatoria_id IN :ids GROUP BY convocatoria_id",
}


def _desti(ctx: Ctx, pas: str, ids: list[int]) -> dict:
    sql = text(_SQL_PAS[pas]).bindparams(bindparam("ids", expanding=True))
    return {
        row["clau"]: {k: int(row[k] or 0) for k in CAMPS_PAS[pas]}
        for row in ctx.db.execute(sql, {"ids": ids or [-1]}).mappings()
    }


def _controls(pas: str, origen: dict, desti: dict | None, codis: dict[int, str]) -> list[dict]:
    out = []
    claus = sorted(set(origen) | set(desti or {}), key=lambda k: (k is not None, k or 0))
    buit = dict.fromkeys(CAMPS_PAS[pas], 0)
    for k in claus:
        o = origen.get(k, buit)
        fila = {"id": k, "codi": "Total" if k is None else codis.get(k, str(k)), **o, "diferencies": None}
        if desti is not None:
            d = desti.get(k, buit)
            fila["diferencies"] = {c: d[c] - o[c] for c in CAMPS_PAS[pas]}
        out.append(fila)
    return out


def _json(v):
    if isinstance(v, (date, time)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    return v


# ------------------------------------------------------------------ public operations
def _comprova_torn(ctx: Ctx, pas: str) -> list[dict]:
    if pas not in FITXERS:
        raise NotFound(f"Pas de migració desconegut: {pas}")
    antiga = _antiga(ctx)
    if antiga:
        raise Conflict(
            f"La migració ja es va aplicar el {antiga['data'][:16].replace('T', ' ')} ({antiga['usuari']}).",
            detail=antiga,
        )
    pila = _aplicats(ctx)
    seguent = _seguent(pila)
    if seguent is None:
        raise Conflict("La migració ja està completa: s'han aplicat els cinc passos.")
    if pas != seguent:
        n = PASSOS.index(seguent) + 1
        raise Conflict(f"Ara toca el pas {n} ({ORACLE[seguent]}). Els passos es fan en ordre.")
    return pila


def migrar_pas(ctx: Ctx, pas: str, contingut: str | None, *, aplicar: bool) -> dict:
    """Validate one step's CSV file and, with ``aplicar``, load it (one transaction, control at 0)."""
    pila = _comprova_torn(ctx, pas)
    inf = _Informe()
    files = _llegir(inf, pas, contingut)
    res = _VALIDADORS[pas](ctx, inf, files, pila)
    conv_ids = _ids(pila, "convocatories") if pas != "convocatories" else res["ids"]
    codis = _codis(ctx, _ids(pila, "convocatories"))
    if pas == "convocatories":
        codis = {c["id"]: c["codigo"] for c in res["mostra"]}
    taula_principal = res["taules"][0][1]
    resum = {
        "pas": pas,
        "taula": ORACLE[pas],
        "aplicat": False,
        "errors": inf.errors[:500],
        "total_errors": len(inf.errors),
        "avisos": inf.avisos[:200],
        "files": len(taula_principal),
        "files_extra": {"resultats_historics": len(res["taules"][1][1])} if len(res["taules"]) > 1 else {},
        "mostra": [{k: _json(v) for k, v in fila.items()} for fila in res["mostra"][:MAX_MOSTRA]],
        "camps": list(CAMPS_PAS[pas]),
        "controls": _controls(pas, res["origen"], None, codis),
    }
    if inf.errors or not aplicar:
        return resum
    if not taula_principal:
        raise InvalidData(f"El fitxer de {ORACLE[pas]} no té cap fila.")

    db = ctx.db
    try:
        with db.begin_nested():
            for model, rows in res["taules"]:
                for i in range(0, len(rows), 2000):
                    db.execute(insert(model.__table__), rows[i : i + 2000])
    except IntegrityError as exc:
        raise Conflict(f"No s'ha pogut aplicar el pas: {exc.orig}") from None

    ids_control = res.get("ids") if pas in ("opcions", "convocatories") else conv_ids
    controls = _controls(pas, res["origen"], _desti(ctx, pas, ids_control), codis)
    resum["controls"] = controls
    if any(v for c in controls for v in c["diferencies"].values()):
        raise Conflict(
            "La conciliació fitxer/BD del pas no quadra: no s'ha aplicat res.", detail={"controls": controls}
        )
    nou = {"pas": pas, "files": len(taula_principal), "avisos": len(inf.avisos)}
    if "ids" in res:
        nou["ids"] = res["ids"]
    if resum["files_extra"]:
        nou.update(resum["files_extra"])
    ctx.audit(ACCIO_PAS, R_MIGRACIO, id_recurso=pas, valor_nuevo=nou)
    cache.invalidate_public(None)
    resum["aplicat"] = True
    return resum


def desfer_pas(ctx: Ctx, pas: str) -> dict:
    """Undo the last applied step: delete only what it created."""
    if pas not in FITXERS:
        raise NotFound(f"Pas de migració desconegut: {pas}")
    if _antiga(ctx):
        raise Conflict(
            "La migració es va fer d'una sola vegada (versió anterior) i no es pot desfer per passos."
        )
    pila = _aplicats(ctx)
    if not pila or pila[-1]["pas"] != pas:
        ultim = pila[-1]["pas"] if pila else None
        raise Conflict(
            "Només es pot desfer l'últim pas aplicat"
            + (f" ({ORACLE[ultim]})." if ultim else ": encara no se n'ha aplicat cap.")
        )
    convs = _ids(pila, "convocatories")
    db = ctx.db
    esborrats = 0
    try:
        with db.begin_nested():
            if pas == "vots":
                esborrats = db.execute(delete(VotoMesa).where(VotoMesa.convocatoria_id.in_(convs))).rowcount
            elif pas == "meses":
                esborrats = db.execute(delete(Mesa).where(Mesa.convocatoria_id.in_(convs))).rowcount
            elif pas == "opcions_convocatoria":
                db.execute(delete(ResultadoHistorico).where(ResultadoHistorico.convocatoria_id.in_(convs)))
                esborrats = db.execute(
                    delete(ConvocatoriaOpcion).where(ConvocatoriaOpcion.convocatoria_id.in_(convs))
                ).rowcount
            elif pas == "convocatories":
                esborrats = db.execute(delete(Convocatoria).where(Convocatoria.id.in_(convs))).rowcount
            else:
                esborrats = db.execute(delete(Opcion).where(Opcion.id.in_(_ids(pila, "opcions")))).rowcount
    except IntegrityError:
        raise Conflict(
            f"No es pot desfer el pas de {ORACLE[pas]}: hi ha dades noves d'ElecGestió que en depenen "
            "(per exemple, un partit migrat a la llista d'una convocatòria nova)."
        ) from None
    ctx.audit(ACCIO_DESFER, R_MIGRACIO, id_recurso=pas, valor_anterior={"pas": pas, "files": esborrats})
    cache.invalidate_public(None)
    return {"pas": pas, "esborrats": esborrats, **estat(ctx)}


_SQL_FINAL = text(
    """
    SELECT c.id, c.codigo AS codi,
           (SELECT COUNT(*) FROM mesa m WHERE m.convocatoria_id = c.id) AS meses,
           (SELECT COALESCE(SUM(censo), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS cens,
           (SELECT COALESCE(SUM(avance1), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS avanc1,
           (SELECT COALESCE(SUM(avance2), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS avanc2,
           (SELECT COALESCE(SUM(avance3), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS avanc3,
           (SELECT COALESCE(SUM(nulos), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS nuls,
           (SELECT COALESCE(SUM(blancos), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS blancs,
           (SELECT COALESCE(SUM(total_votos), 0) FROM mesa m WHERE m.convocatoria_id = c.id) AS total,
           (SELECT COALESCE(SUM(votos), 0) FROM voto_mesa v WHERE v.convocatoria_id = c.id) AS vots,
           (SELECT COUNT(*) FROM convocatoria_opcion o WHERE o.convocatoria_id = c.id) AS opcions
    FROM convocatoria c WHERE c.id IN :ids ORDER BY c.fecha, c.id
    """
).bindparams(bindparam("ids", expanding=True))
CAMPS_FINAL = ("meses", "cens", "avanc1", "avanc2", "avanc3", "nuls", "blancs", "total", "vots", "opcions")


def conciliacio(ctx: Ctx, conv_ids: list[int]) -> list[dict]:
    """Figures of the migrated convocatories read from the database (with participation %)."""
    if not conv_ids:
        return []
    out = []
    for row in ctx.db.execute(_SQL_FINAL, {"ids": conv_ids}).mappings():
        fila = {"id": row["id"], "codi": row["codi"], **{k: int(row[k]) for k in CAMPS_FINAL}}
        fila["participacio"] = round(fila["total"] * 100 / fila["cens"], 2) if fila["cens"] else None
        out.append(fila)
    return out


def ja_aplicada(ctx: Ctx) -> dict | None:
    """Date and user of the completion (five steps applied, or the old one-shot migration)."""
    antiga = _antiga(ctx)
    if antiga:
        return antiga
    pila = _aplicats(ctx)
    if len(pila) == len(PASSOS):
        return {"data": pila[-1]["data"], "usuari": pila[-1]["usuari"]}
    return None


def estat(ctx: Ctx) -> dict:
    antiga = _antiga(ctx)
    pila = [] if antiga else _aplicats(ctx)
    per_pas = {p["pas"]: p for p in pila}
    seguent = None if antiga else _seguent(pila)
    return {
        "aplicada": ja_aplicada(ctx),
        "seguent": seguent,
        "pot_desfer": pila[-1]["pas"] if pila else None,
        "fitxers": [
            {
                "clau": k,
                "taula": ORACLE[k],
                "ordre": i + 1,
                "obligatories": r,
                "opcionals": o,
                "ignorades": ig,
                "aplicat": (
                    {"data": per_pas[k]["data"], "usuari": per_pas[k]["usuari"], "files": per_pas[k]["files"]}
                    if k in per_pas
                    else (
                        {"data": antiga["data"], "usuari": antiga["usuari"], "files": None}
                        if antiga
                        else None
                    )
                ),
            }
            for i, (k, (r, o, ig)) in enumerate(FITXERS.items())
        ],
        "conciliacio": conciliacio(ctx, _ids(pila, "convocatories")),
        "convocatories": db_count(ctx, Convocatoria),
        "opcions": db_count(ctx, Opcion),
    }


def db_count(ctx: Ctx, model) -> int:
    return ctx.db.scalar(select(func.count()).select_from(model)) or 0
