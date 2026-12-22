# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Census of a convocatoria loaded from a CSV already aggregated per mesa.

The file has one row per mesa (district, section, mesa, number of electors and, optionally, the
polling station: name and address, from which step 3 creates the convocatoria's col·legis). It
never contains elector-level data: a file with any personal column of `conoce_cens` is rejected
before reading its rows. The census belongs to the convocatoria and is loaded once.
"""

from __future__ import annotations

from sqlalchemy import func, insert, select

from elecgestio_api.db.models import CensoMesa
from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.domain.normalizacion import letra_mesa
from elecgestio_api.services import Ctx
from elecgestio_api.services.convocatorias import censo_cargado, get_conv
from elecgestio_api.services.csvio import read_rows

R_CENS = "censo_mesa"
MAX_FILES = 2000
MAX_ELECTORS = 100_000

CENS_CSV = ["dist", "secc", "mesa", "electores"]
CENS_OPCIONALS = [
    "cpro",
    "lmun",
    "nlocal",
    "nlocalb",
    "infadicional",
    "dirmesa1",
    "dirmesa2",
    "dirmesa3",
    "dirmesa4",
]
# Personal columns of conoce_cens: never accepted, not even to be ignored.
COLUMNES_PERSONALS = {
    "nie",
    "nombre",
    "ape1",
    "ape2",
    "domi1",
    "domi2",
    "domi3",
    "enti1",
    "enti2",
    "enti3",
    "cpostal",
    "cpron",
    "cnmun",
    "fnac",
    "sexo",
    "ident",
    "cpostam",
    "nia",
    "gesco",
    "norden",
    "nacionalidad",
    "intencionvoto",
    "exc",
}


def _capcalera(contenido: str) -> set[str]:
    first = contenido.lstrip("﻿").splitlines()[0] if contenido.strip() else ""
    sep = ";" if first.count(";") >= first.count(",") else ","
    return {h.strip().strip('"').lower() for h in first.split(sep)}


def _enter(valor: str, nom: str) -> int:
    try:
        n = int(valor)
    except TypeError, ValueError:
        raise InvalidData(f"{nom} ha de ser un número enter.") from None
    return n


def importar_cens(ctx: Ctx, conv_id: int, contenido: str, *, aplicar: bool) -> dict:
    """Validate (and, with ``aplicar``, load) the census of the convocatoria's process."""
    conv = get_conv(ctx, conv_id)
    personals = sorted(_capcalera(contenido) & COLUMNES_PERSONALS)
    if personals:
        raise InvalidData(
            "El fitxer té columnes amb dades personals d'electors. Només s'accepta el cens agregat per mesa.",
            detail={"columnes": personals},
        )
    ja = censo_cargado(ctx, conv.id)
    if ja:
        carregat = ctx.db.scalar(
            select(func.max(CensoMesa.fecha_carga)).where(CensoMesa.convocatoria_id == conv.id)
        )
        raise Conflict(
            f"El cens de {conv.codigo} ja està carregat ({ja} meses). La càrrega és definitiva: si cal "
            "corregir-lo, s'esborra la convocatòria i es torna a crear.",
            detail={"meses": ja, "data_carrega": carregat.isoformat() if carregat else None},
        )

    errores, filas, vistas = [], [], {}
    # id_proceso (old Kettle exports) is accepted and ignored
    files = read_rows(contenido, CENS_CSV, CENS_OPCIONALS, ignored=["id_proceso"], max_rows=MAX_FILES)
    for line, row in files:
        if "__error__" in row:
            errores.append({"linia": line, "error": row["__error__"]})
            continue
        try:
            dist, secc, mesa = row["dist"], row["secc"], row["mesa"]
            if not dist or not secc or not mesa or max(len(dist), len(secc), len(mesa)) > 20:
                raise InvalidData("Districte, secció i mesa són obligatoris (màxim 20 caràcters).")
            d, s = _enter(dist, "El districte"), _enter(secc, "La secció")
            if not (0 <= d <= 99 and 1 <= s <= 999):
                raise InvalidData("Districte (0-99) o secció (1-999) fora de rang.")
            m = letra_mesa(mesa)
            electores = _enter(row["electores"], "Electors")
            if not (0 <= electores <= MAX_ELECTORS):
                raise InvalidData(f"Electors fora de rang (0-{MAX_ELECTORS}).")
        except InvalidData as exc:
            errores.append({"linia": line, "error": exc.message})
            continue
        if (d, s, m) in vistas:
            errores.append(
                {"linia": line, "error": f"Mesa {d}-{s}-{m} repetida (també a la línia {vistas[(d, s, m)]})"}
            )
            continue
        vistas[(d, s, m)] = line
        filas.append(
            {
                "convocatoria_id": conv.id,
                "dist": dist,
                "secc": secc,
                "mesa": mesa,
                "electores": electores,
                **{c: (row.get(c) or None) and row[c][:255] for c in CENS_OPCIONALS},
            }
        )

    districtes: dict[int, dict] = {}
    for (d, _s, _m), f in zip(vistas, filas, strict=True):
        t = districtes.setdefault(d, {"districte": d, "meses": 0, "electors": 0})
        t["meses"] += 1
        t["electors"] += f["electores"]
    resum = {
        "files": len(filas) + len(errores),
        "errors": errores[:200],
        "aplicat": False,
        "amb_local": sum(1 for f in filas if f.get("nlocal") or f.get("nlocalb")),
        "meses": len(filas),
        "electors": sum(f["electores"] for f in filas),
        "districtes": [districtes[d] for d in sorted(districtes)],
    }
    if errores or not filas or not aplicar:
        if not filas and not errores:
            resum["errors"] = [{"linia": 1, "error": "El fitxer no té cap mesa."}]
        return resum

    ctx.db.execute(insert(CensoMesa), filas)
    ctx.audit(
        "IMPORTAR_CENS",
        R_CENS,
        id_recurso=str(conv.id),
        convocatoria_id=conv.id,
        valor_nuevo={"meses": resum["meses"], "electors": resum["electors"], "amb_local": resum["amb_local"]},
    )
    resum["aplicat"] = True
    return resum
