"""Runtime tuning via environment variables (optional)."""

from __future__ import annotations

import os


def _int_env(name: str, default: int, *, minimum: int = 1, maximum: int = 5500) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


# How many stocks to pull from the spot list (sorted by turnover), then analyze.
SCAN_LIMIT = _int_env("SCAN_LIMIT", 1500, minimum=200, maximum=5500)

# Parallel workers for per-stock K-line analysis.
MAX_WORKERS = _int_env("MAX_WORKERS", 12, minimum=4, maximum=24)

# Spot list page size (Sina API).
PAGE_SIZE = _int_env("PAGE_SIZE", 80, minimum=40, maximum=100)

# Rankings cache lifetime in seconds.
CACHE_TTL_SECONDS = _int_env("CACHE_TTL_SECONDS", 600, minimum=60, maximum=3600)

# Parallel pages when fetching the spot list.
SPOT_FETCH_WORKERS = _int_env("SPOT_FETCH_WORKERS", 4, minimum=1, maximum=8)
