# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Validated CSV import and safe CSV export (colegis and seccions)."""

import csv
import io
from collections.abc import Iterable

from elecgestio_api.domain.errors import InvalidData

MAX_BYTES = 256 * 1024
MAX_ROWS = 5000
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def read_rows(
    content: str,
    required: list[str],
    optional: list[str] | None = None,
    *,
    ignored: list[str] | None = None,
    max_bytes: int = MAX_BYTES,
    max_rows: int = MAX_ROWS,
) -> list[tuple[int, dict]]:
    """Parse a ``;`` or ``,`` separated CSV with a header. Returns (line number, row) pairs.

    Header names are matched case-insensitively. Unknown columns are an error, so a wrong file
    is not imported half-understood; ``ignored`` columns are accepted and dropped (columns of an
    export that are not migrated).
    """
    if len(content.encode("utf-8")) > max_bytes:
        raise InvalidData(f"El fitxer és massa gran (màxim {max_bytes // 1024} KB).")
    content = content.lstrip("﻿")
    if not content.strip():
        raise InvalidData("El fitxer és buit.")
    first = content.splitlines()[0]
    delimiter = ";" if first.count(";") >= first.count(",") else ","
    reader = csv.reader(io.StringIO(content), delimiter=delimiter)
    header = [h.strip().lower() for h in next(reader)]
    allowed = required + (optional or [])
    unknown = [h for h in header if h not in allowed and h not in (ignored or [])]
    missing = [h for h in required if h not in header]
    if unknown or missing:
        raise InvalidData(
            "Les columnes del fitxer no són les esperades.",
            detail={"esperades": allowed, "desconegudes": unknown, "falten": missing},
        )
    rows = []
    for line_no, values in enumerate(reader, start=2):
        if not any(v.strip() for v in values):
            continue
        if len(rows) >= max_rows:
            raise InvalidData(f"El fitxer té massa files (màxim {max_rows}).")
        if len(values) != len(header):
            rows.append((line_no, {"__error__": "Nombre de columnes incorrecte"}))
            continue
        rows.append((line_no, {h: v.strip() for h, v in zip(header, values, strict=True) if h in allowed}))
    return rows


def _safe_cell(value) -> str:
    """Neutralise spreadsheet formulas (CSV injection) in exported text."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def write_rows(header: list[str], rows: Iterable[Iterable]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe_cell(v) for v in row])
    # BOM so that Excel opens it as UTF-8.
    return "﻿" + out.getvalue()
