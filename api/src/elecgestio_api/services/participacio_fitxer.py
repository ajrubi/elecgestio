# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Participació of a convocatòria loaded from a CSV or Excel file.

Same structure as the participació screen, one row per mesa: Districte, Secció, Mesa (mandatory),
Acta de constitució (Sí/No), Primer/Segon/Tercer avanç and, optionally, the hour of each of them.
Other columns (Lletres, Col·legi, Cens…) are ignored; Cens is only compared (a warning).

- Only with the participació module in PROVES or OBERTA (like the screen).
- All or nothing: every row is validated (participació rules against the mesa's census in ElecGestió) and
  nothing is written if any row is wrong. Mesas not in the file are not touched; a column that is
  not in the file does not change that field.
- Hours: the file's hour or, when missing, the default hour (constitució) and the
  convocatòria's hour (advances). Without constitució or advance, its hour is empty.
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import re
import unicodedata
from datetime import datetime, time

from sqlalchemy import select

from elecgestio_api import cache
from elecgestio_api.db.models import Convocatoria, Mesa
from elecgestio_api.domain import participacio as reglas
from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.domain.estados import ESTADOS_CON_ENTRADA, Modulo, estado_de
from elecgestio_api.domain.normalizacion import letra_mesa
from elecgestio_api.services import Ctx
from elecgestio_api.services.convocatorias import get_conv

ACCIO = "IMPORTAR_PARTICIPACIO"
R_CONV = "convocatoria"
MAX_BYTES = 1024 * 1024
MAX_FILES = 5000
MAX_MOSTRA = 100
HORA_DEFECTE = time(9, 0)

# field → accepted headers, already normalised (lowercase, without accents nor punctuation)
COLUMNES: dict[str, tuple[str, ...]] = {
    "districte": ("districte", "distrito", "dist", "district"),
    "seccio": ("seccio", "seccion", "secc", "seccio censal"),
    "mesa": ("mesa", "lletra", "letra", "lletra mesa"),
    "cens": ("cens", "censo", "electors", "electores"),
    "oberta": (
        "acta de constitucio",
        "acta constitucio",
        "constitucio",
        "constituida",
        "mesa constituida",
        "oberta",
        "abierta",
        "mesa oberta",
    ),
    "avanc1": ("primer avanc", "avanc 1", "avanc1", "1r avanc", "avance 1", "avance1", "primer avance"),
    "avanc2": ("segon avanc", "avanc 2", "avanc2", "2n avanc", "avance 2", "avance2", "segundo avance"),
    "avanc3": ("tercer avanc", "avanc 3", "avanc3", "3r avanc", "avance 3", "avance3", "tercer avance"),
    "hora_constitucio": (
        "hora de constitucio",
        "hora constitucio",
        "hora acta de constitucio",
        "hora constitucion",
    ),
    "hora_avanc1": ("hora primer avanc", "hora avanc 1", "hora avanc1", "hora 1r avanc", "hora avance 1"),
    "hora_avanc2": ("hora segon avanc", "hora avanc 2", "hora avanc2", "hora 2n avanc", "hora avance 2"),
    "hora_avanc3": ("hora tercer avanc", "hora avanc 3", "hora avanc3", "hora 3r avanc", "hora avance 3"),
}
OBLIGATORIES = ("districte", "seccio", "mesa")
_ALIES = {alies: camp for camp, llista in COLUMNES.items() for alies in llista}
_SI = {"si", "s", "x", "1", "-1", "true", "yes", "oberta", "constituida"}
_NO = {"no", "n", "0", "", "false", "tancada"}


class _Fila(Exception):
    """A wrong value in a row (message for the report)."""


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


# ------------------------------------------------------------------ reading
def _cela(v) -> str:
    """An Excel or CSV cell as text: whole numbers without decimals, times as HH:MM."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime):
        return v.strftime("%H:%M")
    if isinstance(v, time):
        return v.strftime("%H:%M")
    return str(v).strip()


def _files_csv(text: str) -> list[list[str]]:
    mostra = text[:4096]
    delim = ";" if mostra.count(";") >= mostra.count(",") else ","
    return [[c.strip() for c in fila] for fila in csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=delim)]


def _files_xlsx(dades: bytes) -> list[list[str]]:
    from openpyxl import load_workbook  # only for Excel files

    try:
        llibre = load_workbook(io.BytesIO(dades), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - any parse error is a wrong file
        raise InvalidData("No s'ha pogut llegir el fitxer Excel (.xlsx).") from exc
    try:
        full = llibre.worksheets[0]
        return [[_cela(c) for c in fila] for fila in full.iter_rows(values_only=True, max_row=MAX_FILES + 50)]
    finally:
        llibre.close()


def llegir(nom: str, contingut: str | None, xlsx: str | None) -> tuple[list[tuple[int, dict]], list[str]]:
    """Rows of the file as {field: text} with their line number, and the ignored columns."""
    if xlsx:
        try:
            dades = base64.b64decode(xlsx, validate=True)
        except binascii.Error, ValueError:
            raise InvalidData("El fitxer Excel no ha arribat bé (base64 no vàlid).") from None
        if len(dades) > MAX_BYTES:
            raise InvalidData("El fitxer és massa gran (màxim 1 MB).")
        files = _files_xlsx(dades)
    elif contingut and contingut.strip():
        if len(contingut.encode()) > MAX_BYTES:
            raise InvalidData("El fitxer és massa gran (màxim 1 MB).")
        files = _files_csv(contingut)
    else:
        raise InvalidData(f"El fitxer {nom or ''} és buit.".replace("  ", " "))

    # header: the first row that is not empty
    inici = next((i for i, f in enumerate(files) if any(c for c in f)), None)
    if inici is None:
        raise InvalidData("El fitxer és buit.")
    capcalera = files[inici]
    camps: dict[int, str] = {}
    ignorades: list[str] = []
    for i, nom_col in enumerate(capcalera):
        camp = _ALIES.get(_norm(nom_col))
        if camp and camp not in camps.values():
            camps[i] = camp
        elif nom_col.strip():
            ignorades.append(nom_col.strip())
    falten = [c for c in OBLIGATORIES if c not in camps.values()]
    if falten:
        raise InvalidData(
            f"Falten columnes obligatòries: {', '.join(falten)}. "
            "La capçalera ha de tenir Districte, Secció i Mesa.",
            detail={"falten": falten, "capcalera": capcalera[:30]},
        )
    out = []
    for n, fila in enumerate(files[inici + 1 :], start=inici + 2):
        if not any(c for c in fila):
            continue
        out.append((n, {camp: (fila[i] if i < len(fila) else "") for i, camp in camps.items()}))
    if len(out) > MAX_FILES:
        raise InvalidData(f"Massa files (màxim {MAX_FILES}).")
    return out, ignorades


# ------------------------------------------------------------------ values
def _enter(v: str, nom: str) -> int:
    s = (v or "").strip().replace(".", "").replace(" ", "")
    if s == "":
        return 0
    if not re.fullmatch(r"\d+", s):
        raise _Fila(f"{nom}: ha de ser un enter no negatiu ({v!r})")
    return int(s)


def _bool(v: str) -> bool:
    s = _norm(v)
    if s in _SI:
        return True
    if s in _NO:
        return False
    raise _Fila(f"Acta de constitució: ha de ser Sí o No ({v!r})")


def _hora(v: str, nom: str) -> time | None:
    s = (v or "").strip()
    if not s:
        return None
    part = s.replace("T", " ").split(" ")[-1].replace(".", ":").replace("h", ":").rstrip(":")
    for fmt in ("%H:%M:%S", "%H:%M", "%H"):
        try:
            return datetime.strptime(part, fmt).time()
        except ValueError:
            continue
    raise _Fila(f"{nom}: hora no vàlida ({v!r})")


# ------------------------------------------------------------------ import
def importar(
    ctx: Ctx,
    conv_id: int,
    *,
    nom: str,
    contingut: str | None,
    xlsx: str | None,
    hora_constitucio: time | None,
    aplicar: bool,
) -> dict:
    """Validate the file and, with ``aplicar``, load it in one transaction (all or nothing)."""
    conv: Convocatoria = get_conv(ctx, conv_id, lock=aplicar)
    estat = estado_de(conv, Modulo.PARTICIPACIO)
    if estat not in ESTADOS_CON_ENTRADA:
        raise Conflict(
            f"El mòdul de participació està en {estat.value}: passa'l a PROVES per poder carregar dades.",
            detail={"codi": "MODUL_NO_OBERT", "modul": Modulo.PARTICIPACIO.value, "estat": estat.value},
        )
    defecte = hora_constitucio or HORA_DEFECTE
    files, ignorades = llegir(nom, contingut, xlsx)
    present = set(files[0][1]) if files else set()

    q = select(Mesa).where(Mesa.convocatoria_id == conv.id)
    if aplicar:
        q = q.with_for_update()
    meses = {(m.distrito, m.seccion, m.letra): m for m in ctx.db.scalars(q)}
    hores_conv = {1: conv.hora_avance1, 2: conv.hora_avance2, 3: conv.hora_avance3}

    errors: list[dict] = []
    avisos: list[str] = []
    vistes: dict[tuple, int] = {}
    nous: list[tuple[Mesa, dict]] = []
    sense_hora: set[str] = set()
    for linia, r in files:
        try:
            d = _enter(r["districte"], "Districte")
            s = _enter(r["seccio"], "Secció")
            try:
                letra = letra_mesa(r["mesa"])
            except InvalidData:
                raise _Fila(f"Mesa no vàlida ({r['mesa']!r})") from None
            clau = (d, s, letra)
            codi = f"{d}-{s}-{letra}"
            if clau in vistes:
                raise _Fila(f"Mesa {codi} repetida (ja és a la línia {vistes[clau]})")
            vistes[clau] = linia
            mesa = meses.get(clau)
            if mesa is None:
                raise _Fila(f"No hi ha cap mesa {codi} a la convocatòria {conv.codigo}")

            oberta = _bool(r["oberta"]) if "oberta" in present else bool(mesa.abierta)
            av = {
                n: _enter(r[f"avanc{n}"], f"Avanç {n}")
                if f"avanc{n}" in present
                else getattr(mesa, f"avance{n}")
                for n in (1, 2, 3)
            }
            try:
                ok = reglas.validar(mesa.censo, conv.num_avances, av[1], av[2], av[3])
            except InvalidData as exc:
                raise _Fila(" ".join((exc.detail or {}).get("errors") or [exc.message])) from None
            av = {1: ok.avanc1, 2: ok.avanc2, 3: ok.avanc3}

            if "cens" in present and (r["cens"] or "").strip():
                cens = _enter(r["cens"], "Cens")
                if cens != mesa.censo:
                    avisos.append(
                        f"Línia {linia}, mesa {codi}: cens del fitxer {cens}, a ElecGestió {mesa.censo}."
                    )

            nou: dict = {"abierta": oberta}
            if "oberta" in present or "hora_constitucio" in present:
                h = _hora(r.get("hora_constitucio", ""), "Hora de constitució")
                if oberta and h is None:
                    h = mesa.hora_constitucion if "oberta" not in present and mesa.abierta else defecte
                    sense_hora.add("constitució")
                nou["hora_constitucion"] = h if oberta else None
            for n in (1, 2, 3):
                nou[f"avance{n}"] = av[n]
                if f"avanc{n}" in present or f"hora_avanc{n}" in present:
                    h = _hora(r.get(f"hora_avanc{n}", ""), f"Hora avanç {n}")
                    if av[n] > 0 and h is None:
                        h = hores_conv[n]
                        sense_hora.add(f"avanç {n}")
                    nou[f"hora_avance{n}"] = h if av[n] > 0 else None
            nous.append((mesa, nou))
        except _Fila as exc:
            errors.append({"linia": linia, "error": str(exc)})

    if sense_hora:
        avisos.insert(
            0,
            "Files sense hora de " + ", ".join(sorted(sense_hora)) + ": constitució a les "
            f"{defecte.strftime('%H:%M')} i avanços a l'hora de la convocatòria.",
        )
    canviades = [(m, n) for m, n in nous if any(getattr(m, k) != v for k, v in n.items())]
    suma = {f"avanc{i}": sum(n[f"avance{i}"] for _, n in nous) for i in (1, 2, 3)}

    def _h(t):
        return t.strftime("%H:%M") if t else None

    resum = {
        "aplicat": False,
        "errors": errors[:500],
        "total_errors": len(errors),
        "avisos": avisos[:200],
        "columnes_ignorades": ignorades,
        "meses": len(nous),
        "meses_convocatoria": len(meses),
        "canviades": len(canviades),
        "constituides": sum(1 for _, n in nous if n["abierta"]),
        "suma": suma,
        "num_avances": conv.num_avances,
        "mostra": [
            {
                "mesa": f"{m.distrito}-{m.seccion}-{m.letra}",
                "cens": m.censo,
                "oberta": n["abierta"],
                "hora_constitucio": _h(n.get("hora_constitucion", m.hora_constitucion)),
                **{f"avanc{i}": n[f"avance{i}"] for i in (1, 2, 3)},
                **{
                    f"hora_avanc{i}": _h(n.get(f"hora_avance{i}", getattr(m, f"hora_avance{i}")))
                    for i in (1, 2, 3)
                },
            }
            for m, n in nous[:MAX_MOSTRA]
        ],
    }
    if errors or not aplicar:
        return resum
    if not nous:
        raise InvalidData("El fitxer no té cap mesa.")

    for mesa, nou in canviades:
        for k, v in nou.items():
            setattr(mesa, k, v)
    ctx.db.flush()  # the ORM bumps the version of every changed mesa
    ctx.audit(
        ACCIO,
        R_CONV,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_nuevo={
            "fitxer": (nom or "")[:200],
            "meses": len(nous),
            "canviades": len(canviades),
            "constituides": resum["constituides"],
            "suma": suma,
            "mesa_ids": [m.id for m, _ in canviades][:500],
        },
    )
    cache.invalidate_public(conv.id)
    resum["aplicat"] = True
    return resum
