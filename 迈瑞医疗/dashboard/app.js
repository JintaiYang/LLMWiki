"use strict";

const state = { mode: "annual", period: null, fp: "FY", group: "scale", query: "", g: null, gTerm: null, r: null };
const charts = new Map();
let data = null;

function $(id) { return document.getElementById(id); }
function esc(value) { return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])); }
function validNumber(value) { return typeof value === "number" && Number.isFinite(value); }

function yi(yuan) {
  if (!validNumber(yuan)) return "—";
  const scaled = yuan / 1e8;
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
  if (kind === "days") return validNumber(value) ? `${Math.round(value)} 天` : "—";
  if (kind === "per_share") return validNumber(value) ? `${money(value)} 元` : "—";
  if (kind === "shares") return validNumber(value) ? `${yi(value)} 亿股` : "—";
  return validNumber(value) ? `${yi(value)} 亿` : "—";
}
function chartValue(metric, value) {
  if (!validNumber(value)) return null;
  const kind = data.metrics[metric].kind;
  if (kind === "ratio") return value * 100;
  if (kind === "days" || kind === "per_share") return value;
  if (kind === "shares") return value / 1e8;
  return value / 1e8;
}
function labelOf(row) {
  if (state.mode === "annual") return `${row.fy}年`;
  if (state.mode === "ttm") return `${row.period_end} TTM`;
  return `${row.fy}${row.fp}`;
}
function rows() { return data.modes[state.mode]; }
function current() {
  return rows().find((row) => row.period_end === state.period && row.fp === state.fp) || rows().at(-1);
}
function prior(row) {
  const list = rows();
  const index = list.findIndex((item) => item.period_end === row.period_end && item.fp === row.fp);
  return index > 0 ? list[index - 1] : null;
}
function yoy(now, old) {
  if (!validNumber(now) || !validNumber(old) || old <= 0) return "—";
  const change = (now - old) / old * 100;
  const rounded = Math.round((change + Number.EPSILON) * 10) / 10;
  return `${rounded > 0 ? "+" : ""}${rounded.toFixed(1)}%`;
}

function valueEquity(c0, growth, terminalGrowth, discount, netCash, shares) {
  if (!(discount > terminalGrowth) || !(c0 > 0) || !validNumber(netCash) || !shares) return null;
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
  if (state.query) {
    return Object.keys(data.metrics).filter((key) => `${data.metrics[key].label}${data.metrics[key].formula}`.toLowerCase().includes(state.query.toLowerCase()));
  }
  return group.metrics;
}

function render() {
  const row = current();
  state.period = row.period_end;
  state.fp = row.fp;
  const previous = prior(row);
  const valuation = data.valuation;
  const base = valueEquity(valuation.c0, state.g, state.gTerm, state.r, valuation.net_cash, valuation.shares);
  const priceText = valuation.price ? `${valuation.price.date} 收盘 ${money(valuation.price.close)} 元` : "行情未知";
  $("workspace").innerHTML = `<div id="overview" class="section">
    <div class="page-head"><div><p class="eyebrow">COMPANY RESEARCH / 300760.SZ</p><h1>迈瑞医疗 <small>300760.SZ</small></h1>
    <div class="meta"><span class="live-dot">最新报告 ${data.latest}</span><span>完整财年 ${data.latest_annual}</span><span>行情 ${priceText}</span></div></div>
    <div class="head-controls"><button id="download-csv" type="button">导出财务</button></div></div>
    <div class="kpi-strip">
      <article class="kpi"><p class="kpi-label">营业收入</p><p class="kpi-value" data-kpi="revenue">${yi(row.values.revenue)}</p><p>亿元 · ${yoy(row.values.revenue, previous?.values.revenue)}</p></article>
      <article class="kpi"><p class="kpi-label">归母净利润</p><p class="kpi-value" data-kpi="net_income_parent">${yi(row.values.net_income_parent)}</p><p>亿元 · ${yoy(row.values.net_income_parent, previous?.values.net_income_parent)}</p></article>
      <article class="kpi"><p class="kpi-label">经营现金流</p><p class="kpi-value" data-kpi="cfo">${yi(row.values.cfo)}</p><p>亿元 · 不是自由现金流</p></article>
      <article class="kpi"><p class="kpi-label">研发费用率</p><p class="kpi-value">${pct(row.values.rd_ratio)}</p><p>${labelOf(row)} · 毛利率 ${pct(row.values.gross_margin)}</p></article>
    </div>
    <div class="controls" style="margin-top:16px"><label>报告期 <select id="report" aria-label="报告期">${rows().map((item) => `<option value="${item.period_end}|${item.fp}" ${item.period_end === row.period_end && item.fp === row.fp ? "selected" : ""}>${labelOf(item)} · ${item.period_end}${item.derived ? " · 推算" : ""}</option>`).join("")}</select></label>
    <div class="segmented" role="group" aria-label="窗口">${[["annual", "年度"], ["quarter", "单季"], ["ttm", "TTM"]].map(([id, name]) => `<button type="button" data-mode="${id}" class="${state.mode === id ? "active" : ""}" aria-pressed="${state.mode === id}">${name}</button>`).join("")}</div></div>
  </div>
  <nav class="section-nav" aria-label="页面章节"><a href="#financials">财务指标</a><a href="#profit-flow">利润流向</a><a href="#business">产线与地区</a><a href="#device">研发与回款</a><a href="#cash-quality">现金与股东回报</a><a href="#valuation">估值实验室</a><a href="#sources">数据来源</a></nav>
  <section id="financials" class="section"><div class="section-title"><h2>财务指标</h2><small>缺失保持空白 · 负基数不算普通同比</small></div>
    <div class="metric-toolbar"><div class="segmented">${data.groups.map((group) => `<button type="button" data-group="${group.id}" class="${state.group === group.id ? "active" : ""}">${group.label}</button>`).join("")}</div>
    <label class="metric-search"><input id="metric-search" type="search" placeholder="搜索指标" aria-label="搜索财务指标" value="${esc(state.query)}"></label></div>
    <div id="metric-content"></div></section>
  <section id="profit-flow" class="section"><div class="section-title"><h2>利润流向</h2><small>${labelOf(row)}</small></div><div id="flow"></div></section>
  <section id="business" class="section"><div class="section-title"><h2>产线与地区</h2></div><div id="business-content"></div></section>
  <section id="device" class="section"><div class="section-title"><h2>研发与回款</h2><small>医院账期用应收账款近似，不是年报周转天数</small></div><div class="chart-grid"><article class="chart-panel"><h3>研发费用率</h3><div class="chart-box"><canvas id="rd-chart"></canvas></div></article><article class="chart-panel"><h3>应收与存货近似天数</h3><div class="chart-box"><canvas id="days-chart"></canvas></div></article></div>
    <p class="section-supplement">年度和 TTM 用 365 天，单季用 90 天。设备、试剂和医院客户没有拆开。</p></section>
  <section id="cash-quality" class="section"><div class="section-title"><h2>现金与股东回报</h2></div><div class="chart-grid"><article class="chart-panel"><h3>简化剩余现金</h3><div class="chart-box"><canvas id="cash-chart"></canvas></div></article><article class="chart-panel"><h3>应收账款与存货</h3><div class="chart-box"><canvas id="balance-chart"></canvas></div></article></div>
    <p class="section-supplement">简化剩余现金 = 经营现金流 − 资本开支。应收账款和存货是期末数。</p></section>
  <section id="valuation" class="section"><div class="section-title"><h2>估值实验室</h2><small>假设可改 · 切换报告期不会重置假设</small></div>
    <div id="valuation-banner"></div>
    <div class="valuation-grid"><form id="assumption-form" class="assumption-panel"><h3>显式期假设</h3><div class="scenario-buttons">${Object.keys(valuation.presets).map((name) => `<button type="button" data-scenario="${name}">${name}</button>`).join("")}</div>
      <label>显式增速 % <input id="assumption-g" type="number" step="0.1" value="${validNumber(state.g) ? (state.g * 100).toFixed(2) : ""}"></label>
      <label>永续增长 % <input id="assumption-terminal" type="number" step="0.1" value="${validNumber(state.gTerm) ? (state.gTerm * 100).toFixed(2) : ""}"></label>
      <label>折现率 % <input id="assumption-discount" type="number" step="0.1" value="${validNumber(state.r) ? (state.r * 100).toFixed(2) : ""}"></label>
    </form><div id="valuation-output"></div></div></section>
  <section id="sources" class="section"><div class="section-title"><h2>数据来源</h2></div><div class="source-grid">${data.sources.map((source) => `<article class="source-card"><h3>${esc(source.title)}</h3><a href="/evidence/${source.file}" target="_blank">查看原件</a></article>`).join("")}</div></section>`;
  $("workspace").setAttribute("aria-busy", "false");
  renderMetrics(row, previous);
  renderFlow(row);
  renderBusiness();
  renderDevice();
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
    ${keys.map((key) => `<tr data-metric-row="${key}"><td>${data.metrics[key].label}</td><td>${show(key, row.values[key])}</td><td>${previous ? show(key, previous.values[key]) : "—"}</td><td>${data.metrics[key].kind === "stock" || data.metrics[key].kind === "shares" || data.metrics[key].kind === "days" ? "存量或天数不看普通同比" : yoy(row.values[key], previous?.values[key])}</td><td>${esc(data.metrics[key].formula)}</td></tr>`).join("")}
  </tbody></table></div><div class="chart-grid">${keys.slice(0, 4).map((key) => `<article class="chart-panel"><h3>${data.metrics[key].label}</h3><div class="chart-box"><canvas id="metric-${key}"></canvas></div></article>`).join("")}</div>`;
  keys.slice(0, 4).forEach((key) => plot(`metric-${key}`, rows().map(labelOf), rows().map((item) => chartValue(key, item.values[key])), data.metrics[key].kind === "ratio" ? "%" : data.metrics[key].kind === "days" ? "天" : "亿"));
}

function renderFlow(row) {
  const values = row.values;
  const listed = [values.revenue, values.cost, values.tax_surcharge, values.selling, values.admin, values.rd, values.finance];
  const bridge = listed.every(validNumber) ? values.revenue - values.cost - values.tax_surcharge - values.selling - values.admin - values.rd - values.finance : null;
  const other = validNumber(values.operating_income) && validNumber(bridge) ? values.operating_income - bridge : null;
  const items = [
    ["营业收入", values.revenue], ["营业成本", values.cost], ["毛利", values.gross_profit], ["税金及附加", values.tax_surcharge],
    ["销售费用", values.selling], ["管理费用", values.admin], ["研发费用", values.rd], ["财务费用", values.finance],
    ["其他", other], ["营业利润", values.operating_income], ["所得税", values.tax], ["净利润", values.net_income],
  ];
  $("flow").innerHTML = `<div class="table-wrap"><table><thead><tr><th>流向</th><th>金额（亿元）</th></tr></thead><tbody>${items.map(([name, value]) => `<tr><td>${name}</td><td>${yi(value)}</td></tr>`).join("")}</tbody></table></div>
  <p class="section-supplement">「其他」是营业利润减去收入、成本、税金及附加和四项费用之后的差额，不摊进费用。研发费用单列，因为器械公司的研发强度本身是观察项。单季流量由累计报表差分。</p>`;
}

function renderBusiness() {
  const years = [...new Set(data.segments.product.map((row) => row.fy))].sort((a, b) => a - b);
  const year = years.at(-1);
  const products = data.segments.product.filter((row) => row.fy === year && !String(row.name).includes("补充"));
  const regions = data.segments.region.filter((row) => row.fy === year && !String(row.name).includes("补充"));
  if (!products.length) {
    $("business-content").innerHTML = `<div class="empty-state">这一年没有解析出产线拆分。</div>`;
    return;
  }
  $("business-content").innerHTML = `<p class="section-supplement">${year} 年年报口径。季报和半年报的地区细项不在这里，避免把亚太、欧洲拆分标成年报的境外。</p>
  <div class="chart-grid"><article class="chart-panel"><h3>${year} 年产线</h3><div class="chart-box"><canvas id="product-chart"></canvas></div></article><article class="chart-panel"><h3>${year} 年地区</h3><div class="chart-box"><canvas id="geo-chart"></canvas></div></article></div>
  <div class="table-wrap"><table><thead><tr><th>产线</th><th>收入（亿元）</th><th>毛利率</th><th>来源</th></tr></thead><tbody>
  ${products.map((row) => `<tr><td>${esc(row.name)}</td><td>${yi(row.revenue)}</td><td>${pct(row.margin)}</td><td>${row.source_level === "high" ? "年报" : "主营构成"}</td></tr>`).join("")}
  </tbody></table></div>
  <div class="table-wrap"><table><thead><tr><th>地区</th><th>收入（亿元）</th></tr></thead><tbody>
  ${regions.map((row) => `<tr><td>${esc(row.name)}</td><td>${yi(row.revenue)}</td></tr>`).join("")}
  </tbody></table></div>`;
  plot("product-chart", products.map((row) => row.name), products.map((row) => row.revenue / 1e8), "亿", "bar");
  plot("geo-chart", regions.map((row) => row.name), regions.map((row) => row.revenue / 1e8), "亿", "bar");
}

function renderDevice() {
  const annual = data.modes.annual;
  plot("rd-chart", annual.map((row) => String(row.fy)), annual.map((row) => chartValue("rd_ratio", row.values.rd_ratio)), "%");
  plot("days-chart", annual.map((row) => String(row.fy)), [
    { label: "应收近似天数", data: annual.map((row) => chartValue("receivable_days", row.values.receivable_days)) },
    { label: "存货近似天数", data: annual.map((row) => chartValue("inventory_days", row.values.inventory_days)) },
  ], "天");
}

function renderCash() {
  const annual = data.modes.annual;
  plot("cash-chart", annual.map((row) => String(row.fy)), annual.map((row) => chartValue("simplified_cash", row.values.simplified_cash)), "亿");
  plot("balance-chart", annual.map((row) => String(row.fy)), [
    { label: "应收账款", data: annual.map((row) => chartValue("receivables", row.values.receivables)) },
    { label: "存货", data: annual.map((row) => chartValue("inventory", row.values.inventory)) },
  ], "亿");
}

function renderValuation(result) {
  const valuation = data.valuation;
  const cagr = validNumber(valuation.cash_cagr_5y) ? pct(valuation.cash_cagr_5y) : "未知";
  const close = valuation.price ? money(valuation.price.close) : "未知";
  $("valuation-banner").innerHTML = `<div class="snapshot-banner"><div><h2>${close} 元 <span class="tag">A股收盘</span></h2><p>${esc(valuation.share_note)}</p></div><div><h2>近五年现金复合增速 ${cagr}</h2><p>基准情景会把增速夹到预设区间。夹取后的 g 才进入模型。2025 年收入下降不会自动改这个历史增速。</p></div></div>`;
  const box = $("valuation-output");
  if (!result) {
    box.innerHTML = `<p role="alert">请输入有效参数：折现率必须大于永续增长，基期现金和净现金也必须可用。</p>`;
    return;
  }
  const price = valuation.price ? valuation.price.close : null;
  const reverse = validNumber(valuation.reverse_growth) ? pct(valuation.reverse_growth) : "未知";
  box.innerHTML = `<div class="valuation-results"><article class="valuation-stat"><p>每股价值</p><strong>${money(result.perShare)} 元</strong><small>终值占比 ${pct(result.terminalWeight)}</small></article>
  <article class="valuation-stat"><p>相对收盘价</p><strong>${validNumber(price) ? `${money(price - result.perShare)} 元` : "—"}</strong><small>${validNumber(price) ? (price > result.perShare ? "收盘价更高" : "模型价值更高") : "没有行情"}</small></article>
  <article class="valuation-stat"><p>股权价值</p><strong>${yi(result.equity)} 亿</strong><small>含净现金</small></article></div>
  <p class="section-supplement">这是假设输出，不是目标价，也不构成买卖建议。公布的反向增速 ${reverse}，对应基准情景的折现率和永续增长。</p>`;
}

function plot(id, labels, series, unit, type = "line") {
  const canvas = $(id);
  if (!canvas || typeof Chart === "undefined") return;
  charts.get(id)?.destroy();
  const sets = Array.isArray(series) && series[0]?.data ? series : [{ label: unit, data: series }];
  charts.set(id, new Chart(canvas, {
    type,
    data: { labels, datasets: sets.map((item) => ({ label: item.label || unit, data: item.data || item, borderWidth: 2, pointRadius: 2, tension: 0.2 })) },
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
  const blob = new Blob([`\uFEFF迈瑞医疗,300760.SZ\n${lines.join("\n")}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "mindray-financials.csv";
  link.click();
}

fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  const preset = payload.valuation.presets["基准"];
  state.g = preset.g;
  state.gTerm = preset.g_term;
  state.r = preset.r;
  state.period = payload.latest_annual;
  state.fp = "FY";
  render();
}).catch((error) => {
  $("workspace").innerHTML = `<p role="alert">研究数据没有读到：${esc(error.message)}</p>`;
  $("workspace").setAttribute("aria-busy", "false");
});
