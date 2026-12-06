"use strict";

const state = { mode: "annual", period: null, group: "scale", query: "", g: null, gTerm: null, r: null };
const charts = new Map();
let data = null;

function $(id) { return document.getElementById(id); }
function esc(value) { return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])); }
function validNumber(value) { return typeof value === "number" && Number.isFinite(value); }

function yi(usd) {
  if (!validNumber(usd)) return "—";
  const scaled = usd / 1e8;
  const rounded = Math.round((scaled + Number.EPSILON) * 10) / 10;
  return rounded.toLocaleString("zh-CN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}
function money(value) {
  if (!validNumber(value)) return "—";
  return value.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function pct(value) {
  if (!validNumber(value)) return "—";
  const rounded = Math.round((value * 100 + Number.EPSILON) * 10) / 10;
  return `${rounded.toFixed(1)}%`;
}
function show(metric, value) {
  const kind = data.metrics[metric].kind;
  if (kind === "ratio") return pct(value);
  if (kind === "per_share") return validNumber(value) ? `${money(value)} 美元` : "—";
  if (kind === "shares") return validNumber(value) ? `${yi(value)} 亿股` : "—";
  return validNumber(value) ? `${yi(value)} 亿` : "—";
}
function chartValue(metric, value) {
  if (!validNumber(value)) return null;
  const kind = data.metrics[metric].kind;
  if (kind === "ratio") return value * 100;
  if (kind === "per_share") return value;
  if (kind === "shares") return value / 1e8;
  return value / 1e8;
}
function labelOf(row) {
  if (state.mode === "annual") return `${row.fy}财年`;
  return `${row.fy}${row.fp}`;
}
function rows() { return data.modes[state.mode]; }
function current() { return rows().find((row) => row.period_end === state.period && (state.mode === "annual" || row.fp === state.fp)) || rows().at(-1); }
function prior(row) {
  const list = rows();
  const index = list.indexOf(row);
  return index > 0 ? list[index - 1] : null;
}
function yoy(now, old) {
  if (!validNumber(now) || !validNumber(old) || old <= 0) return "—";
  const change = (now - old) / old * 100;
  const rounded = Math.round((change + Number.EPSILON) * 10) / 10;
  return `${rounded > 0 ? "+" : ""}${rounded.toFixed(1)}%`;
}

function valueEquity(c0, growth, terminalGrowth, discount, netCash, shares) {
  if (!(discount > terminalGrowth) || c0 <= 0 || !validNumber(netCash) || !shares) return null;
  let explicit = 0;
  let last = 0;
  for (let year = 1; year <= 10; year += 1) {
    last = c0 * (1 + growth) ** year;
    explicit += last / (1 + discount) ** year;
  }
  const terminal = last * (1 + terminalGrowth) / (discount - terminalGrowth);
  const terminalPv = terminal / (1 + discount) ** 10;
  const equity = explicit + terminalPv + netCash;
  return { perShare: equity / shares, equity, terminalWeight: terminalPv / equity, explicit, terminalPv };
}

function selectedMetrics() {
  const group = data.groups.find((item) => item.id === state.group);
  const keys = state.query
    ? Object.keys(data.metrics).filter((key) => `${data.metrics[key].label}${data.metrics[key].formula}`.toLowerCase().includes(state.query.toLowerCase()))
    : group.metrics;
  return keys;
}

function render() {
  const row = current();
  state.period = row.period_end;
  state.fp = row.fp;
  const previous = prior(row);
  const valuation = data.valuation;
  const base = valueEquity(valuation.c0, state.g, state.gTerm, state.r, valuation.net_cash, valuation.shares);
  $("workspace").innerHTML = `<div id="overview" class="section">
    <div class="page-head"><div><p class="eyebrow">COMPANY RESEARCH / APPLE</p><h1>苹果 <small>AAPL</small></h1>
    <div class="meta"><span class="live-dot">财务至 ${data.latest}</span><span>行情 ${valuation.price.date} 收盘 ${money(valuation.price.close)} 美元</span><span>SEC companyfacts · 10-K</span></div></div>
    <div class="head-controls"><button id="download-csv" type="button">导出财务</button></div></div>
    <div class="kpi-strip">
      <article class="kpi"><p class="kpi-label">净销售额</p><p class="kpi-value" data-kpi="revenue">${yi(row.values.revenue)}</p><p>亿美元 · ${yoy(row.values.revenue, previous?.values.revenue)}</p></article>
      <article class="kpi"><p class="kpi-label">净利润</p><p class="kpi-value" data-kpi="net_income">${yi(row.values.net_income)}</p><p>亿美元 · ${yoy(row.values.net_income, previous?.values.net_income)}</p></article>
      <article class="kpi"><p class="kpi-label">经营现金流</p><p class="kpi-value" data-kpi="cfo">${yi(row.values.cfo)}</p><p>亿美元 · 不是自由现金流</p></article>
      <article class="kpi"><p class="kpi-label">毛利率</p><p class="kpi-value">${pct(row.values.gross_margin)}</p><p>${labelOf(row)}</p></article>
    </div>
    <div class="controls" style="margin-top:16px"><label>报告期 <select id="report" aria-label="报告期">${rows().map((item) => `<option value="${item.period_end}|${item.fp}" ${item === row ? "selected" : ""}>${labelOf(item)} · ${item.period_end}${item.derived ? " · 差分" : ""}</option>`).join("")}</select></label>
    <div class="segmented" role="group" aria-label="窗口">${[["annual", "年度"], ["quarter", "单季"], ["ttm", "TTM"]].map(([id, name]) => `<button type="button" data-mode="${id}" class="${state.mode === id ? "active" : ""}" aria-pressed="${state.mode === id}">${name}</button>`).join("")}</div></div>
  </div>
  <nav class="section-nav" aria-label="页面章节"><a href="#financials">财务指标</a><a href="#profit-flow">利润流向</a><a href="#business">产品与地区</a><a href="#cash-quality">现金与股东回报</a><a href="#valuation">估值实验室</a><a href="#sources">数据来源</a></nav>
  <section id="financials" class="section"><div class="section-title"><h2>财务指标</h2><small>缺失保持空白 · 负基数不算普通同比</small></div>
    <div class="metric-toolbar"><div class="segmented">${data.groups.map((group) => `<button type="button" data-group="${group.id}" class="${state.group === group.id ? "active" : ""}">${group.label}</button>`).join("")}</div>
    <label class="metric-search"><input id="metric-search" type="search" placeholder="搜索指标" aria-label="搜索财务指标" value="${esc(state.query)}"></label></div>
    <div id="metric-content"></div></section>
  <section id="profit-flow" class="section"><div class="section-title"><h2>利润流向</h2><small>${labelOf(row)} · 苹果口径</small></div><div id="flow"></div></section>
  <section id="business" class="section"><div class="section-title"><h2>产品与地区</h2></div><div id="business-content"></div></section>
  <section id="cash-quality" class="section"><div class="section-title"><h2>现金与股东回报</h2></div><div class="chart-grid"><article class="chart-panel"><h3>简化股东现金与回购</h3><div class="chart-box"><canvas id="cash-chart"></canvas></div></article><article class="chart-panel"><h3>期末股本</h3><div class="chart-box"><canvas id="share-chart"></canvas></div></article></div>
    <p class="section-supplement">2018 财年及更早的期末股本与其后的稀释 EPS 可能处在拆股调整的不同归档上，曲线在这里断开解释，不计算跨拆股增长率。</p></section>
  <section id="valuation" class="section"><div class="section-title"><h2>估值实验室</h2><small>假设可改 · 行情固定在 ${valuation.price.date}</small></div>
    <div class="snapshot-banner"><div><h2>${money(valuation.price.close)} 美元 <span class="tag">收盘快照</span></h2><p>市值按 ${valuation.shares_date} 的期末股本计算，两个日期不同。</p></div><div><h2>基准公布值 ${money(valuation.published_per_share["基准"])} 美元</h2><p>五年现金复合增速 ${(valuation.cash_cagr_5y * 100).toFixed(1)}%</p></div></div>
    <div class="valuation-grid"><form id="assumption-form" class="assumption-panel"><h3>显式期假设</h3><div class="scenario-buttons">${Object.keys(valuation.presets).map((name) => `<button type="button" data-scenario="${name}">${name}</button>`).join("")}</div>
      <label>显式增速 % <input id="assumption-g" type="number" step="0.1" value="${(state.g * 100).toFixed(2)}"></label>
      <label>永续增长 % <input id="assumption-terminal" type="number" step="0.1" value="${(state.gTerm * 100).toFixed(2)}"></label>
      <label>折现率 % <input id="assumption-discount" type="number" step="0.1" value="${(state.r * 100).toFixed(2)}"></label>
    </form><div id="valuation-output"></div></div></section>
  <section id="sources" class="section"><div class="section-title"><h2>数据来源</h2></div><div class="source-grid">${data.sources.map((source) => `<article class="source-card"><h3>${esc(source.title)}</h3><a href="/evidence/${source.file}" target="_blank">查看原件</a></article>`).join("")}</div></section>`;
  $("workspace").setAttribute("aria-busy", "false");
  renderMetrics(row, previous);
  renderFlow(row);
  renderBusiness();
  renderCash();
  renderValuation(base);
  bind();
}

function renderMetrics(row, previous) {
  const keys = selectedMetrics();
  const box = $("metric-content");
  if (!keys.length) {
    box.innerHTML = `<div class="empty-state">没有匹配的指标。</div>`;
    return;
  }
  box.innerHTML = `<div class="table-wrap"><table class="metric-table"><thead><tr><th>指标</th><th>本期</th><th>上期</th><th>同比</th><th>口径</th></tr></thead><tbody>
    ${keys.map((key) => `<tr data-metric-row="${key}"><td>${data.metrics[key].label}</td><td>${show(key, row.values[key])}</td><td>${previous ? show(key, previous.values[key]) : "—"}</td><td>${data.metrics[key].kind === "stock" || data.metrics[key].kind === "shares" ? "存量不看普通同比" : yoy(row.values[key], previous?.values[key])}</td><td>${esc(data.metrics[key].formula)}</td></tr>`).join("")}
  </tbody></table></div><div class="chart-grid">${keys.slice(0, 4).map((key) => `<article class="chart-panel"><h3>${data.metrics[key].label}</h3><div class="chart-box"><canvas id="metric-${key}"></canvas></div></article>`).join("")}</div>`;
  keys.slice(0, 4).forEach((key) => plot(`metric-${key}`, rows().map(labelOf), rows().map((item) => chartValue(key, item.values[key])), data.metrics[key].kind === "ratio" ? "%" : "亿"));
}

function renderFlow(row) {
  const values = row.values;
  const other = validNumber(values.pretax) && validNumber(values.operating_income) ? values.pretax - values.operating_income : null;
  const items = [
    ["净销售额", values.revenue], ["营业成本", values.cost], ["毛利", values.gross_profit], ["研发", values.rd],
    ["销售及管理", values.sga], ["经营利润", values.operating_income], ["经营利润到税前的差额", other],
    ["税前利润", values.pretax], ["所得税", values.tax], ["净利润", values.net_income],
  ];
  $("flow").innerHTML = `<div class="table-wrap"><table><thead><tr><th>流向</th><th>金额（亿美元）</th></tr></thead><tbody>${items.map(([name, value]) => `<tr><td>${name}</td><td>${yi(value)}</td></tr>`).join("")}</tbody></table></div>
  <p class="section-supplement">经营利润到税前的差额是两个报表数相减，不是公司单列的科目。第四季流量由全年减去前三季得到。</p>`;
}

function renderBusiness() {
  const product = data.segments.product.at(-1);
  const geo = data.segments.geography.at(-1);
  const names = [["iphone", "iPhone"], ["mac", "Mac"], ["ipad", "iPad"], ["wearables", "可穿戴家居与配件"], ["services", "服务"]];
  $("business-content").innerHTML = `<p class="section-supplement">最新拆分财年 ${product.fy}，来源 ${esc(product.source_file)}。${product.reconciled_to_revenue ? "产品加服务等于合并收入。" : "这一年的拆分没有勾上收入。"}</p>
  <div class="chart-grid"><article class="chart-panel"><h3>2026 财年产品</h3><div class="chart-box"><canvas id="product-chart"></canvas></div></article><article class="chart-panel"><h3>2026 财年地区</h3><div class="chart-box"><canvas id="geo-chart"></canvas></div></article></div>
  <div class="table-wrap"><table><thead><tr><th>产品</th><th>亿美元</th><th>毛利率</th></tr></thead><tbody>
  ${names.map(([key, name]) => `<tr><td>${name}</td><td>${yi(product[key])}</td><td>${key === "services" && product.cost_services ? pct((product.services - product.cost_services) / product.services) : "—"}</td></tr>`).join("")}
  <tr><td>产品合计</td><td>${yi(product.products_total)}</td><td>${product.cost_products_total ? pct((product.products_total - product.cost_products_total) / product.products_total) : "—"}</td></tr>
  </tbody></table></div>
  <div class="table-wrap"><table><thead><tr><th>地区</th><th>亿美元</th></tr></thead><tbody>
  ${[["americas", "美洲"], ["europe", "欧洲"], ["greater_china", "大中华"], ["japan", "日本"], ["rest_of_asia_pacific", "亚太其余"]].map(([key, name]) => `<tr><td>${name}</td><td>${yi(geo[key])}</td></tr>`).join("")}
  </tbody></table></div>`;
  plot("product-chart", names.map((item) => item[1]), names.map((item) => product[item[0]] / 1e8), "亿", "bar");
  plot("geo-chart", ["美洲", "欧洲", "大中华", "日本", "亚太其余"], ["americas", "europe", "greater_china", "japan", "rest_of_asia_pacific"].map((key) => geo[key] / 1e8), "亿", "bar");
}

function renderCash() {
  const annual = data.modes.annual;
  plot("cash-chart", annual.map((row) => String(row.fy)), [
    { label: "简化股东现金", data: annual.map((row) => chartValue("simplified_cash", row.values.simplified_cash)) },
    { label: "回购", data: annual.map((row) => chartValue("buybacks", row.values.buybacks)) },
  ], "亿");
  plot("share-chart", annual.map((row) => String(row.fy)), annual.map((row) => chartValue("shares_end", row.values.shares_end)), "亿股");
}

function renderValuation(result) {
  const box = $("valuation-output");
  if (!result) {
    box.innerHTML = `<p role="alert">请输入有效参数：折现率必须大于永续增长，基期现金和净现金也必须可用。</p>`;
    return;
  }
  const price = data.valuation.price.close;
  box.innerHTML = `<div class="valuation-results"><article class="valuation-stat"><p>每股价值</p><strong>${money(result.perShare)} 美元</strong><small>终值占比 ${pct(result.terminalWeight)}</small></article>
  <article class="valuation-stat"><p>相对收盘价</p><strong>${money(price - result.perShare)} 美元</strong><small>${price > result.perShare ? "收盘价更高" : "模型价值更高"}</small></article>
  <article class="valuation-stat"><p>股权价值</p><strong>${yi(result.equity)} 亿</strong><small>含净现金</small></article></div>
  <p class="section-supplement">这是假设输出，不是目标价。默认反向增速 ${(data.valuation.reverse_growth * 100).toFixed(1)}%，对应公布的基准折现率和永续增长。</p>`;
}

function plot(id, labels, series, unit, type = "line") {
  const canvas = $(id);
  if (!canvas || typeof Chart === "undefined") return;
  charts.get(id)?.destroy();
  const sets = Array.isArray(series) && series[0]?.data ? series : [{ label: unit, data: series }];
  charts.set(id, new Chart(canvas, {
    type,
    data: { labels, datasets: sets.map((item, index) => ({ label: item.label || unit, data: item.data || item, borderWidth: 2, pointRadius: 2, tension: 0.2 })) },
    options: { responsive: true, maintainAspectRatio: false, animation: false, plugins: { legend: { position: "bottom" } }, scales: { y: { ticks: { callback: (value) => `${value}` } } } },
  }));
}

function bind() {
  $("report").addEventListener("change", (event) => {
    const [period, fp] = event.target.value.split("|");
    state.period = period;
    state.fp = fp;
    render();
  });
  document.querySelectorAll("[data-mode]").forEach((button) => button.addEventListener("click", () => {
    state.mode = button.dataset.mode;
    const list = rows();
    state.period = list.at(-1).period_end;
    state.fp = list.at(-1).fp;
    render();
  }));
  document.querySelectorAll("[data-group]").forEach((button) => button.addEventListener("click", () => {
    state.group = button.dataset.group;
    state.query = "";
    render();
  }));
  $("metric-search").addEventListener("input", (event) => {
    state.query = event.target.value;
    const row = current();
    renderMetrics(row, prior(row));
    $("metric-search").focus();
  });
  document.querySelectorAll("[data-scenario]").forEach((button) => button.addEventListener("click", () => {
    const preset = data.valuation.presets[button.dataset.scenario];
    state.g = preset.g;
    state.gTerm = preset.g_term;
    state.r = preset.r;
    render();
  }));
  ["assumption-g", "assumption-terminal", "assumption-discount"].forEach((id) => $(id).addEventListener("change", readAssumptions));
  $("download-csv").addEventListener("click", download);
  $("close-dialog").addEventListener("click", () => $("chart-dialog").close());
}

function readAssumptions() {
  state.g = Number($("assumption-g").value) / 100;
  state.gTerm = Number($("assumption-terminal").value) / 100;
  state.r = Number($("assumption-discount").value) / 100;
  renderValuation(valueEquity(data.valuation.c0, state.g, state.gTerm, state.r, data.valuation.net_cash, data.valuation.shares));
}

function download() {
  const header = ["期间", ...Object.keys(data.metrics)];
  const lines = [header.join(",")];
  rows().forEach((row) => lines.push([labelOf(row), ...Object.keys(data.metrics).map((key) => row.values[key] ?? "")].join(",")));
  const blob = new Blob([`\uFEFF苹果,AAPL\n${lines.join("\n")}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "apple-financials.csv";
  link.click();
}

fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  const preset = payload.valuation.presets["基准"];
  state.g = preset.g;
  state.gTerm = preset.g_term;
  state.r = preset.r;
  state.period = payload.latest;
  state.fp = "FY";
  render();
}).catch((error) => {
  $("workspace").innerHTML = `<p role="alert">研究数据没有读到：${esc(error.message)}</p>`;
  $("workspace").setAttribute("aria-busy", "false");
});
