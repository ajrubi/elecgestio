# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Rules of the participació module.

- Mesa oberta: informative mark. It does not condition the advances nor the scrutiny.
- Advances are cumulative voters: avanç1 ≤ avanç2 ≤ avanç3 (if any) ≤ cens. A value of 0 means
  «not informed yet», so an advance is only compared with the closest informed previous one.
  Equal values are allowed (nobody voted between two advances).
- Convocatòries with 2 advances: avanç3 is not entered; it always equals avanç2.
- Nothing here looks at the scrutiny (votes, blancs, nuls, total): the modules are independent.
"""

from dataclasses import dataclass

from elecgestio_api.domain.errors import InvalidData

CAMPS = ("avanc1", "avanc2", "avanc3")


@dataclass(frozen=True)
class Avances:
    avanc1: int
    avanc2: int
    avanc3: int


def validar(censo: int, num_avances: int, avanc1: int, avanc2: int, avanc3: int) -> Avances:
    """Check one mesa's advances. Raises InvalidData with every wrong field and its reason.

    `detail["camps"]` maps each wrong field to its message, so the grid can mark the cell.
    """
    if num_avances == 2:
        avanc3 = avanc2  # automatic: not entered by the operator
    valores = {"avanc1": avanc1, "avanc2": avanc2, "avanc3": avanc3}
    camps: dict[str, str] = {}
    codis: dict[str, str] = {}

    for n, camp in enumerate(CAMPS, start=1):
        v = valores[camp]
        if v < 0:
            camps[camp], codis[camp] = f"L'avanç {n} no pot ser negatiu.", "AVANC_NEGATIU"
        elif v > censo:
            camps[camp], codis[camp] = (
                f"L'avanç {n} ({v}) no pot superar el cens de la mesa ({censo}).",
                "AVANC_SUPERA_CENS",
            )

    anterior, n_anterior = 0, 0
    for n, camp in enumerate(CAMPS, start=1):
        v = valores[camp]
        if v <= 0:
            continue
        if camp not in camps and v < anterior:
            camps[camp], codis[camp] = (
                f"L'avanç {n} ({v}) no pot ser inferior a l'avanç {n_anterior} ({anterior}).",
                "AVANC_MENOR_ANTERIOR",
            )
        if camp not in camps:
            anterior, n_anterior = v, n

    if num_avances == 2 and "avanc2" in camps:
        camps.pop("avanc3", None)  # the error belongs to avanç 2 (avanç 3 just follows it)
        codis.pop("avanc3", None)
    if camps:
        raise InvalidData(
            "Els avanços no són vàlids.",
            detail={
                "codi": "AVANCOS_NO_VALIDS",
                "camps": camps,
                "codis": codis,
                "errors": list(camps.values()),
            },
        )
    return Avances(avanc1, avanc2, avanc3)
