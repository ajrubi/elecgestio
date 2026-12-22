# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Party colours: normalisation and contrast.

The database stores colours as ``#RRGGBB`` in uppercase (CHECK ck_opcion_color).
"""

import re

from elecgestio_api.domain.errors import InvalidData

_HEX6 = re.compile(r"^#?([0-9a-fA-F]{6})$")
_HEX3 = re.compile(r"^#?([0-9a-fA-F]{3})$")


def normalize_color(value: str | None) -> str:
    """``"abc"``, ``"#ABC"``, ``"aabbcc"`` → ``"#AABBCC"``. Anything else is rejected."""
    raw = (value or "").strip()
    if m := _HEX6.match(raw):
        return "#" + m.group(1).upper()
    if m := _HEX3.match(raw):
        return "#" + "".join(ch * 2 for ch in m.group(1)).upper()
    raise InvalidData("El color ha de ser un valor hexadecimal com #DA291C.", detail={"color": raw[:20]})


def _channel(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    hex6 = normalize_color(color)[1:]
    r, g, b = (int(hex6[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


# Minimum ratio for non-text graphics (WCAG 2.1, 1.4.11) against the white background of the cards.
MIN_GRAPHIC_CONTRAST = 3.0


def low_contrast_on_white(color: str) -> bool:
    return contrast_ratio(color, "#FFFFFF") < MIN_GRAPHIC_CONTRAST
