"""Clock seam for evidence timestamps.

Timestamps are part of the evidence, so every store takes its clock as a
dependency instead of calling ``datetime.now`` / ``time.monotonic`` directly.
Production uses :class:`SystemClock`; tests inject a deterministic clock so
session duration and validity boundaries can be exercised exactly.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone


class SystemClock:
    def utc_now(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic(self) -> float:
        return time.monotonic()
