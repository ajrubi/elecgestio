# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Life cycle of the two modules of a convocatòria.

Each convocatòria has two independent states, one per module:

- **Participació**: obertura de mesa i avanços.
- **Escrutini**: vots, blancs, nuls, total i marca d'escrutada.

Both follow the same machine, separately:

    PREPARACIO ──▶ PROVES ──▶ OBERTA ──▶ TANCADA
                     ▲          │  ▲        │
                     └─ INI ────┘  └ reobrir (motiu) ┘

OBERTA → PROVES is not a manual transition: it is the effect of the module's total initialisation
run in OBERTA. The checks that need data (steps done, counters at 0, pending mesas) are done
by the service; this module only knows which moves exist and what they need.
"""

from dataclasses import dataclass
from enum import StrEnum

from elecgestio_api.domain.errors import Conflict, InvalidData


class Estado(StrEnum):
    PREPARACIO = "PREPARACIO"
    PROVES = "PROVES"
    OBERTA = "OBERTA"
    TANCADA = "TANCADA"


class Modulo(StrEnum):
    PARTICIPACIO = "participacio"
    ESCRUTINI = "escrutini"

    @property
    def nombre(self) -> str:
        return "participació" if self is Modulo.PARTICIPACIO else "escrutini"


MODULOS: tuple[Modulo, ...] = (Modulo.PARTICIPACIO, Modulo.ESCRUTINI)

# Columns of `convocatoria` that hold each module's state and last total initialisation.
CAMPO_ESTADO = {Modulo.PARTICIPACIO: "estado_participacio", Modulo.ESCRUTINI: "estado_escrutini"}
CAMPO_INI = {Modulo.PARTICIPACIO: "ini_participacio_ts", Modulo.ESCRUTINI: "ini_escrutini_ts"}

# Counters (keys of services.convocatorias.contadores) that belong to each module.
CONTADORES = {
    Modulo.PARTICIPACIO: ("abiertas", "avance1", "avance2", "avance3"),
    Modulo.ESCRUTINI: ("comunicadas", "votos", "blancos", "nulos", "total_votos"),
}


@dataclass(frozen=True)
class Transicion:
    origen: Estado
    destino: Estado
    requiere_motivo: bool = False
    descripcion: str = ""


TRANSICIONES: dict[tuple[Estado, Estado], Transicion] = {
    (t.origen, t.destino): t
    for t in (
        Transicion(Estado.PREPARACIO, Estado.PROVES, descripcion="Passos fets: passa a proves"),
        Transicion(Estado.PROVES, Estado.OBERTA, descripcion="Obertura del dia de les eleccions"),
        Transicion(Estado.OBERTA, Estado.TANCADA, descripcion="Tancament del mòdul"),
        Transicion(Estado.TANCADA, Estado.OBERTA, requiere_motivo=True, descripcion="Reobertura"),
    )
}

# Data of a module can be entered in these states.
ESTADOS_CON_ENTRADA = frozenset({Estado.PROVES, Estado.OBERTA})
# A module can still be prepared (structure, hours, parties) in these states.
ESTADOS_EDITABLES = frozenset({Estado.PREPARACIO, Estado.PROVES})
# The od_* views publish a module's data in these states.
ESTADOS_PUBLICABLES = frozenset({Estado.OBERTA, Estado.TANCADA})


def modulo(valor: str) -> Modulo:
    try:
        return Modulo((valor or "").strip().lower())
    except ValueError:
        raise InvalidData("Mòdul desconegut: ha de ser «participacio» o «escrutini».") from None


def estado_de(conv, mod: Modulo) -> Estado:
    """State of one module of a convocatòria (any object with the two state attributes)."""
    return Estado(getattr(conv, CAMPO_ESTADO[mod]))


def estados_de(conv) -> dict[Modulo, Estado]:
    return {m: estado_de(conv, m) for m in MODULOS}


def tancada(conv) -> bool:
    """A convocatòria is closed (read only) when both modules are TANCADA."""
    return all(e == Estado.TANCADA for e in estados_de(conv).values())


def algun_en(conv, estados: frozenset[Estado]) -> list[Modulo]:
    return [m for m, e in estados_de(conv).items() if e in estados]


def transicion(origen: str, destino: str, motivo: str | None = None) -> Transicion:
    try:
        key = (Estado(origen), Estado(destino))
    except ValueError:
        raise InvalidData("Estat desconegut.") from None
    t = TRANSICIONES.get(key)
    if t is None:
        raise Conflict(
            f"No es pot passar de {origen} a {destino}.",
            detail={"permeses": [d.value for (o, d) in TRANSICIONES if o == key[0]]},
        )
    if t.requiere_motivo and not (motivo and motivo.strip()):
        raise InvalidData("Cal indicar el motiu.")
    return t
