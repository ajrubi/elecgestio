# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Indicators with a hand-built case: the same criteria as the portal eleccions."""

from elecgestio_api.domain.calculs import MesaCalc, avancos, escrutini, pct, resultats

PARTITS = [
    {"opcion_id": 1, "entel": 1, "siglas": "AAA"},
    {"opcion_id": 2, "entel": 2, "siglas": "BBB"},
]


def mesa(i, censo, *, comunicada=True, votos=None, blancos=0, nulos=0, avances=(0, 0, 0), distrito=1):
    votos = votos or {}
    return MesaCalc(
        id=i,
        distrito=distrito,
        seccion=1,
        letra="A",
        colegio_id=None,
        censo=censo,
        abierta=True,
        avances=avances,
        blancos=blancos,
        nulos=nulos,
        total_votos=sum(votos.values()) + blancos + nulos,
        comunicada=comunicada,
        votos=votos,
    )


MESES = [
    mesa(1, 500, votos={1: 200, 2: 100}, blancos=10, nulos=5, avances=(50, 150, 300)),
    mesa(2, 400, votos={1: 50, 2: 150}, blancos=0, nulos=5, avances=(40, 0, 0), distrito=2),
    mesa(3, 600, comunicada=False, votos={1: 999}, blancos=9, nulos=9),  # not scrutinised: not counted
]


def test_escrutini_indicators():
    r = escrutini(MESES)
    assert (r["meses"], r["meses_escrutades"], r["pct_escrutat_meses"]) == (3, 2, 66.67)
    assert (r["cens"], r["cens_escrutat"], r["pct_escrutat_cens"]) == (1500, 900, 60.0)
    assert (r["vots_candidatures"], r["blancs"], r["nuls"]) == (500, 10, 10)
    assert r["total_vots"] == 520 and r["vots_valids"] == 510
    assert r["participacio"] == round(100 * 520 / 900, 2)
    assert r["abstencio"] == round(100 - r["participacio"], 2) and r["abstencio_vots"] == 380


def test_results_over_valid_votes():
    r = resultats(MESES, PARTITS)
    assert [p["siglas"] for p in r] == ["AAA", "BBB"] and [p["vots"] for p in r] == [250, 250]
    assert r[0]["pct_valids"] == round(100 * 250 / 510, 2)


def test_blank_votes_lower_the_pct_and_null_votes_do_not():
    base = resultats([mesa(1, 500, votos={1: 100})], PARTITS)[0]["pct_valids"]
    amb_blancs = resultats([mesa(1, 500, votos={1: 100}, blancos=25)], PARTITS)[0]["pct_valids"]
    amb_nuls = resultats([mesa(1, 500, votos={1: 100}, nulos=25)], PARTITS)[0]["pct_valids"]
    assert base == 100.0 and amb_blancs == 80.0 and amb_nuls == 100.0


def test_advances_only_count_mesas_that_informed_them():
    a1, a2, a3 = avancos(MESES, 3)
    assert (a1["meses_informades"], a1["votants"], a1["cens_informades"], a1["pct"]) == (2, 90, 900, 10.0)
    assert (a2["meses_informades"], a2["pct"]) == (1, 30.0)
    assert a3["pct"] == 60.0
    assert len(avancos(MESES, 2)) == 2


def test_district_aggregations_add_up_to_the_total():
    total = escrutini(MESES)
    per_districte = [escrutini([m for m in MESES if m.distrito == d]) for d in (1, 2)]
    for k in ("meses", "cens", "total_vots", "vots_valids", "blancs", "nuls", "cens_escrutat"):
        assert sum(r[k] for r in per_districte) == total[k]


def test_nothing_scrutinised_yet():
    r = escrutini([mesa(1, 500, comunicada=False)])
    assert r["participacio"] is None and r["abstencio"] is None and r["pct_escrutat_cens"] == 0.0
    assert pct(1, 0) is None
