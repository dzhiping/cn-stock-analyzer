"""Export ranking data to Excel files under the project data collect folder."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd

from .analyzer import get_rankings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPORT_DIR = PROJECT_ROOT / "data collect"


def _row_to_export_record(row: dict, list_type: str) -> dict:
    exp = row.get("experience_index") or {}
    tech = row.get("technical_index") or {}
    indicators = row.get("indicators") or {}
    ma = indicators.get("ma") or {}
    macd = indicators.get("macd") or {}
    kdj = indicators.get("kdj") or {}
    market_cap = row.get("market_cap")
    return {
        "榜单类型": list_type,
        "排名": row.get("rank"),
        "股票代码": row.get("code"),
        "股票名称": row.get("name"),
        "连续天数": row.get("streak_days"),
        "累计涨跌幅(%)": row.get("streak_cumulative_pct"),
        "90日涨跌幅(%)": row.get("return_90d_pct"),
        "现价": row.get("price"),
        "今日涨跌幅(%)": row.get("change_pct"),
        "股息率(%)": row.get("dividend_yield_pct"),
        "总市值(元)": market_cap,
        "经验指数": exp.get("score"),
        "经验评级": exp.get("level"),
        "投资技术指数": tech.get("score"),
        "技术评级": tech.get("level"),
        "RSI(14)": indicators.get("rsi"),
        "MACD信号": macd.get("signal"),
        "KDJ区域": kdj.get("zone"),
        "MA5": ma.get("ma5"),
        "MA10": ma.get("ma10"),
        "MA20": ma.get("ma20"),
        "近20日涨跌(%)": indicators.get("recent_20d_return_pct"),
        "年化波动率(%)": indicators.get("volatility_annual_pct"),
        "经验分析摘要": row.get("experience_summary"),
        "技术分析摘要": row.get("technical_summary"),
    }


def _build_summary_frame(data: dict) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"项目": "数据更新时间", "值": data.get("updated_at")},
            {"项目": "扫描上限", "值": data.get("scan_limit")},
            {"项目": "行情列表拉取数", "值": data.get("spot_fetched")},
            {"项目": "扫描候选股票数", "值": data.get("sample_size")},
            {"项目": "规则过滤排除数", "值": data.get("excluded_count")},
            {"项目": "有效分析股票数", "值": data.get("analyzed_count")},
            {"项目": "分析失败数", "值": data.get("analyze_failed")},
            {"项目": "连涨榜数量", "值": len(data.get("top_gainers") or [])},
            {"项目": "连跌榜数量", "值": len(data.get("top_losers") or [])},
            {"项目": "90日涨幅榜数量", "值": len(data.get("top_90d_gainers") or [])},
            {"项目": "90日跌幅榜数量", "值": len(data.get("top_90d_losers") or [])},
            {"项目": "免责声明", "值": data.get("disclaimer")},
        ]
    )


def _build_ranking_frame(rows: list[dict], list_type: str) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=["榜单类型", "排名", "股票代码", "股票名称"])
    return pd.DataFrame([_row_to_export_record(row, list_type) for row in rows])


def export_filename(for_date: datetime | None = None) -> str:
    date_str = (for_date or datetime.now()).strftime("%Y-%m-%d")
    return f"A股连涨连跌分析_{date_str}.xlsx"


def export_rankings_to_excel(
    data: dict | None = None,
    *,
    force_refresh: bool = False,
    filename: str | None = None,
) -> dict:
    if force_refresh:
        from . import analyzer as analyzer_module

        analyzer_module._cache.pop("rankings", None)
        analyzer_module._cache.pop("spot", None)

    if data is None:
        data = get_rankings(limit=10)

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    output_name = filename or export_filename()
    output_path = EXPORT_DIR / output_name

    summary_df = _build_summary_frame(data)
    gainers_df = _build_ranking_frame(data.get("top_gainers") or [], "连续涨幅前十")
    losers_df = _build_ranking_frame(data.get("top_losers") or [], "连续跌幅前十")
    gainers_90d_df = _build_ranking_frame(data.get("top_90d_gainers") or [], "90日涨幅前二十")
    losers_90d_df = _build_ranking_frame(data.get("top_90d_losers") or [], "90日跌幅前二十")
    combined_df = pd.concat([gainers_df, losers_df, gainers_90d_df, losers_90d_df], ignore_index=True)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="汇总", index=False)
        gainers_df.to_excel(writer, sheet_name="连续涨幅前十", index=False)
        losers_df.to_excel(writer, sheet_name="连续跌幅前十", index=False)
        gainers_90d_df.to_excel(writer, sheet_name="90日涨幅前二十", index=False)
        losers_90d_df.to_excel(writer, sheet_name="90日跌幅前二十", index=False)
        combined_df.to_excel(writer, sheet_name="全部榜单", index=False)

    return {
        "filename": output_name,
        "path": str(output_path),
        "relative_path": f"data collect/{output_name}",
        "updated_at": data.get("updated_at"),
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def is_workday(when: datetime | None = None) -> bool:
    current = when or datetime.now()
    return current.weekday() < 5


def run_scheduled_export() -> dict | None:
    if not is_workday():
        return None
    return export_rankings_to_excel(force_refresh=True)
