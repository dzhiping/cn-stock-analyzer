"""Technical indicators and composite scoring for A-shares."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def calc_ma(closes: pd.Series) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for window in (5, 10, 20, 60):
        if len(closes) >= window:
            result[f"ma{window}"] = round(float(closes.tail(window).mean()), 2)
        else:
            result[f"ma{window}"] = None
    return result


def calc_rsi(closes: pd.Series, period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    delta = closes.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.rolling(period).mean().iloc[-1]
    avg_loss = loss.rolling(period).mean().iloc[-1]
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(float(100 - (100 / (1 + rs))), 2)


def calc_macd(closes: pd.Series) -> dict[str, float | None]:
    if len(closes) < 26:
        return {"dif": None, "dea": None, "macd": None, "signal": None}
    ema12 = _ema(closes, 12)
    ema26 = _ema(closes, 26)
    dif = ema12 - ema26
    dea = _ema(dif, 9)
    macd = (dif - dea) * 2
    dif_v = float(dif.iloc[-1])
    dea_v = float(dea.iloc[-1])
    macd_v = float(macd.iloc[-1])
    signal = "金叉" if dif_v > dea_v and dif.iloc[-2] <= dea.iloc[-2] else (
        "死叉" if dif_v < dea_v and dif.iloc[-2] >= dea.iloc[-2] else (
            "多头" if dif_v > dea_v else "空头"
        )
    )
    return {
        "dif": round(dif_v, 3),
        "dea": round(dea_v, 3),
        "macd": round(macd_v, 3),
        "signal": signal,
    }


def calc_kdj(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 9) -> dict[str, float | None]:
    if len(close) < n:
        return {"k": None, "d": None, "j": None, "zone": None}
    low_n = low.rolling(n).min()
    high_n = high.rolling(n).max()
    rsv = (close - low_n) / (high_n - low_n).replace(0, np.nan) * 100
    rsv = rsv.fillna(50)
    k = rsv.ewm(com=2, adjust=False).mean()
    d = k.ewm(com=2, adjust=False).mean()
    j = 3 * k - 2 * d
    k_v, d_v, j_v = float(k.iloc[-1]), float(d.iloc[-1]), float(j.iloc[-1])
    zone = "超买" if j_v > 80 else "超卖" if j_v < 20 else "中性"
    return {"k": round(k_v, 2), "d": round(d_v, 2), "j": round(j_v, 2), "zone": zone}


def calc_volatility(closes: pd.Series, window: int = 20) -> float | None:
    if len(closes) < window + 1:
        return None
    returns = closes.pct_change().dropna().tail(window)
    return round(float(returns.std() * np.sqrt(252) * 100), 2)


def build_analysis(hist: pd.DataFrame, spot_change_pct: float | None = None) -> dict:
    """Build technical metrics and composite indices from OHLCV history."""
    hist = hist.sort_values("日期").reset_index(drop=True)
    closes = hist["收盘"].astype(float)
    highs = hist["最高"].astype(float)
    lows = hist["最低"].astype(float)
    volumes = hist["成交量"].astype(float)
    pct_changes = hist["涨跌幅"].astype(float)

    ma = calc_ma(closes)
    rsi = calc_rsi(closes)
    macd = calc_macd(closes)
    kdj = calc_kdj(highs, lows, closes)
    volatility = calc_volatility(closes)

    latest_close = float(closes.iloc[-1])
    ma_alignment = 0
    for key in ("ma5", "ma10", "ma20"):
        val = ma.get(key)
        if val is not None:
            ma_alignment += 1 if latest_close > val else -1

    recent_return = _calc_recent_return(closes)

    avg_turnover = None
    if "换手率" in hist.columns and len(hist) >= 5:
        recent_turnover = hist["换手率"].astype(float).tail(5)
        positive = recent_turnover[recent_turnover > 0]
        if len(positive) > 0:
            avg_turnover = round(float(positive.mean()), 2)

    vol_trend = None
    if len(volumes) >= 10:
        recent_vol = float(volumes.tail(5).mean())
        prev_vol = float(volumes.iloc[-10:-5].mean())
        if prev_vol > 0:
            vol_trend = round((recent_vol / prev_vol - 1) * 100, 2)

    latest_change = spot_change_pct if spot_change_pct is not None else float(pct_changes.iloc[-1])

    experience_score = _experience_index(recent_return, volatility, avg_turnover, pct_changes)
    technical_score = _technical_index(rsi, macd, kdj, ma_alignment, vol_trend)

    return {
        "price": latest_close,
        "change_pct": round(float(latest_change), 2),
        "ma": ma,
        "rsi": rsi,
        "macd": macd,
        "kdj": kdj,
        "volatility_annual_pct": volatility,
        "recent_20d_return_pct": recent_return,
        "avg_turnover_5d_pct": avg_turnover,
        "volume_trend_pct": vol_trend,
        "ma_alignment": ma_alignment,
        "experience_index": experience_score,
        "technical_index": technical_score,
        "experience_summary": _experience_summary(experience_score),
        "technical_summary": _technical_summary(technical_score, rsi, macd, kdj),
    }


def _calc_recent_return(closes: pd.Series) -> float | None:
    for days in (20, 10, 5):
        if len(closes) >= days + 1:
            return round(float((closes.iloc[-1] / closes.iloc[-days - 1] - 1) * 100), 2)
    return None


def _weighted_score(parts: list[tuple[float | None, float]]) -> float:
    usable = [(score, weight) for score, weight in parts if score is not None]
    if not usable:
        return 50.0
    total_weight = sum(weight for _, weight in usable)
    if total_weight <= 0:
        return 50.0
    return round(sum(score * weight for score, weight in usable) / total_weight, 1)


def _experience_index(
    recent_return: float | None,
    volatility: float | None,
    avg_turnover: float | None,
    pct_changes: pd.Series,
) -> dict:
    """经验指数: liquidity, stability, momentum from recent trading behavior."""
    momentum = None
    if recent_return is not None:
        momentum = max(0, min(100, 50 + recent_return * 2))

    stability = None
    if volatility is not None:
        stability = max(0, min(100, 100 - volatility * 1.5))

    liquidity = None
    if avg_turnover is not None and avg_turnover > 0:
        liquidity = max(0, min(100, min(avg_turnover, 20) * 5))

    win_rate = None
    window = min(20, len(pct_changes))
    if window >= 5:
        wins = (pct_changes.tail(window) > 0).sum()
        win_rate = wins / window * 100

    total = _weighted_score(
        [
            (momentum, 0.3),
            (stability, 0.25),
            (liquidity, 0.2),
            (win_rate, 0.25),
        ]
    )
    return {
        "score": total,
        "momentum": round(momentum, 1) if momentum is not None else None,
        "stability": round(stability, 1) if stability is not None else None,
        "liquidity": round(liquidity, 1) if liquidity is not None else None,
        "win_rate_20d": round(win_rate, 1) if win_rate is not None else None,
        "level": _score_level(total),
    }


def _technical_index(
    rsi: float | None,
    macd: dict,
    kdj: dict,
    ma_alignment: int,
    vol_trend: float | None,
) -> dict:
    """投资技术指数: composite of classic technical signals."""
    rsi_score = None
    if rsi is not None:
        if rsi < 30:
            rsi_score = 75.0
        elif rsi > 70:
            rsi_score = 25.0
        else:
            rsi_score = 50 + (50 - rsi) * 0.3

    macd_score = None
    signal = macd.get("signal")
    if signal in ("金叉", "多头"):
        macd_score = 70.0
    elif signal in ("死叉", "空头"):
        macd_score = 30.0
    elif signal is not None:
        macd_score = 50.0

    kdj_score = None
    zone = kdj.get("zone")
    if zone == "超卖":
        kdj_score = 72.0
    elif zone == "超买":
        kdj_score = 28.0
    elif zone is not None:
        kdj_score = 50.0

    trend_score = max(0, min(100, 50 + ma_alignment * 10))

    volume_score = None
    if vol_trend is not None:
        volume_score = max(0, min(100, 50 + vol_trend * 0.5))

    total = _weighted_score(
        [
            (rsi_score, 0.2),
            (macd_score, 0.25),
            (kdj_score, 0.2),
            (trend_score, 0.25),
            (volume_score, 0.1),
        ]
    )
    return {
        "score": total,
        "rsi_component": round(rsi_score, 1) if rsi_score is not None else None,
        "macd_component": round(macd_score, 1) if macd_score is not None else None,
        "kdj_component": round(kdj_score, 1) if kdj_score is not None else None,
        "trend_component": round(trend_score, 1),
        "volume_component": round(volume_score, 1) if volume_score is not None else None,
        "level": _score_level(total),
    }


def _score_level(score: float) -> str:
    if score >= 75:
        return "优秀"
    if score >= 60:
        return "良好"
    if score >= 45:
        return "中性"
    if score >= 30:
        return "偏弱"
    return "较差"


def _experience_summary(score: dict) -> str:
    def fmt(key: str, label: str, suffix: str = "") -> str:
        value = score.get(key)
        return f"{label} {value}{suffix}" if value is not None else f"{label} —"

    parts = [
        fmt("win_rate_20d", "近20日胜率", "%"),
        fmt("momentum", "动量"),
        fmt("stability", "稳定性"),
        fmt("liquidity", "流动性"),
    ]
    return "；".join(parts) + f"。综合评级：{score['level']}"


def _technical_summary(score: dict, rsi: float | None, macd: dict, kdj: dict) -> str:
    rsi_text = f"RSI {rsi}" if rsi is not None else "RSI 数据不足"
    macd_text = f"MACD {macd.get('signal', '—')}"
    kdj_text = f"KDJ {kdj.get('zone', '—')}"
    return f"{rsi_text}；{macd_text}；{kdj_text}。综合评级：{score['level']}"
