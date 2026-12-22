# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Party list of a convocatòria: ENTEL order."""

from collections import Counter
from dataclasses import dataclass

from elecgestio_api.domain.errors import InvalidData


@dataclass(frozen=True)
class OpcionOrden:
    opcion_id: int
    orden: int
    color: str | None = None


def validate_entel(items: list[OpcionOrden]) -> None:
    """At least one party, no repeated party, and ENTEL exactly 1..N with no gaps."""
    if not items:
        raise InvalidData("La convocatòria ha de tenir almenys un partit.")
    repeated = [oid for oid, n in Counter(i.opcion_id for i in items).items() if n > 1]
    if repeated:
        raise InvalidData("Hi ha partits repetits a la llista.", detail={"opcions": sorted(repeated)})
    orders = sorted(i.orden for i in items)
    dup_orders = [o for o, n in Counter(orders).items() if n > 1]
    if dup_orders:
        raise InvalidData("Hi ha números d'ordre (ENTEL) repetits.", detail={"ordres": sorted(dup_orders)})
    expected = list(range(1, len(items) + 1))
    if orders != expected:
        missing = sorted(set(expected) - set(orders))
        raise InvalidData(
            "L'ordre (ENTEL) ha d'anar de l'1 al nombre de partits, sense salts.",
            detail={"falten": missing, "fora_de_rang": sorted(set(orders) - set(expected))},
        )


def repeated_colors(colors: dict[int, str]) -> list[list[int]]:
    """Groups of option ids that share a colour (a warning, never an error)."""
    by_color: dict[str, list[int]] = {}
    for oid, color in colors.items():
        by_color.setdefault(color.upper(), []).append(oid)
    return [sorted(ids) for ids in by_color.values() if len(ids) > 1]
