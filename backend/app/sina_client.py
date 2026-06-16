"""Sina Finance public APIs for A-share market data."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import time
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://finance.sina.com.cn/",
}

SPOT_URL = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
KLINE_URL = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
EM_KLINE_URL = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
TENCENT_QFQ_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"

EM_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Referer": "https://quote.eastmoney.com/",
}


def _secid(code: str) -> str:
    code = code.zfill(6)
    return f"1.{code}" if code.startswith("6") else f"0.{code}"


def _fetch_url(url: str, headers: dict | None = None) -> Any:
    hdrs = headers or HEADERS
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(headers=hdrs, trust_env=False, http2=False, timeout=30) as client:
                resp = client.get(url)
                resp.raise_for_status()
                return resp.json()
        except Exception as exc:
            last_error = exc
            try:
                proc = subprocess.run(
                    ["curl", "-sS", "--http1.1", "--connect-timeout", "20", "-H", f"User-Agent: {hdrs['User-Agent']}", url],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                return json.loads(proc.stdout)
            except Exception as curl_exc:
                last_error = curl_exc
        time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"请求失败: {last_error}")


def fetch_spot_page(page: int, num: int = 80) -> list[dict]:
    params = {
        "page": page,
        "num": num,
        "sort": "amount",
        "asc": 0,
        "node": "hs_a",
    }
    url = f"{SPOT_URL}?{urlencode(params)}"
    data = _fetch_url(url)
    return data if isinstance(data, list) else []


def fetch_kline(symbol: str, datalen: int = 90) -> list[dict]:
    params = {
        "symbol": symbol,
        "scale": 240,
        "ma": "no",
        "datalen": datalen,
    }
    url = f"{KLINE_URL}?{urlencode(params)}"
    data = _fetch_url(url)
    return data if isinstance(data, list) else []


def _parse_em_kline_line(line: str) -> dict[str, float | str] | None:
    parts = line.split(",")
    if len(parts) < 11:
        return None
    return {
        "day": parts[0],
        "open": float(parts[1]),
        "close": float(parts[2]),
        "high": float(parts[3]),
        "low": float(parts[4]),
        "volume": float(parts[5]),
        "amount": float(parts[6]),
        "amplitude": float(parts[7]),
        "pct": float(parts[8]),
        "change": float(parts[9]),
        "turnover": float(parts[10]),
    }


def fetch_em_kline(code: str, datalen: int = 90) -> list[dict]:
    """Fetch daily bars with official pct/turnover/amount from East Money."""
    params = {
        "secid": _secid(code),
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": 101,
        "fqt": 1,
        "beg": 0,
        "end": 20500000,
    }
    url = f"{EM_KLINE_URL}?{urlencode(params)}"
    try:
        payload = _fetch_url(url, headers=EM_HEADERS)
    except Exception as exc:
        logger.debug("East Money kline fetch failed for %s: %s", code, exc)
        return []

    rows: list[dict] = []
    for line in payload.get("data", {}).get("klines") or []:
        parsed = _parse_em_kline_line(line)
        if parsed:
            rows.append(parsed)
    if datalen and len(rows) > datalen:
        rows = rows[-datalen:]
    return rows


def fetch_tencent_qfq_kline(symbol: str, datalen: int = 90) -> list[dict]:
    """Fetch forward-adjusted (前复权) daily bars from Tencent Finance."""
    end_day = datetime.now()
    start_day = end_day - timedelta(days=max(datalen * 2, 160))
    limit = max(datalen * 3, 200)
    param = f"{symbol},day,{start_day.strftime('%Y-%m-%d')},{end_day.strftime('%Y-%m-%d')},{limit},qfq"
    url = f"{TENCENT_QFQ_URL}?param={param}"
    try:
        payload = _fetch_url(url)
    except Exception as exc:
        logger.debug("Tencent qfq kline fetch failed for %s: %s", symbol, exc)
        return []

    raw = payload
    if isinstance(raw, str):
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return []
        raw = json.loads(match.group())

    rows: list[dict] = []
    qfqday = (raw.get("data") or {}).get(symbol, {}).get("qfqday") or []
    for item in qfqday:
        if not item or len(item) < 6:
            continue
        rows.append(
            {
                "day": str(item[0]),
                "open": float(item[1]),
                "close": float(item[2]),
                "high": float(item[3]),
                "low": float(item[4]),
                "volume": float(item[5]),
            }
        )
    if datalen and len(rows) > datalen:
        rows = rows[-datalen:]
    return rows


def fetch_daily_turnover_map(code: str, datalen: int = 90) -> dict[str, dict[str, float]]:
    rows = fetch_em_kline(code, datalen)
    return {
        str(row["day"]): {"amount": float(row["amount"]), "turnover": float(row["turnover"])}
        for row in rows
    }
