"""Dividend yield from East Money datacenter."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta
from threading import Lock
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

DIVIDEND_URL = "https://datacenter-web.eastmoney.com/securities/api/data/v1/get"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://data.eastmoney.com/",
}

CACHE_TTL_SECONDS = 3600
_cache: dict[str, dict] = {}
_cache_lock = Lock()


def _cache_get(key: str):
    with _cache_lock:
        item = _cache.get(key)
        if item and time.time() - item["ts"] < CACHE_TTL_SECONDS:
            return item["data"]
    return None


def _cache_set(key: str, data):
    with _cache_lock:
        _cache[key] = {"ts": time.time(), "data": data}


def _fetch_dividend_rows(code: str, page_size: int = 12) -> list[dict]:
    params = {
        "reportName": "RPT_SHAREBONUS_DET",
        "columns": "SECURITY_CODE,PRETAX_BONUS_RMB,EX_DIVIDEND_DATE,DIVIDENT_RATIO",
        "filter": f'(SECURITY_CODE="{code.zfill(6)}")',
        "pageNumber": 1,
        "pageSize": page_size,
        "sortColumns": "EX_DIVIDEND_DATE",
        "sortTypes": -1,
    }
    url = f"{DIVIDEND_URL}?{urlencode(params)}"
    with httpx.Client(headers=HEADERS, trust_env=False, http2=False, timeout=20) as client:
        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()
    if not payload.get("success"):
        return []
    return payload.get("result", {}).get("data") or []


def fetch_dividend_yield_pct(code: str, current_price: float | None) -> float | None:
    """Return trailing 12-month cash dividend yield in percent."""
    if current_price is None or current_price <= 0:
        return None

    code = code.zfill(6)
    cache_key = f"div:{code}:{round(current_price, 2)}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        rows = _fetch_dividend_rows(code)
    except Exception as exc:
        logger.debug("Dividend fetch failed for %s: %s", code, exc)
        return None

    cutoff = datetime.now() - timedelta(days=365)
    cash_per_share = 0.0
    for row in rows:
        bonus = row.get("PRETAX_BONUS_RMB")
        ex_date_raw = row.get("EX_DIVIDEND_DATE")
        if bonus in (None, "", "-") or not ex_date_raw:
            continue
        try:
            ex_date = datetime.strptime(str(ex_date_raw)[:10], "%Y-%m-%d")
        except ValueError:
            continue
        if ex_date < cutoff:
            continue
        cash_per_share += float(bonus) / 10

    result = round(cash_per_share / current_price * 100, 2) if cash_per_share > 0 else 0.0
    _cache_set(cache_key, result)
    return result
