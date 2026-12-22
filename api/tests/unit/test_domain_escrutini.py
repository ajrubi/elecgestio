# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Rules of the escrutini module.

total = partits + blancs + nuls. To scrutinise it must be exactly the total votants of the acta (≤ cens);
to save without scrutinising it may not add up, but it can never exceed the census.
"""

import pytest

from elecgestio_api.domain.errors import InvalidData
from elecgestio_api.domain.escrutini import total, validar


def test_total():
    assert total({1: 280, 2: 0}, 0, 1) == 281  # E2024, mesa 1-1-A


def test_total_equal_to_the_census_is_allowed():
    assert validar(300, {1: 290}, 5, 5, 300) == 300


def test_acta_1_1_a():
    """Generals 2026, mesa 1-1-A: 478 votes to parties + 6 blancs + 3 nuls = 487 votants."""
    vots = dict(enumerate([136, 14, 84, 3, 13, 0, 83, 33, 105, 3, 4], start=1))
    assert validar(582, vots, 6, 3, 487) == 487


def test_total_votants_is_mandatory():
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: 10}, 0, 0, None)
    assert exc.value.detail["codi"] == "TOTAL_VOTANTS_OBLIGATORI"


def test_total_votants_above_the_census():
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: 301}, 0, 0, 301)
    d = exc.value.detail
    assert (d["codi"], d["votants"], d["cens"]) == ("VOTANTS_SUPERA_CENS", 301, 300)


@pytest.mark.parametrize(
    ("vots", "falten", "sobren", "text"), [(480, 7, 0, "falten 7"), (490, 0, 3, "sobren 3")]
)
def test_votes_must_add_up_to_the_total_votants(vots, falten, sobren, text):
    with pytest.raises(InvalidData) as exc:
        validar(582, {1: vots}, 0, 0, 487)
    d = exc.value.detail
    assert (d["codi"], d["falten"], d["sobren"], d["total"]) == ("NO_QUADRA", falten, sobren, vots)
    assert text in exc.value.message


def test_negative_values():
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: -1, 2: 3}, -2, 0, 0)
    d = exc.value.detail
    assert d["codi"] == "VALOR_NEGATIU" and d["opcions"] == [1] and set(d["camps"]) == {"vots", "blancs"}


def test_nothing_about_the_advances():
    """The scrutiny never needs advances: an empty mesa with only votes is valid."""
    assert validar(500, {1: 10}, 0, 0, 10) == 10


def test_saving_without_scrutinising_does_not_need_to_add_up():
    """The dictated votes are kept although they do not add up (or the total votants is empty)."""
    assert validar(582, {1: 490}, 0, 0, 487, quadrar=False) == 490
    assert validar(582, {1: 480}, 0, 0, 487, quadrar=False) == 480
    assert validar(582, {1: 10}, 0, 0, None, quadrar=False) == 10


def test_saving_without_scrutinising_still_checks_the_census():
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: 301}, 0, 0, 290, quadrar=False)
    assert exc.value.detail["codi"] == "VOTS_SUPERA_CENS"
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: 10}, 0, 0, 301, quadrar=False)
    assert exc.value.detail["codi"] == "VOTANTS_SUPERA_CENS"
    with pytest.raises(InvalidData):
        validar(300, {1: -1}, 0, 0, None, quadrar=False)


def test_a_mesa_is_never_scrutinised_with_zero_votants():
    """0 / 0 «adds up» but it is an empty acta: it cannot be scrutinised (it can be saved)."""
    with pytest.raises(InvalidData) as exc:
        validar(300, {1: 0}, 0, 0, 0)
    assert exc.value.detail["codi"] == "ESCRUTINI_BUIT"
    assert validar(300, {1: 0}, 0, 0, 0, quadrar=False) == 0
