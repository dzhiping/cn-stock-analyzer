"""CN Stock Analyzer API — no registration required."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .analyzer import get_rankings
from .export_excel import export_rankings_to_excel
from .stock_detail import get_stock_detail

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="A股连涨连跌分析",
    description="查询连续涨幅/跌幅前十股票，并提供经验指数与投资技术指数分析",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/rankings")
def rankings():
    try:
        return get_rankings(limit=10)
    except Exception as exc:
        logging.exception("Failed to fetch rankings")
        raise HTTPException(status_code=503, detail=f"数据获取失败: {exc}") from exc


@app.get("/api/stock/{code}")
def stock_detail(code: str):
    try:
        return get_stock_detail(code)
    except Exception as exc:
        logging.exception("Failed to fetch stock detail for %s", code)
        raise HTTPException(status_code=503, detail=f"详情获取失败: {exc}") from exc


@app.post("/api/export")
def export_rankings(force_refresh: bool = False):
    try:
        data = None if force_refresh else get_rankings(limit=10)
        return export_rankings_to_excel(data=data, force_refresh=force_refresh)
    except Exception as exc:
        logging.exception("Failed to export rankings")
        raise HTTPException(status_code=503, detail=f"导出失败: {exc}") from exc


if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        target = FRONTEND_DIR / full_path
        if target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIR / "index.html")
