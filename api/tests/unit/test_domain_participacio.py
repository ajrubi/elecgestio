# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Rules of the participació module: advances ≤ cens, never decreasing."""

import pytest

from elecgestio_api.domain.errors import InvalidData
from elecgestio_api.domain.participacio import validar


def _error(*args):
    with pytest.raises(InvalidData) as exc:
        validar(*args)
    return exc.value.detail


@pytest.mark.parametrize(
    ("a1", "a2", "a3"),
    [
        (0, 0, 0),  # nothing informed yet
        (125, 125, 125),  # equal advances are allowed (nobody voted in between)
        (100, 0, 0),  # only the first one
        (100, 250, 500),  # avanç 3 = cens is allowed (≤ cens)
        (0, 0, 500),
    ],
)
def test_valid_advances(a1, a2, a3):
    assert validar(500, 3, a1, a2, a3).avanc3 == a3


def test_advance_cannot_exceed_the_census():
    d = _error(500, 3, 100, 200, 501)
    assert d["codis"] == {"avanc3": "AVANC_SUPERA_CENS"}
    assert "501" in d["camps"]["avanc3"] and "500" in d["camps"]["avanc3"]


def test_advance_cannot_be_lower_than_the_previous_informed_one():
    assert _error(500, 3, 125, 100, 0)["codis"] == {"avanc2": "AVANC_MENOR_ANTERIOR"}
    # avanç 2 not informed: avanç 3 is compared with avanç 1
    d = _error(500, 3, 200, 0, 150)
    assert d["codis"] == {"avanc3": "AVANC_MENOR_ANTERIOR"} and "avanç 1" in d["camps"]["avanc3"]


def test_every_wrong_field_is_reported():
    d = _error(100, 3, 150, 120, 90)
    # a value above the census is not used as the reference for the next one
    assert d["codis"] == {"avanc1": "AVANC_SUPERA_CENS", "avanc2": "AVANC_SUPERA_CENS"}
    assert len(d["errors"]) == len(d["camps"]) == 2
    d = _error(500, 3, 300, 200, 100)
    assert d["codis"] == {"avanc2": "AVANC_MENOR_ANTERIOR", "avanc3": "AVANC_MENOR_ANTERIOR"}
    assert "avanç 1 (300)" in d["camps"]["avanc3"]


def test_negative_values():
    assert _error(500, 3, -1, 0, 0)["codis"] == {"avanc1": "AVANC_NEGATIU"}


def test_two_advances_avanc3_follows_avanc2():
    r = validar(500, 2, 100, 200, 0)
    assert (r.avanc1, r.avanc2, r.avanc3) == (100, 200, 200)
    assert validar(500, 2, 100, 200, 999).avanc3 == 200  # whatever is sent, it follows avanç 2
    d = _error(500, 2, 300, 200, 0)
    assert d["codis"] == {"avanc2": "AVANC_MENOR_ANTERIOR"}  # the error is reported on avanç 2 only
