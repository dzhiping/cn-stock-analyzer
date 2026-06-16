#!/usr/bin/env python3
"""Run daily ranking analysis export on workdays."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.export_excel import is_workday, run_scheduled_export

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("daily_export")


def main() -> int:
    if not is_workday():
        logger.info("Today is not a workday. Skip export.")
        return 0

    try:
        result = run_scheduled_export()
    except Exception:
        logger.exception("Scheduled export failed")
        return 1

    if result is None:
        logger.info("No export result returned.")
        return 0

    logger.info("Export completed: %s", result["path"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
