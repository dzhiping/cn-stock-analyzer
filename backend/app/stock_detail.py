"""East Money F10 APIs for stock industry and fund holdings."""

from __future__ import annotations

import json
import logging
import subprocess
import time
from threading import Lock
from typing import Any

import httpx

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://emweb.securities.eastmoney.com/",
}

COMPANY_URL = "https://emweb.securities.eastmoney.com/PC_HSF10/CompanySurvey/PageAjax"
EM_STOCK_URL = "https://push2.eastmoney.com/api/qt/stock/get"
FUND_HOLD_URL = "https://emweb.securities.eastmoney.com/PC_HSF10/ShareholderResearch/PageAjax"

CACHE_TTL_SECONDS = 3600
_cache: dict[str, dict] = {}
_cache_lock = Lock()


def _cache_get(key: str):
    with _cache_lock:
        item = _cache.get(key)
        if item and time.time() - item["ts"] < CACHE_TTL_SECONDS:
            return item["data"]
    return None


def _cache_set(key: str, data: Any):
    with _cache_lock:
        _cache[key] = {"ts": time.time(), "data": data}


def _em_code(code: str) -> str:
    code = code.zfill(6)
    return f"SH{code}" if code.startswith("6") else f"SZ{code}"


def _exchange_board(code: str) -> str:
    code = code.zfill(6)
    if code.startswith("688"):
        return "科创板"
    if code.startswith("6"):
        return "沪市主板"
    if code.startswith(("000", "001", "002", "003")):
        return "深市主板"
    if code.startswith("300"):
        return "创业板"
    return "深市"


def _fetch_json(url: str, params: dict, headers: dict | None = None) -> Any:
    hdrs = headers or HEADERS
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(headers=hdrs, trust_env=False, http2=False, timeout=25) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            last_error = exc
            try:
                query = "&".join(f"{k}={v}" for k, v in params.items())
                full_url = f"{url}?{query}"
                proc = subprocess.run(
                    ["curl", "-sS", "--http1.1", "--connect-timeout", "20", "-H", f"User-Agent: {hdrs['User-Agent']}", full_url],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return json.loads(proc.stdout)
            except Exception as curl_exc:
                last_error = curl_exc
        time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"请求失败: {last_error}")


def _secid(code: str) -> str:
    code = code.zfill(6)
    return f"1.{code}" if code.startswith("6") else f"0.{code}"


EM_QUOTE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://quote.eastmoney.com/",
}


def fetch_concepts(code: str) -> list[str]:
    try:
        payload = _fetch_json(
            EM_STOCK_URL,
            {"secid": _secid(code), "fields": "f129"},
            headers=EM_QUOTE_HEADERS,
        )
        concepts = str((payload.get("data") or {}).get("f129") or "").strip()
        return [item for item in concepts.split(",") if item][:8]
    except Exception as exc:
        logger.debug("Concept fetch failed for %s: %s", code, exc)
        return []


def fetch_company_profile(code: str) -> dict:
    payload = _fetch_json(COMPANY_URL, {"code": _em_code(code)})
    profile = (payload.get("jbzl") or [{}])[0]
    industry = profile.get("EM2016") or profile.get("INDUSTRYCSRC1") or "—"
    province = profile.get("PROVINCE") or ""
    exchange = _exchange_board(code)
    region_board = f"{province} · {exchange}" if province else exchange
    return {
        "industry": industry,
        "region_board": region_board,
        "concepts": fetch_concepts(code),
    }


def fetch_top_funds(code: str, limit: int = 8) -> list[dict]:
    payload = _fetch_json(FUND_HOLD_URL, {"code": _em_code(code)})
    funds = payload.get("jjcg") or []
    funds.sort(key=lambda x: float(x.get("TOTALSHARES_RATIO") or 0), reverse=True)
    result = []
    for item in funds[:limit]:
        ratio = float(item.get("TOTALSHARES_RATIO") or 0)
        hold_value = float(item.get("HOLD_VALUE") or 0)
        result.append(
            {
                "fund_code": item.get("FUND_CODE") or item.get("HOLDER_CODE") or "—",
                "fund_name": item.get("HOLDER_NAME") or "—",
                "hold_ratio_pct": round(ratio, 4),
                "hold_value": hold_value,
                "report_date": (item.get("REPORT_DATE") or "")[:10],
            }
        )
    return result


def get_stock_detail(code: str) -> dict:
    code = code.zfill(6)
    cached = _cache_get(f"detail:{code}")
    if cached is not None:
        return cached

    profile = fetch_company_profile(code)
    funds = fetch_top_funds(code)
    payload = {
        "code": code,
        "industry": profile["industry"],
        "region_board": profile["region_board"],
        "concepts": profile["concepts"],
        "top_funds": funds,
    }
    _cache_set(f"detail:{code}", payload)
    return payload
