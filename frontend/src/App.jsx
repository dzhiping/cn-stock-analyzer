import { useCallback, useEffect, useMemo, useState } from "react";

function scoreClass(score) {
  if (score >= 60) return "good";
  if (score >= 45) return "warn";
  return "bad";
}

function levelClass(level) {
  if (level === "优秀" || level === "良好") return "good";
  if (level === "中性") return "warn";
  if (level === "偏弱" || level === "较差") return "bad";
  return "";
}

function stripSummaryRating(text) {
  if (!text) return "";
  return text.replace(/。综合评级：[^。]+$/, "");
}

function ScoreHeadline({ score, level }) {
  return (
    <div className="score-headline">
      <div className={`score-value ${scoreClass(score)}`}>{score}</div>
      {level ? <span className={`score-level ${levelClass(level)}`}>{level}</span> : null}
    </div>
  );
}

function formatCap(value) {
  if (value == null) return "—";
  if (value >= 1e12) return `${(value / 1e12).toFixed(2)} 万亿`;
  if (value >= 1e8) return `${(value / 1e8).toFixed(2)} 亿`;
  return `${value.toLocaleString()} 元`;
}

function formatPct(value) {
  if (value == null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value}%`;
}

function formatNum(value, suffix = "") {
  if (value == null) return "—";
  return `${value}${suffix}`;
}

function formatHoldValue(value) {
  if (value == null || value === 0) return "—";
  if (value >= 1e8) return `${(value / 1e8).toFixed(2)} 亿`;
  if (value >= 1e4) return `${(value / 1e4).toFixed(2)} 万`;
  return `${value.toLocaleString()} 元`;
}

function StockCard({ stock, type, mode = "streak", active, onSelect }) {
  const isUp = type === "up";
  return (
    <div
      className={`stock-card ${active ? "active" : ""}`}
      onClick={() => onSelect(stock)}
    >
      <div className="stock-top">
        <div className="rank">{stock.rank}</div>
        <div className="stock-name">
          <strong>{stock.name}</strong>
          <span>{stock.code}</span>
        </div>
        <div className={`streak ${type}`}>
          {mode === "90d" ? (
            <>90日 {formatPct(stock.return_90d_pct)}</>
          ) : (
            <>
              连{isUp ? "涨" : "跌"} {stock.streak_days} 天
              <span className="streak-cum"> {formatPct(stock.streak_cumulative_pct)}</span>
            </>
          )}
        </div>
      </div>
      <div className="mini-scores">
        <span className="chip">现价 ¥{stock.price}</span>
        <span className="chip">今日 {stock.change_pct > 0 ? "+" : ""}{stock.change_pct}%</span>
        <span className="chip">股息率 {stock.dividend_yield_pct != null ? `${stock.dividend_yield_pct}%` : "—"}</span>
        <span className="chip">经验指数 {stock.experience_index.score} · {stock.experience_index.level}</span>
        <span className="chip">技术指数 {stock.technical_index.score} · {stock.technical_index.level}</span>
      </div>
    </div>
  );
}

function DetailPanel({ stock, type, extra, extraLoading, extraError }) {
  if (!stock) {
    return (
      <div className="detail empty">
        点击列表中的股票，查看经验指数、投资技术指数、行业板块及基金持股详情
      </div>
    );
  }

  const { experience_index: exp, technical_index: tech, indicators } = stock;

  const is90d = type === "90d_up" || type === "90d_down";
  const isUp = type === "up" || type === "90d_up";

  return (
    <div className="detail">
      <h3>
        {stock.name} ({stock.code})
      </h3>
      <div className="detail-sub">
        {is90d ? (
          <>
            过去90日涨跌 {formatPct(stock.return_90d_pct)} · 股息率 {stock.dividend_yield_pct != null ? `${stock.dividend_yield_pct}%` : "—"} · 总市值 {formatCap(stock.market_cap)}
          </>
        ) : (
          <>
            连续{isUp ? "上涨" : "下跌"} {stock.streak_days} 天
            （累计 {formatPct(stock.streak_cumulative_pct)}）· 90日 {formatPct(stock.return_90d_pct)} · 股息率 {stock.dividend_yield_pct != null ? `${stock.dividend_yield_pct}%` : "—"} · 总市值 {formatCap(stock.market_cap)}
          </>
        )}
      </div>

      <div className="extra-section">
        <h4>行业与板块</h4>
        {extraLoading && <p className="extra-muted">正在加载行业与基金持股数据…</p>}
        {extraError && <p className="extra-error">{extraError}</p>}
        {extra && (
          <>
            <div className="extra-grid">
              <div className="extra-item">
                <label>所属行业</label>
                <span>{extra.industry}</span>
              </div>
              <div className="extra-item">
                <label>地域板块</label>
                <span>{extra.region_board}</span>
              </div>
            </div>
            {extra.concepts?.length > 0 && (
              <div className="concept-row">
                {extra.concepts.map((tag) => (
                  <span key={tag} className="concept-tag">{tag}</span>
                ))}
              </div>
            )}

            <h4 style={{ marginTop: 20 }}>基金持股比例较高</h4>
            {extra.top_funds?.length > 0 ? (
              <div className="fund-table-wrap">
                <table className="fund-table">
                  <thead>
                    <tr>
                      <th>基金代码</th>
                      <th>基金名称</th>
                      <th>持股比例</th>
                      <th>持股市值</th>
                      <th>报告期</th>
                    </tr>
                  </thead>
                  <tbody>
                    {extra.top_funds.map((fund) => (
                      <tr key={`${fund.fund_code}-${fund.report_date}`}>
                        <td>{fund.fund_code}</td>
                        <td>{fund.fund_name}</td>
                        <td>{fund.hold_ratio_pct}%</td>
                        <td>{formatHoldValue(fund.hold_value)}</td>
                        <td>{fund.report_date || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="extra-muted">暂无基金持股数据</p>
            )}
          </>
        )}
      </div>

      <div className="score-grid">
        <div className="score-card">
          <h4>经验指数</h4>
          <ScoreHeadline score={exp.score} level={exp.level} />
          <p>{stripSummaryRating(stock.experience_summary)}</p>
          <p className="score-breakdown" style={{ marginTop: 8 }}>
            子项得分（0–100）动量 {formatNum(exp.momentum)} · 稳定性 {formatNum(exp.stability)} · 流动性 {formatNum(exp.liquidity)} · 20日胜率 {formatNum(exp.win_rate_20d, "%")}
          </p>
        </div>
        <div className="score-card">
          <h4>投资技术指数</h4>
          <ScoreHeadline score={tech.score} level={tech.level} />
          <p>{stripSummaryRating(stock.technical_summary)}</p>
          <p className="score-breakdown" style={{ marginTop: 8 }}>
            子项得分（0–100）RSI {formatNum(tech.rsi_component)} · MACD {formatNum(tech.macd_component)} · KDJ {formatNum(tech.kdj_component)} · 趋势 {formatNum(tech.trend_component)} · 量能 {formatNum(tech.volume_component)}
          </p>
        </div>
      </div>

      <div className="indicator-grid">
        <div className="indicator">
          <label>MA5 / MA10 / MA20</label>
          <span>
            {indicators.ma.ma5 ?? "—"} / {indicators.ma.ma10 ?? "—"} / {indicators.ma.ma20 ?? "—"}
          </span>
        </div>
        <div className="indicator">
          <label>RSI(14)</label>
          <span>{indicators.rsi ?? "—"}</span>
        </div>
        <div className="indicator">
          <label>MACD</label>
          <span>{indicators.macd.signal ?? "—"} ({indicators.macd.dif ?? "—"})</span>
        </div>
        <div className="indicator">
          <label>KDJ</label>
          <span>{indicators.kdj.zone ?? "—"} K{indicators.kdj.k ?? "—"} D{indicators.kdj.d ?? "—"}</span>
        </div>
        <div className="indicator">
          <label>年化波动率</label>
          <span>{indicators.volatility_annual_pct ?? "—"}%</span>
        </div>
        <div className="indicator">
          <label>近20日涨跌</label>
          <span>{indicators.recent_20d_return_pct ?? "—"}%</span>
        </div>
        <div className="indicator">
          <label>5日平均换手</label>
          <span>{indicators.avg_turnover_5d_pct ?? "—"}%</span>
        </div>
        <div className="indicator">
          <label>量能变化</label>
          <span>{indicators.volume_trend_pct ?? "—"}%</span>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [extra, setExtra] = useState(null);
  const [extraLoading, setExtraLoading] = useState(false);
  const [extraError, setExtraError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportInfo, setExportInfo] = useState("");

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch("/api/rankings");
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "请求失败");
      }
      const json = await res.json();
      setData(json);
      setSelected(null);
      setExtra(null);
      setExtraError("");
    } catch (err) {
      setError(err.message || "加载失败，请稍后重试");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const selectedStock = useMemo(() => {
    if (!data || !selected) return null;
    const listMap = {
      up: data.top_gainers,
      down: data.top_losers,
      "90d_up": data.top_90d_gainers,
      "90d_down": data.top_90d_losers,
    };
    const list = listMap[selected.type];
    return list?.find((item) => item.code === selected.code) || null;
  }, [data, selected]);

  useEffect(() => {
    if (!selectedStock) {
      setExtra(null);
      setExtraError("");
      return;
    }

    let cancelled = false;
    setExtraLoading(true);
    setExtraError("");
    setExtra(null);

    fetch(`/api/stock/${selectedStock.code}`)
      .then(async (res) => {
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || "详情加载失败");
        }
        return res.json();
      })
      .then((json) => {
        if (!cancelled) setExtra(json);
      })
      .catch((err) => {
        if (!cancelled) setExtraError(err.message || "详情加载失败");
      })
      .finally(() => {
        if (!cancelled) setExtraLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedStock?.code]);

  const handleExport = useCallback(async () => {
    if (!data) return;
    setExporting(true);
    setExportInfo("");
    try {
      const res = await fetch("/api/export", { method: "POST" });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "导出失败");
      }
      const json = await res.json();
      setExportInfo(`已导出至 ${json.relative_path}`);
    } catch (err) {
      setExportInfo(err.message || "导出失败");
    } finally {
      setExporting(false);
    }
  }, [data]);

  return (
    <div className="page">
      <header className="hero">
        <h1>A股连涨连跌分析</h1>
        <p>
          按成交额扫描沪深 A 股活跃股票（默认约 1500 只，不含科创板），展示连续涨跌幅前十、90 日涨跌幅前二十，
          并为每只股票提供经验指数、投资技术指数、行业板块及基金持股分析。无需注册，打开即用。
        </p>
      </header>

      <div className="toolbar">
        <div className="meta">
          {data
            ? `更新时间：${data.updated_at} · 候选 ${data.sample_size} 只 · 有效分析 ${data.analyzed_count} 只${data.analyze_failed ? ` · 失败 ${data.analyze_failed}` : ""}`
            : "正在连接数据源…"}
        </div>
        <div className="toolbar-actions">
          <button className="btn btn-secondary" onClick={handleExport} disabled={!data || exporting || loading}>
            {exporting ? "导出中…" : "导出 Excel"}
          </button>
          <button className="btn" onClick={fetchData} disabled={loading}>
            {loading ? "刷新中…" : "刷新数据"}
          </button>
        </div>
      </div>

      {exportInfo && <div className="export-info">{exportInfo}</div>}

      {loading && !data && <div className="loading">首次加载需要 3–8 分钟（约 1500 只股票），正在拉取 K 线并分析…</div>}
      {error && <div className="error">{error}</div>}

      {data && (
        <>
          <div className="grid">
            <section className="panel">
              <div className="panel-header">
                <h2>连续涨幅前十</h2>
                <span className="badge up">连涨榜</span>
              </div>
              <div className="stock-list">
                {data.top_gainers.map((stock) => (
                  <StockCard
                    key={stock.code}
                    stock={stock}
                    type="up"
                    active={selected?.code === stock.code && selected?.type === "up"}
                    onSelect={(item) => setSelected({ code: item.code, type: "up" })}
                  />
                ))}
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2>连续跌幅前十</h2>
                <span className="badge down">连跌榜</span>
              </div>
              <div className="stock-list">
                {data.top_losers.map((stock) => (
                  <StockCard
                    key={stock.code}
                    stock={stock}
                    type="down"
                    active={selected?.code === stock.code && selected?.type === "down"}
                    onSelect={(item) => setSelected({ code: item.code, type: "down" })}
                  />
                ))}
              </div>
            </section>
          </div>

          <div className="grid">
            <section className="panel">
              <div className="panel-header">
                <h2>90日涨幅前二十</h2>
                <span className="badge up">90日榜</span>
              </div>
              <div className="stock-list">
                {data.top_90d_gainers.map((stock) => (
                  <StockCard
                    key={`90up-${stock.code}`}
                    stock={stock}
                    type="up"
                    mode="90d"
                    active={selected?.code === stock.code && selected?.type === "90d_up"}
                    onSelect={(item) => setSelected({ code: item.code, type: "90d_up" })}
                  />
                ))}
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2>90日跌幅前二十</h2>
                <span className="badge down">90日榜</span>
              </div>
              <div className="stock-list">
                {data.top_90d_losers.map((stock) => (
                  <StockCard
                    key={`90down-${stock.code}`}
                    stock={stock}
                    type="down"
                    mode="90d"
                    active={selected?.code === stock.code && selected?.type === "90d_down"}
                    onSelect={(item) => setSelected({ code: item.code, type: "90d_down" })}
                  />
                ))}
              </div>
            </section>
          </div>

          <DetailPanel
            stock={selectedStock}
            type={selected?.type}
            extra={extra}
            extraLoading={extraLoading}
            extraError={extraError}
          />
        </>
      )}

      <footer className="footer">
        {data?.disclaimer || "数据仅供参考，不构成投资建议。"}
        <br />
        数据来源：新浪财经公开行情，结果缓存 10 分钟。
      </footer>
    </div>
  );
}
