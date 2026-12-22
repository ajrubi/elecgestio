# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Rules of the escrutini module.

- Total de vots de la mesa = Σ partits + blancs + nuls.
- Like the acta: the «Total votants» of the mesa is entered by hand, it can never exceed the
  mesa's census, and the total of votes must be exactly the total of voters to scrutinise.
- A mesa is never scrutinised with 0 votants (an empty acta is a mistake, not a result).
- «Acceptar (sense escrutar)» saves even if the votes do not add up (or the total votants is
  still empty), so the operator keeps what was dictated and only corrects the error when the
  transmitter calls back. The mesa stays pending; the total of votes can still never exceed the census.
- The scrutiny does not look at the advances nor at whether the mesa is opened: the two modules are
  independent.
- A scrutinised (comunicada) mesa is not edited directly: it is first un-marked with a reason.
"""

from elecgestio_api.domain.errors import InvalidData


def total(votos: dict[int, int], blancos: int, nulos: int) -> int:
    return sum(votos.values()) + blancos + nulos


def validar(
    censo: int,
    votos: dict[int, int],
    blancos: int,
    nulos: int,
    votantes: int | None,
    *,
    quadrar: bool = True,
) -> int:
    """Check one mesa's scrutiny and return its total. Raises InvalidData with every wrong field.

    With ``quadrar=False`` (save without scrutinising) the total votants may be empty and the votes
    may not add up to it; negatives and exceeding the census are still refused.
    """
    camps: dict[str, str] = {}
    negatius = sorted(oid for oid, v in votos.items() if v < 0)
    if negatius:
        camps["vots"] = "Els vots d'un partit no poden ser negatius."
    if blancos < 0:
        camps["blancs"] = "Els vots en blanc no poden ser negatius."
    if nulos < 0:
        camps["nuls"] = "Els vots nuls no poden ser negatius."
    if votantes is not None and votantes < 0:
        camps["votants"] = "El total de votants no pot ser negatiu."
    if camps:
        raise InvalidData(
            "Hi ha valors negatius.",
            detail={
                "codi": "VALOR_NEGATIU",
                "camps": camps,
                "opcions": negatius,
                "errors": list(camps.values()),
            },
        )
    if votantes is None and quadrar:
        raise InvalidData(
            "Cal informar el total de votants de l'acta.",
            detail={"codi": "TOTAL_VOTANTS_OBLIGATORI"},
        )
    if quadrar and votantes == 0:
        raise InvalidData(
            "Una mesa no es pot escrutar amb 0 votants: informa el total de votants i els vots de l'acta.",
            detail={"codi": "ESCRUTINI_BUIT"},
        )
    if votantes is not None and votantes > censo:
        raise InvalidData(
            f"El total de votants ({votantes}) no pot superar el cens de la mesa ({censo}).",
            detail={"codi": "VOTANTS_SUPERA_CENS", "votants": votantes, "cens": censo},
        )
    t = total(votos, blancos, nulos)
    if quadrar and votantes is not None and t != votantes:
        falta = votantes - t
        quant = f"falten {falta}" if falta > 0 else f"sobren {-falta}"
        raise InvalidData(
            f"Els vots (partits + blancs + nuls = {t}) no quadren amb el total de votants "
            f"({votantes}): {quant}.",
            detail={
                "codi": "NO_QUADRA",
                "total": t,
                "votants": votantes,
                "falten": max(falta, 0),
                "sobren": max(-falta, 0),
            },
        )
    if t > censo:
        raise InvalidData(
            f"Els vots (partits + blancs + nuls = {t}) no poden superar el cens de la mesa ({censo}).",
            detail={"codi": "VOTS_SUPERA_CENS", "total": t, "cens": censo},
        )
    return t
