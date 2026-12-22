# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Initialisation processes INI-1..INI-5: what each one clears and when.

Each process only touches the fields of its module and follows that module's state:

| Procés | Mòdul                 | Posa a 0                                                  |
|--------|-----------------------|-----------------------------------------------------------|
| INI-1  | escrutini             | vots, blancs, nuls, total, escrutada i hora (total escrutini) |
| INI-2  | participació          | avanços                                                   |
| INI-3  | participació          | obertura de mesa                                          |
| INI-4  | participació / escrutini / tots | tot el del mòdul o mòduls triats (total)        |
| INI-5  | participació / escrutini / tots | com INI-4, però en una mesa                     |
"""

from dataclasses import dataclass, field
from enum import StrEnum

from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.domain.estados import MODULOS, Estado, Modulo


class Proceso(StrEnum):
    ESCRUTINIO = "INI-1"
    AVANCES = "INI-2"
    APERTURA = "INI-3"
    TOTAL = "INI-4"
    MESA = "INI-5"


class Ambito(StrEnum):
    """Which module(s) INI-4 and INI-5 apply to."""

    PARTICIPACIO = "participacio"
    ESCRUTINI = "escrutini"
    TOTS = "tots"


@dataclass(frozen=True)
class Definicion:
    nombre: str
    modulos: frozenset[Modulo]
    escrutinio: bool  # votes, blancs, nuls, total, comunicada, hora
    avances: bool
    apertura: bool
    una_mesa: bool = False
    # A total initialisation of its modules: it records ini_<mòdul>_ts (needed to open the module)
    # and is the only kind allowed, with double confirmation, while the module is OBERTA.
    total: bool = False


_NOMS = {Ambito.PARTICIPACIO: "participació", Ambito.ESCRUTINI: "escrutini", Ambito.TOTS: "els dos mòduls"}


def ambito(valor: str | None) -> Ambito:
    try:
        return Ambito((valor or Ambito.TOTS.value).strip().lower())
    except ValueError:
        raise InvalidData("Mòdul desconegut: ha de ser «participacio», «escrutini» o «tots».") from None


def definicion(proceso: Proceso, modul: str | None = None) -> Definicion:
    """Definition of a process. `modul` only applies to INI-4 and INI-5 (default: both modules)."""
    if proceso == Proceso.ESCRUTINIO:
        _sin_modul(proceso, modul, Ambito.ESCRUTINI)
        return Definicion(
            "Escrutini",
            frozenset({Modulo.ESCRUTINI}),
            escrutinio=True,
            avances=False,
            apertura=False,
            total=True,
        )
    if proceso == Proceso.AVANCES:
        _sin_modul(proceso, modul, Ambito.PARTICIPACIO)
        return Definicion(
            "Avanços", frozenset({Modulo.PARTICIPACIO}), escrutinio=False, avances=True, apertura=False
        )
    if proceso == Proceso.APERTURA:
        _sin_modul(proceso, modul, Ambito.PARTICIPACIO)
        return Definicion(
            "Obertura de meses",
            frozenset({Modulo.PARTICIPACIO}),
            escrutinio=False,
            avances=False,
            apertura=True,
        )
    amb = ambito(modul)
    mods = frozenset(MODULOS) if amb == Ambito.TOTS else frozenset({Modulo(amb.value)})
    esc = Modulo.ESCRUTINI in mods
    par = Modulo.PARTICIPACIO in mods
    una = proceso == Proceso.MESA
    nombre = f"{'Una mesa' if una else 'Total'} · {_NOMS[amb]}"
    return Definicion(nombre, mods, escrutinio=esc, avances=par, apertura=par, una_mesa=una, total=not una)


def _sin_modul(proceso: Proceso, modul: str | None, propio: Ambito) -> None:
    if modul is not None and ambito(modul) != propio:
        raise InvalidData(f"{proceso.value} només s'aplica al mòdul de {_NOMS[propio]}.")


@dataclass(frozen=True)
class Permiso:
    """Outcome of the state rules: what else the request must carry and what happens after."""

    requiere_motivo: bool = False
    requiere_doble_confirmacion: bool = False
    # Modules that go back to PROVES after the run (total initialisation in OBERTA).
    estado_despues: dict[Modulo, Estado] = field(default_factory=dict)


def comprobar(
    proceso: Proceso,
    defn: Definicion,
    estados: dict[Modulo, Estado | str],
    *,
    codigo_convocatoria: str,
    codigo_confirmacion: str | None,
    motivo: str | None = None,
    doble_confirmacion: bool = False,
    mesa_id: int | None = None,
) -> Permiso:
    """Apply the initialisation rules to each affected module. Raises if the run is not allowed."""
    requiere_motivo = False
    requiere_doble = False
    despues: dict[Modulo, Estado] = {}
    for mod in sorted(defn.modulos):
        est = Estado(estados[mod])
        if est == Estado.TANCADA:
            raise Conflict(f"El mòdul de {mod.nombre} està tancat: no es pot inicialitzar.")
        if est != Estado.OBERTA:
            continue
        if defn.una_mesa:
            requiere_motivo = True
        elif defn.total:
            requiere_doble = True
            despues[mod] = Estado.PROVES
        else:
            raise Conflict(
                f"Amb el mòdul de {mod.nombre} obert només es pot fer INI-5 (una mesa, amb motiu) "
                "o la inicialització total del mòdul (amb doble confirmació)."
            )

    if defn.una_mesa and mesa_id is None:
        raise InvalidData("Cal indicar la mesa.")
    if not defn.una_mesa and mesa_id is not None:
        raise InvalidData("Aquest procés s'aplica a tota la convocatòria, no a una mesa.")
    if (codigo_confirmacion or "").strip() != codigo_convocatoria:
        raise InvalidData("Per confirmar cal escriure exactament el codi de la convocatòria.")
    if requiere_motivo and not (motivo and motivo.strip()):
        raise InvalidData("Amb el mòdul obert cal indicar el motiu.")
    if requiere_doble and not doble_confirmacion:
        oberts = ", ".join(m.nombre for m in despues)
        raise InvalidData(
            f"La inicialització total amb el mòdul obert ({oberts}) necessita la doble confirmació. "
            "Després el mòdul tornarà a PROVES."
        )
    return Permiso(requiere_motivo, requiere_doble, despues)
