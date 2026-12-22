# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Invalidation hooks for the public-part cache (10–15 s cache).

A registry of callbacks: the services call ``invalidate_public()`` after every initialisation or
state change, and the public area registers here whatever it uses to cache.
"""

import logging
from collections.abc import Callable

logger = logging.getLogger("elecgestio_api.cache")
_callbacks: list[Callable[[int | None], None]] = []


def register(callback: Callable[[int | None], None]) -> None:
    _callbacks.append(callback)


def invalidate_public(convocatoria_id: int | None = None) -> None:
    for cb in list(_callbacks):
        try:
            cb(convocatoria_id)
        except Exception:
            logger.error("cache invalidation failed", exc_info=True, extra={"operation": "cache.invalidate"})
