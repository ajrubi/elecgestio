# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""D'Hondt for the municipal councils: synthetic cases of the acceptance criteria."""

from elecgestio_api.domain.regidors import llindar, reparteix


def test_classic_dhondt_with_threshold():
    # 1, 2, 3 … divisors: A 4, B 3, C 2, D 1 with 10 seats; E is under 5 %
    vots = {1: 4000, 2: 3000, 3: 2000, 4: 1000, 5: 400}
    r = reparteix(vots, vots_valids=10_600, total=10)
    assert r.regidors == {1: 4, 2: 3, 3: 2, 4: 1, 5: 0}
    assert r.elegibles == {1, 2, 3, 4} and r.llindar_vots == 530
    assert r.majoria == 6 and r.sorteig is None
    assert r.ordre[:3] == [1, 2, 1]


def test_just_above_and_below_the_five_percent():
    valids = 10_000  # 5 % = 500 votes
    r = reparteix({1: 6000, 2: 500, 3: 499}, valids, 10)
    assert 2 in r.elegibles and 3 not in r.elegibles
    assert r.regidors[3] == 0


def test_blank_votes_raise_the_threshold_and_nulls_do_not_count():
    vots = {1: 9000, 2: 520}
    assert 2 in reparteix(vots, vots_valids=9520, total=5).elegibles  # without blanks
    assert 2 in reparteix(vots, vots_valids=9520 + 800, total=5).elegibles  # 520 ≥ 5 % of 10.320 (516)
    assert 2 not in reparteix(vots, vots_valids=9520 + 900, total=5).elegibles  # 5 % of 10.420 = 521
    assert llindar(10_420) == 521 and llindar(10_400) == 520


def test_quotient_tie_goes_to_more_total_votes():
    # last seat: A 600/2 = 300 and B 300/1 = 300 → A (more votes)
    r = reparteix({1: 600, 2: 300}, vots_valids=900, total=2)
    assert r.regidors == {1: 2, 2: 0}
    assert r.darrer == {"opcio": 1, "regidor": 2, "quocient": 300.0}


def test_total_tie_is_left_for_the_draw():
    r = reparteix({1: 500, 2: 500, 3: 100}, vots_valids=1100, total=3)
    # seats 1 and 2: one each (there are seats for both); seat 3: 250 = 250 and same votes → draw
    assert r.regidors == {1: 1, 2: 1, 3: 0}
    assert r.sorteig == {"regidors": 1, "opcions": [1, 2], "quocient": 250.0}
    assert r.seguent is None


def test_last_seat_and_votes_the_next_one_needs():
    r = reparteix({1: 5000, 2: 3100, 3: 1500}, vots_valids=9600, total=5)
    # quotients: 5000, 3100, 2500, 1666, 1550, 1500 → A 3, B 2; the 5th seat (B, 1550)
    assert r.regidors == {1: 3, 2: 2, 3: 0}
    assert r.darrer["opcio"] == 2 and r.darrer["regidor"] == 5
    # C needs more than 1550 (or 1550 with more votes than B: impossible) → 1551, 51 votes
    assert r.seguent == {"opcio": 3, "quocient": 1500.0, "vots_falten": 51}


def test_nothing_to_share():
    assert reparteix({1: 0, 2: 0}, vots_valids=0, total=25).assignats == 0
    assert reparteix({}, vots_valids=100, total=25).regidors == {}
