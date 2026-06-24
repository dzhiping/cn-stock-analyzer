"""Fetch A-share data and rank consecutive gain/loss streaks."""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from threading import Lock
from typing import Literal

import pandas as pd

from .config import CACHE_TTL_SECONDS, MAX_WORKERS, PAGE_SIZE, SCAN_LIMIT, SPOT_FETCH_WORKERS
from .dividend import fetch_dividend_yield_pct
from .sina_client import fetch_em_kline, fetch_kline, fetch_spot_page, fetch_tencent_qfq_kline
from .technical import build_analysis

logger = logging.getLogger(__name__)

_cache: dict = {}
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


def _fetch_spot() -> list[dict]:
    cached = _cache_get("spot")
    if cached is not None:
        return cached

    pages = (SCAN_LIMIT + PAGE_SIZE - 1) // PAGE_SIZE
    rows: list[dict] = []

    def fetch_page(page: int) -> list[dict]:
        if page > 1:
            time.sleep(0.08 * ((page - 1) % SPOT_FETCH_WORKERS))
        return fetch_spot_page(page, PAGE_SIZE)

    with ThreadPoolExecutor(max_workers=SPOT_FETCH_WORKERS) as pool:
        for page_rows in pool.map(fetch_page, range(1, pages + 1)):
            rows.extend(page_rows)

    rows.sort(key=lambda r: float(r.get("amount") or 0), reverse=True)
    rows = rows[:SCAN_LIMIT]
    _cache_set("spot", rows)
    return rows


def _is_valid_stock(name: str, code: str, volume: float) -> bool:
    if volume <= 0:
        return False
    if "ST" in name.upper():
        return False
    if code.startswith(("688", "8", "4", "920")):
        return False
    return True


def _calc_streak(pct_series: pd.Series) -> tuple[Literal["up", "down", "flat"], int, float]:
    direction: Literal["up", "down", "flat"] = "flat"
    streak = 0
    values = pct_series.tolist()
    for value in reversed(values):
        if value > 0:
            if direction in ("flat", "up"):
                direction = "up"
                streak += 1
            else:
                break
        elif value < 0:
            if direction in ("flat", "down"):
                direction = "down"
                streak += 1
            else:
                break
        else:
            break

    if streak == 0:
        return direction, streak, 0.0

    streak_values = values[-streak:]
    compound = 1.0
    for pct in streak_values:
        compound *= 1 + pct / 100
    cumulative_pct = round((compound - 1) * 100, 2)
    return direction, streak, cumulative_pct


def _calc_90d_return(hist: pd.DataFrame) -> float | None:
    closes = hist["收盘"].astype(float)
    if len(closes) < 60:
        return None
    window = min(90, len(closes))
    start_close = float(closes.iloc[-window])
    end_close = float(closes.iloc[-1])
    if start_close <= 0:
        return None
    return round((end_close / start_close - 1) * 100, 2)


def _resolve_float_cap_wan(float_cap_wan: float | None, market_cap_wan: float | None) -> float | None:
    if float_cap_wan and float_cap_wan > 0:
        return float_cap_wan
    if market_cap_wan and market_cap_wan > 0:
        return market_cap_wan
    return None


def _estimate_turnover(volume: float, close: float, float_cap_wan: float | None) -> float:
    if not float_cap_wan or float_cap_wan <= 0:
        return 0.0
    float_cap_yuan = float_cap_wan * 10000
    traded_value = volume * close
    if traded_value <= 0:
        return 0.0
    return round(traded_value / float_cap_yuan * 100, 4)


def _em_rows_to_dataframe(rows: list[dict]) -> pd.DataFrame:
    records = []
    for row in rows:
        records.append(
            {
                "日期": row["day"],
                "开盘": float(row["open"]),
                "收盘": float(row["close"]),
                "最高": float(row["high"]),
                "最低": float(row["low"]),
                "成交量": float(row["volume"]),
                "成交额": round(float(row["amount"]), 2),
                "振幅": round(float(row["amplitude"]), 2),
                "涨跌幅": round(float(row["pct"]), 2),
                "涨跌额": round(float(row["change"]), 2),
                "换手率": round(float(row["turnover"]), 4),
            }
        )
    return pd.DataFrame(records)


def _sina_kline_to_dataframe(
    klines: list[dict],
    *,
    float_cap_wan: float | None = None,
    em_rows: list[dict] | None = None,
) -> pd.DataFrame | None:
    if len(klines) < 5:
        return None

    em_by_day = {str(row["day"]): row for row in (em_rows or [])}
    records = []
    prev_close: float | None = None

    for row in klines:
        close = float(row["close"])
        open_price = float(row["open"])
        volume = float(row["volume"])
        day = row["day"]
        em = em_by_day.get(day)

        if em:
            pct = float(em["pct"])
            turnover = float(em["turnover"])
            amount = float(em["amount"])
            amplitude = float(em["amplitude"])
            change = float(em["change"])
        else:
            pct = (close / prev_close - 1) * 100 if prev_close else 0.0
            turnover = _estimate_turnover(volume, close, float_cap_wan)
            amount = volume * close
            amplitude = (float(row["high"]) - float(row["low"])) / open_price * 100 if open_price else 0.0
            change = close - (prev_close or close)

        records.append(
            {
                "日期": day,
                "开盘": open_price,
                "收盘": close,
                "最高": float(row["high"]),
                "最低": float(row["low"]),
                "成交量": volume,
                "成交额": round(amount, 2),
                "振幅": round(amplitude, 2),
                "涨跌幅": round(pct, 2),
                "涨跌额": round(change, 2),
                "换手率": round(turnover, 4),
            }
        )
        prev_close = close
    return pd.DataFrame(records)


def _tencent_rows_to_dataframe(rows: list[dict]) -> pd.DataFrame:
    records = []
    prev_close: float | None = None
    for row in rows:
        close = float(row["close"])
        open_price = float(row["open"])
        high = float(row["high"])
        low = float(row["low"])
        volume = float(row["volume"])
        pct = (close / prev_close - 1) * 100 if prev_close else 0.0
        amplitude = (high - low) / open_price * 100 if open_price else 0.0
        change = close - (prev_close or close)
        records.append(
            {
                "日期": row["day"],
                "开盘": open_price,
                "收盘": close,
                "最高": high,
                "最低": low,
                "成交量": volume,
                "成交额": round(volume * close, 2),
                "振幅": round(amplitude, 2),
                "涨跌幅": round(pct, 2),
                "涨跌额": round(change, 2),
                "换手率": 0.0,
            }
        )
        prev_close = close
    return pd.DataFrame(records)


def _build_hist_dataframe(
    code: str,
    symbol: str,
    *,
    float_cap_wan: float | None,
    market_cap_wan: float | None,
    spot_change_pct: float | None,
    spot_turnover_pct: float | None,
) -> pd.DataFrame | None:
    cap_wan = _resolve_float_cap_wan(float_cap_wan, market_cap_wan)

    # Tencent qfq is fast and matches Tonghuashun-style 90d returns; try it before slow EM fallbacks.
    tencent_rows = fetch_tencent_qfq_kline(symbol, datalen=90)
    if len(tencent_rows) >= 60:
        hist = _tencent_rows_to_dataframe(tencent_rows)
    else:
        em_rows = fetch_em_kline(code, datalen=90)
        if len(em_rows) >= 60:
            hist = _em_rows_to_dataframe(em_rows)
        else:
            klines = fetch_kline(symbol, datalen=90)
            hist = _sina_kline_to_dataframe(klines, float_cap_wan=cap_wan, em_rows=em_rows)

    if hist is None or hist.empty:
        return None

    if spot_change_pct is not None:
        hist.at[hist.index[-1], "涨跌幅"] = round(float(spot_change_pct), 2)
    if spot_turnover_pct is not None and float(spot_turnover_pct) > 0:
        hist.at[hist.index[-1], "换手率"] = round(float(spot_turnover_pct), 4)

    return hist


def _analyze_one(
    symbol: str,
    code: str,
    name: str,
    market_cap: float | None,
    float_cap_wan: float | None,
    market_cap_wan: float | None,
    spot_change_pct: float | None,
    spot_turnover_pct: float | None,
) -> dict | None:
    try:
        hist = _build_hist_dataframe(
            code,
            symbol,
            float_cap_wan=float_cap_wan,
            market_cap_wan=market_cap_wan,
            spot_change_pct=spot_change_pct,
            spot_turnover_pct=spot_turnover_pct,
        )
        if hist is None:
            return None

        return_90d_pct = _calc_90d_return(hist)
        if return_90d_pct is None:
            return None

        direction, streak, cumulative_pct = _calc_streak(hist["涨跌幅"].astype(float))

        analysis = build_analysis(hist, spot_change_pct=spot_change_pct)
        return {
            "code": code.zfill(6),
            "name": name,
            "market_cap": market_cap,
            "direction": direction,
            "streak_days": streak if direction in ("up", "down") else 0,
            "streak_cumulative_pct": cumulative_pct if direction in ("up", "down") else 0.0,
            "return_90d_pct": return_90d_pct,
            **analysis,
        }
    except Exception as exc:
        logger.debug("Failed to analyze %s: %s", code, exc)
        return None


def get_rankings(limit: int = 10, return_90d_limit: int = 20) -> dict:
    cached = _cache_get("rankings")
    if cached is not None:
        return cached

    spot_rows = _fetch_spot()
    candidates: list[dict] = []
    excluded_count = 0
    for row in spot_rows:
        code = str(row.get("code", "")).zfill(6)
        symbol = str(row.get("symbol", ""))
        name = str(row.get("name", ""))
        volume = float(row.get("volume") or 0)
        if not symbol or not _is_valid_stock(name, code, volume):
            excluded_count += 1
            continue
        market_cap_wan = float(row["mktcap"]) if row.get("mktcap") else None
        float_cap_wan = float(row["nmc"]) if row.get("nmc") else None
        candidates.append(
            {
                "symbol": symbol,
                "code": code,
                "name": name,
                "market_cap": market_cap_wan * 10000 if market_cap_wan else None,
                "float_cap_wan": float_cap_wan,
                "market_cap_wan": market_cap_wan,
                "spot_change_pct": float(row["changepercent"]) if row.get("changepercent") not in (None, "") else None,
                "spot_turnover_pct": float(row["turnoverratio"]) if row.get("turnoverratio") not in (None, "") else None,
            }
        )

    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(
                _analyze_one,
                item["symbol"],
                item["code"],
                item["name"],
                item["market_cap"],
                item["float_cap_wan"],
                item["market_cap_wan"],
                item["spot_change_pct"],
                item["spot_turnover_pct"],
            ): item["code"]
            for item in candidates
        }
        for future in as_completed(futures):
            item = future.result()
            if item:
                results.append(item)

    gainers = sorted(
        [r for r in results if r["direction"] == "up" and r["streak_days"] > 0],
        key=lambda x: x["streak_days"],
        reverse=True,
    )[:limit]

    losers = sorted(
        [r for r in results if r["direction"] == "down" and r["streak_days"] > 0],
        key=lambda x: x["streak_days"],
        reverse=True,
    )[:limit]

    top_90d_gainers = sorted(results, key=lambda x: x["return_90d_pct"], reverse=True)[:return_90d_limit]
    top_90d_losers = sorted(results, key=lambda x: x["return_90d_pct"])[:return_90d_limit]

    gainers = _enrich_dividend_yield(gainers)
    losers = _enrich_dividend_yield(losers)
    top_90d_gainers = _enrich_dividend_yield(top_90d_gainers)
    top_90d_losers = _enrich_dividend_yield(top_90d_losers)

    payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "scan_limit": SCAN_LIMIT,
        "spot_fetched": len(spot_rows),
        "sample_size": len(candidates),
        "excluded_count": excluded_count,
        "analyzed_count": len(results),
        "analyze_failed": len(candidates) - len(results),
        "top_gainers": _serialize_rows(gainers),
        "top_losers": _serialize_rows(losers),
        "top_90d_gainers": _serialize_rows(top_90d_gainers),
        "top_90d_losers": _serialize_rows(top_90d_losers),
        "disclaimer": "数据仅供参考，不构成投资建议。",
    }
    _cache_set("rankings", payload)
    return payload


def _enrich_dividend_yield(rows: list[dict]) -> list[dict]:
    enriched = []
    for row in rows:
        item = dict(row)
        item["dividend_yield_pct"] = fetch_dividend_yield_pct(item["code"], item.get("price"))
        enriched.append(item)
    return enriched


def _serialize_rows(rows: list[dict]) -> list[dict]:
    serialized = []
    for idx, row in enumerate(rows, start=1):
        serialized.append(
            {
                "rank": idx,
                "code": row["code"],
                "name": row["name"],
                "streak_days": row["streak_days"],
                "streak_cumulative_pct": row["streak_cumulative_pct"],
                "return_90d_pct": row.get("return_90d_pct"),
                "price": row["price"],
                "change_pct": row["change_pct"],
                "dividend_yield_pct": row.get("dividend_yield_pct"),
                "market_cap": row.get("market_cap"),
                "experience_index": row["experience_index"],
                "technical_index": row["technical_index"],
                "experience_summary": row["experience_summary"],
                "technical_summary": row["technical_summary"],
                "indicators": {
                    "ma": row["ma"],
                    "rsi": row["rsi"],
                    "macd": row["macd"],
                    "kdj": row["kdj"],
                    "volatility_annual_pct": row["volatility_annual_pct"],
                    "recent_20d_return_pct": row["recent_20d_return_pct"],
                    "avg_turnover_5d_pct": row["avg_turnover_5d_pct"],
                    "volume_trend_pct": row["volume_trend_pct"],
                },
            }
        )
    return serialized
