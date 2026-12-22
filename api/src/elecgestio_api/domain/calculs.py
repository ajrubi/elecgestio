# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Indicators of the public area and the open data, with the same criteria as the portal.

| Indicador                 | Càlcul                                                                  |
|---------------------------|-------------------------------------------------------------------------|
| Total de vots             | Σ partits + blancs + nuls (meses escrutades)                            |
| Vots a candidatures       | Σ partits                                                               |
| Vots vàlids               | Σ partits + blancs: base del % de cada candidatura (LOREG)             |
| Participació              | Total de vots / cens de les meses escrutades                            |
| Abstenció                 | 1 − participació (en vots: cens escrutat − total)                       |
| % de l'avanç N            | Σ avanç N / cens de les meses que l'han informat (i nº de meses)        |
| % escrutat                | Meses escrutades / total de meses, i cens escrutat / cens total         |

Pure functions over plain rows, so they can be tested with hand-built cases and aggregated by any
territorial scope (convocatòria, districte, secció, mesa, col·legi).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class MesaCalc:
    id: int
    distrito: int
    seccion: int
    letra: str
    colegio_id: int | None
    censo: int
    abierta: bool
    avances: tuple[int, int, int]
    blancos: int
    nulos: int
    total_votos: int
    comunicada: bool
    votos: dict[int, int] = field(default_factory=dict)  # opcion_id → votes
    hora_comunicada: str | None = None

    @property
    def votos_partidos(self) -> int:
        return sum(self.votos.values())


def pct(part: float, total: float) -> float | None:
    """Percentage with 2 decimals, or None when the base is 0 (nothing to show yet)."""
    return round(100 * part / total, 2) if total else None


def escrutini(meses: Iterable[MesaCalc]) -> dict:
    meses = list(meses)
    fetes = [m for m in meses if m.comunicada]
    cens = sum(m.censo for m in meses)
    cens_esc = sum(m.censo for m in fetes)
    partits = sum(m.votos_partidos for m in fetes)
    blancs = sum(m.blancos for m in fetes)
    nuls = sum(m.nulos for m in fetes)
    total = partits + blancs + nuls
    participacio = pct(total, cens_esc)
    return {
        "meses": len(meses),
        "meses_escrutades": len(fetes),
        "pct_escrutat_meses": pct(len(fetes), len(meses)),
        "cens": cens,
        "cens_escrutat": cens_esc,
        "pct_escrutat_cens": pct(cens_esc, cens),
        "total_vots": total,
        "vots_candidatures": partits,
        "blancs": blancs,
        "nuls": nuls,
        "vots_valids": partits + blancs,
        "participacio": participacio,
        "abstencio": None if participacio is None else round(100 - participacio, 2),
        "abstencio_vots": cens_esc - total,
    }


def resultats(meses: Iterable[MesaCalc], partits: list[dict]) -> list[dict]:
    """Votes and % over valid votes of each party, from scrutinised mesas. Ordered by votes."""
    fetes = [m for m in meses if m.comunicada]
    valids = sum(m.votos_partidos + m.blancos for m in fetes)
    out = []
    for p in partits:
        vots = sum(m.votos.get(p["opcion_id"], 0) for m in fetes)
        out.append({**p, "vots": vots, "pct_valids": pct(vots, valids)})
    return sorted(out, key=lambda r: (-r["vots"], r["entel"]))


def avancos(meses: Iterable[MesaCalc], num_avances: int) -> list[dict]:
    meses = list(meses)
    out = []
    for i in range(num_avances):
        informades = [m for m in meses if m.avances[i] > 0]
        votants = sum(m.avances[i] for m in informades)
        cens = sum(m.censo for m in informades)
        out.append(
            {
                "avanc": i + 1,
                "meses": len(meses),
                "meses_informades": len(informades),
                "votants": votants,
                "cens_informades": cens,
                "pct": pct(votants, cens),
            }
        )
    return out
