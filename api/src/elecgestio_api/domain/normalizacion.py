# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Normalisation of census keys and search for similar party names."""

import re
import unicodedata
from difflib import SequenceMatcher

from elecgestio_api.domain.errors import InvalidData

_LETRA = re.compile(r"^0*([0-9]*)([A-Za-z]{1,2})$")


def numero(valor: str | int, campo: str) -> int:
    """``"01"`` → 1. The census ETL may send district and section as zero-padded text."""
    texto = str(valor).strip()
    if not texto.isdigit():
        raise InvalidData(f"Valor de {campo} no numèric al cens.", detail={campo: texto[:20]})
    return int(texto)


def letra_mesa(valor: str) -> str:
    """``"a"`` → ``"A"``; ``"0001B"`` → ``"B"`` (only the trailing letter(s) identify the mesa)."""
    texto = str(valor).strip()
    m = _LETRA.match(texto)
    if not m:
        raise InvalidData("Lletra de mesa no vàlida al cens.", detail={"mesa": texto[:20]})
    return m.group(2).upper()


def clave_texto(valor: str) -> str:
    """Lowercase, without accents, punctuation or spaces: «Esquerra Republicana» → «esquerrarepublicana»."""
    sin_acentos = unicodedata.normalize("NFKD", valor or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sin_acentos.lower())


def parecido(a: str, b: str) -> float:
    ka, kb = clave_texto(a), clave_texto(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    if len(ka) >= 3 and len(kb) >= 3 and (ka in kb or kb in ka):
        return 0.9
    return SequenceMatcher(None, ka, kb).ratio()


UMBRAL_PARECIDO = 0.8
