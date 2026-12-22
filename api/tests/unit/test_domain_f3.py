# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Domain rules: colours, ENTEL, state machine, initialisations, normalisation."""

import itertools

import pytest

from elecgestio_api.domain.colors import contrast_ratio, low_contrast_on_white, normalize_color
from elecgestio_api.domain.entel import OpcionOrden, repeated_colors, validate_entel
from elecgestio_api.domain.errors import Conflict, InvalidData
from elecgestio_api.domain.estados import TRANSICIONES, Estado, Modulo, modulo, tancada, transicion
from elecgestio_api.domain.inicializaciones import Proceso, comprobar, definicion
from elecgestio_api.domain.normalizacion import clave_texto, letra_mesa, numero, parecido


# ------------------------------------------------------------------ colours
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("#da291c", "#DA291C"), ("DA291C", "#DA291C"), ("#abc", "#AABBCC"), ("  fff ", "#FFFFFF")],
)
def test_normalize_color(raw, expected):
    assert normalize_color(raw) == expected


@pytest.mark.parametrize("raw", ["", None, "#12345", "#GGGGGG", "red", "#DA291C1", "rgb(1,2,3)"])
def test_invalid_colors(raw):
    with pytest.raises(InvalidData):
        normalize_color(raw)


def test_contrast():
    assert contrast_ratio("#000000", "#FFFFFF") == 21.0
    assert low_contrast_on_white("#FFFF66")
    assert not low_contrast_on_white("#DA291C")


# ------------------------------------------------------------------ ENTEL
def _items(*pairs):
    return [OpcionOrden(opcion_id=o, orden=n) for o, n in pairs]


def test_entel_ok():
    validate_entel(_items((10, 2), (11, 1), (12, 3)))


@pytest.mark.parametrize(
    "items",
    [
        [],  # empty
        _items((10, 1), (10, 2)),  # repeated party
        _items((10, 1), (11, 1)),  # repeated order
        _items((10, 1), (11, 3)),  # gap
        _items((10, 2), (11, 3)),  # does not start at 1
        _items((10, 0), (11, 1)),  # zero
    ],
)
def test_entel_errors(items):
    with pytest.raises(InvalidData):
        validate_entel(items)


def test_repeated_colors_is_a_warning_list():
    assert repeated_colors({1: "#AA0000", 2: "#aa0000", 3: "#00AA00"}) == [[1, 2]]
    assert repeated_colors({1: "#AA0000"}) == []


# ------------------------------------------------------------------ state machine (full matrix)
ALLOWED = {
    ("PREPARACIO", "PROVES"),
    ("PROVES", "OBERTA"),
    ("OBERTA", "TANCADA"),
    ("TANCADA", "OBERTA"),
}


@pytest.mark.parametrize(("origen", "destino"), list(itertools.product([e.value for e in Estado], repeat=2)))
def test_state_matrix(origen, destino):
    if (origen, destino) in ALLOWED:
        t = transicion(origen, destino, motivo="motiu de prova")
        assert (t.origen, t.destino) == (Estado(origen), Estado(destino))
    else:
        with pytest.raises(Conflict):
            transicion(origen, destino, motivo="motiu de prova")


def test_matrix_matches_definition():
    assert {(o.value, d.value) for o, d in TRANSICIONES} == ALLOWED


def test_reopen_needs_reason():
    with pytest.raises(InvalidData):
        transicion("TANCADA", "OBERTA")
    with pytest.raises(InvalidData):
        transicion("TANCADA", "OBERTA", motivo="   ")


def test_modules():
    assert modulo(" Escrutini ") == Modulo.ESCRUTINI
    with pytest.raises(InvalidData):
        modulo("avancos")

    class C:
        estado_participacio = "TANCADA"
        estado_escrutini = "OBERTA"

    assert not tancada(C())
    C.estado_escrutini = "TANCADA"
    assert tancada(C())


def test_unknown_state():
    with pytest.raises(InvalidData):
        transicion("PROVES", "ESBORRANY")


# ------------------------------------------------------------------ initialisations
def _check(proceso, estado, modul=None, escrutini=None, **kw):
    """`estado` applies to both modules unless `escrutini` gives the escrutini state."""
    kw.setdefault("codigo_convocatoria", "M2027")
    kw.setdefault("codigo_confirmacion", "M2027")
    estados = {Modulo.PARTICIPACIO: estado, Modulo.ESCRUTINI: escrutini or estado}
    return comprobar(proceso, definicion(proceso, modul), estados, **kw)


@pytest.mark.parametrize("proceso", list(Proceso))
@pytest.mark.parametrize("estado", ["PREPARACIO", "PROVES"])
def test_ini_allowed_before_opening(proceso, estado):
    mesa = 5 if proceso == Proceso.MESA else None
    permiso = _check(proceso, estado, mesa_id=mesa)
    assert permiso.estado_despues == {}


@pytest.mark.parametrize("proceso", list(Proceso))
def test_ini_never_in_closed(proceso):
    with pytest.raises(Conflict):
        _check(proceso, "TANCADA", mesa_id=5 if proceso == Proceso.MESA else None)


@pytest.mark.parametrize("proceso", [Proceso.AVANCES, Proceso.APERTURA])
def test_partial_participacio_ini_not_allowed_when_open(proceso):
    with pytest.raises(Conflict):
        _check(proceso, "OBERTA")


def test_ini1_is_the_total_of_escrutini():
    """INI-1 clears the whole escrutini module: with it OBERTA it needs double confirmation."""
    d = definicion(Proceso.ESCRUTINIO)
    assert d.modulos == {Modulo.ESCRUTINI} and d.total and not (d.avances or d.apertura)
    with pytest.raises(InvalidData):
        _check(Proceso.ESCRUTINIO, "OBERTA")
    permiso = _check(Proceso.ESCRUTINIO, "OBERTA", doble_confirmacion=True)
    assert permiso.estado_despues == {Modulo.ESCRUTINI: Estado.PROVES}


def test_ini5_open_needs_reason():
    with pytest.raises(InvalidData):
        _check(Proceso.MESA, "OBERTA", mesa_id=5)
    assert _check(Proceso.MESA, "OBERTA", mesa_id=5, motivo="Error de transcripció").requiere_motivo


def test_ini4_open_needs_double_confirmation_and_only_open_modules_go_back_to_proves():
    with pytest.raises(InvalidData):
        _check(Proceso.TOTAL, "OBERTA")
    permiso = _check(Proceso.TOTAL, "OBERTA", doble_confirmacion=True)
    assert permiso.estado_despues == {Modulo.PARTICIPACIO: Estado.PROVES, Modulo.ESCRUTINI: Estado.PROVES}
    # participació OBERTA, escrutini PROVES: only participació goes back.
    permiso = _check(Proceso.TOTAL, "OBERTA", escrutini="PROVES", doble_confirmacion=True)
    assert permiso.estado_despues == {Modulo.PARTICIPACIO: Estado.PROVES}


@pytest.mark.parametrize(
    ("modul", "esperado"),
    [
        ("participacio", {Modulo.PARTICIPACIO}),
        ("escrutini", {Modulo.ESCRUTINI}),
        ("tots", {Modulo.PARTICIPACIO, Modulo.ESCRUTINI}),
        (None, {Modulo.PARTICIPACIO, Modulo.ESCRUTINI}),
    ],
)
def test_ini4_and_ini5_choose_the_module(modul, esperado):
    for proceso in (Proceso.TOTAL, Proceso.MESA):
        d = definicion(proceso, modul)
        assert d.modulos == esperado
        assert d.escrutinio is (Modulo.ESCRUTINI in esperado)
        assert d.avances is d.apertura is (Modulo.PARTICIPACIO in esperado)


def test_ini_of_one_module_ignores_the_state_of_the_other():
    # The escrutini is closed, but initialising the participació is allowed (and vice versa).
    _check(Proceso.TOTAL, "PROVES", modul="participacio", escrutini="TANCADA")
    _check(Proceso.AVANCES, "PROVES", escrutini="TANCADA")
    _check(Proceso.ESCRUTINIO, "TANCADA", escrutini="PROVES")
    with pytest.raises(Conflict):
        _check(Proceso.TOTAL, "PROVES", modul="tots", escrutini="TANCADA")


def test_partial_processes_belong_to_one_module():
    with pytest.raises(InvalidData):
        definicion(Proceso.AVANCES, "escrutini")
    with pytest.raises(InvalidData):
        definicion(Proceso.ESCRUTINIO, "participacio")
    with pytest.raises(InvalidData):
        definicion(Proceso.TOTAL, "altres")
    assert definicion(Proceso.ESCRUTINIO, "escrutini").modulos == {Modulo.ESCRUTINI}


def test_ini_needs_the_exact_code():
    with pytest.raises(InvalidData):
        _check(Proceso.TOTAL, "PROVES", codigo_confirmacion="m2027")
    with pytest.raises(InvalidData):
        _check(Proceso.TOTAL, "PROVES", codigo_confirmacion=None)


def test_ini5_needs_a_mesa_and_others_do_not_accept_one():
    with pytest.raises(InvalidData):
        _check(Proceso.MESA, "PROVES")
    with pytest.raises(InvalidData):
        _check(Proceso.TOTAL, "PROVES", mesa_id=3)


# ------------------------------------------------------------------ normalisation
@pytest.mark.parametrize(("raw", "n"), [("01", 1), ("1", 1), (" 007 ", 7), (3, 3)])
def test_numero(raw, n):
    assert numero(raw, "dist") == n


@pytest.mark.parametrize("raw", ["", "A", "1A", "-1"])
def test_numero_invalid(raw):
    with pytest.raises(InvalidData):
        numero(raw, "dist")


@pytest.mark.parametrize(("raw", "letra"), [("a", "A"), ("B", "B"), ("0001c", "C"), (" U ", "U")])
def test_letra_mesa(raw, letra):
    assert letra_mesa(raw) == letra


@pytest.mark.parametrize("raw", ["", "1", "ABC", "A-1", "Á"])
def test_letra_mesa_invalid(raw):
    with pytest.raises(InvalidData):
        letra_mesa(raw)


def test_similar_names():
    assert clave_texto("Esquerra Republicana!") == "esquerrarepublicana"
    assert parecido("PSC-PSOE", "psc psoe") == 1.0
    assert parecido("Junts", "JUNTS x Catalunya") >= 0.8
    assert parecido("Partit Popular", "Partido Popular") >= 0.8
    assert parecido("ERC", "CUP") < 0.8
