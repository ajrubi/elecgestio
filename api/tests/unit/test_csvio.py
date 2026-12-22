# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""CSV helpers: formulas are neutralised on export; ignored columns are dropped on import."""

from elecgestio_api.services.csvio import read_rows, write_rows


def test_export_neutralises_formulas():
    out = write_rows(["nom"], [['=HYPERLINK("https://exemple.invalid")'], ["Normal"]])
    assert "'=HYPERLINK" in out and "\r\nNormal" in out


def test_import_drops_ignored_columns():
    rows = read_rows("A;b;LOGO\n1;2;x\n", ["a"], ["b"], ignored=["logo"])
    assert rows == [(2, {"a": "1", "b": "2"})]
