# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Failed-login limiter: N failures per key in a sliding window.

Keys are ``ip:<addr>`` and ``user:<account>``. In memory: there is a single API container
(single API container). A restart clears the counters.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class LoginRateLimiter:
    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if not q:
            del self._failures[key]
            return deque()
        return q

    def is_blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return any(len(self._prune(k, now)) >= self.max_failures for k in keys)

    # Bound memory if someone sprays many usernames or addresses.
    MAX_KEYS = 10_000

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._failures) > self.MAX_KEYS:
                for k in list(self._failures):
                    self._prune(k, now)
            for k in keys:
                self._failures[k].append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
