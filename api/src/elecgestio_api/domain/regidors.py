# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Seats of the municipal council by D'Hondt (LOREG arts. 179, 180 and 163.1).

- Threshold: only candidatures with at least 5 % of the valid votes of the municipality take part.
  Valid votes = votes to candidatures + blank votes (null votes do not count).
- Each seat goes to the highest quotient votes / (seats already won + 1).
- Tie of quotients: the candidature with more total votes. If they also have the same votes the law
  orders a draw: the application does not draw lots, it leaves those seats «pending draw» and says
  between whom (if there are seats for all of them, each one gets one and there is no draw).

Exact arithmetic (fractions): no rounding decides a seat. No I/O here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

LLINDAR_PCT = 5


@dataclass
class Repartiment:
    total: int
    vots_valids: int
    llindar_vots: int
    """Minimum votes to pass the threshold (5 % of the valid votes, rounded up)."""
    regidors: dict[int, int]
    elegibles: set[int]
    sorteig: dict | None = None
    """``{"regidors": k, "opcions": [ids]}`` when k seats depend on a draw between those options."""
    darrer: dict | None = None
    """Last seat given: ``{"opcio": id, "regidor": n, "quocient": float}``."""
    seguent: dict | None = None
    """The candidature that would take the last seat: ``{"opcio", "quocient", "vots_falten"}``."""
    ordre: list[int] = field(default_factory=list)
    """Who got each seat, in order (seat 1, 2…)."""

    @property
    def majoria(self) -> int:
        return self.total // 2 + 1

    @property
    def assignats(self) -> int:
        return sum(self.regidors.values())


def llindar(vots_valids: int, pct: int = LLINDAR_PCT) -> int:
    """Votes needed to reach pct % of the valid votes (at least 1)."""
    return max(1, -(-vots_valids * pct // 100))


def reparteix(vots: dict[int, int], vots_valids: int, total: int, pct: int = LLINDAR_PCT) -> Repartiment:
    """Share ``total`` seats among the options of ``vots`` (opcion_id → votes)."""
    minim = llindar(vots_valids, pct)
    elegibles = {o for o, v in vots.items() if v > 0 and v >= minim} if vots_valids > 0 else set()
    r = Repartiment(
        total=total,
        vots_valids=vots_valids,
        llindar_vots=minim,
        regidors=dict.fromkeys(vots, 0),
        elegibles=elegibles,
    )
    if not elegibles or total <= 0:
        return r

    def q(o: int) -> Fraction:
        return Fraction(vots[o], r.regidors[o] + 1)

    while r.assignats < total:
        millor = max(q(o) for o in elegibles)
        empatats = [o for o in elegibles if q(o) == millor]
        if len(empatats) > 1:
            mes_vots = max(vots[o] for o in empatats)
            empatats = [o for o in empatats if vots[o] == mes_vots]
        queden = total - r.assignats
        if len(empatats) > queden:
            r.sorteig = {"regidors": queden, "opcions": sorted(empatats), "quocient": float(millor)}
            break
        for o in sorted(empatats):
            r.regidors[o] += 1
            r.ordre.append(o)
            r.darrer = {"opcio": o, "regidor": r.assignats, "quocient": float(millor)}

    if r.darrer and not r.sorteig:
        d = r.darrer["opcio"]
        q_darrer = Fraction(vots[d], r.regidors[d])  # quotient that won the last seat
        altres = [o for o in vots if o != d and vots[o] > 0]
        if altres:
            # the next quotient of every other candidature (also those below the threshold, which
            # would need to pass it): the highest is the one closest to the last seat
            s = max(altres, key=lambda o: (Fraction(vots[o], r.regidors[o] + 1), vots[o]))
            n = r.regidors[s] + 1
            # votes v with v / n > q_darrer, or = q_darrer and more votes than the holder (tie rule)
            limit = q_darrer * n
            necessaris = int(limit) + 1 if limit.denominator != 1 or limit <= vots[d] else int(limit)
            necessaris = max(necessaris, minim)  # it must pass the threshold too
            r.seguent = {
                "opcio": s,
                "quocient": float(Fraction(vots[s], n)),
                "vots_falten": max(0, necessaris - vots[s]),
            }
    return r
