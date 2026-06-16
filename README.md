# A股连涨连跌分析

无需注册即可使用的 Web 应用，查询中国 A 股市场中**连续涨幅前十**与**连续跌幅前十**的股票，并对每只股票提供：

- **经验指数**：综合动量、稳定性、流动性与近 20 日胜率
- **投资技术指数**：综合 RSI、MACD、KDJ、均线趋势与量能变化

## 快速启动

```bash
chmod +x start.sh
./start.sh
```

浏览器打开：**http://127.0.0.1:8000**

首次加载约需 1–3 分钟（需扫描并分析上千只股票），之后结果缓存 10 分钟。

## 导出 Excel

页面点击 **导出 Excel**，将当前查询结果保存到项目目录：

`data collect/A股连涨连跌分析_YYYY-MM-DD.xlsx`

Excel 包含 4 个工作表：汇总、连续涨幅前十、连续跌幅前十、全部榜单。

## 工作日定时导出

每个工作日 **16:30** 自动运行分析并导出 Excel 到 `data collect/` 文件夹：

```bash
chmod +x scripts/install_scheduler.sh scripts/uninstall_scheduler.sh scripts/daily_export.py
./scripts/install_scheduler.sh
```

手动测试定时任务：

```bash
source backend/.venv/bin/activate
PYTHONPATH=backend python3 scripts/daily_export.py
```

取消定时任务：

```bash
./scripts/uninstall_scheduler.sh
```

日志保存在 `data collect/logs/`。

## 开发模式

后端：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

## 说明

- 数据来自新浪财经公开行情接口，仅供参考，不构成投资建议
- 已过滤 ST 股、停牌、科创板（688）及北交所部分代码
- 按市值优先扫描活跃股票以提高响应速度
