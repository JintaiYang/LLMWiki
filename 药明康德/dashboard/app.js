"use strict";

const state = { mode: "annual", period: null, fp: "FY", group: "scale", query: "", g: null, gTerm: null, r: null };
const charts = new Map();
let data = null;

function $(id) { return document.getElementById(id); }
function esc(value) { return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])); }
function validNumber(value) { return typeof value === "number" && Number.isFinite(value); }

function yi(yuan) {
  if (!validNumber(yuan)) return "—";
  const scaled = Math.round((yuan / 1e8 + Number.EPSILON) * 10) / 10;
  return scaled.toLocaleString("zh-CN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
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
  if (kind === "shares") return validNumber(value) ? `${(value / 1e8).toFixed(2)} 亿股` : "—";
  return validNumber(value) ? `${yi(value)} 亿` : "—";
}
function chartValue(metric, value) {
  if (!validNumber(value)) return null;
  const kind = data.metrics[metric].kind;
  if (kind === "ratio") return value * 100;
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
  if (!validNumber(growth) || !validNumber(terminalGrowth) || !validNumber(discount)) return null;
  if (!(discount > terminalGrowth) || !validNumber(c0) || c0 <= 0 || !validNumber(netCash) || !validNumber(shares) || shares <= 0) return null;
  let explicit = 0;
  let last = 0;
  for (let year = 1; year <= 10; year += 1) {
    last = c0 * (1 + growth) ** year;
    explicit += last / (1 + discount) ** year;
  }
  const terminal = last * (1 + terminalGrowth) / (discount - terminalGrowth);
  const terminalPv = terminal / (1 + discount) ** 10;
  const equity = explicit + terminalPv + netCash;
  return { perShare: equity / shares, equity, terminalWeight: terminalPv / equity };
}

function selectedMetrics() {
  const group = data.groups.find((item) => item.id === state.group);
  if (state.query) {
    return Object.keys(data.metrics).filter((key) => `${data.metrics[key].label}${data.metrics[key].formula}`.toLowerCase().includes(state.query.toLowerCase()));
  }
  return group.metrics;
}

function priceLine() {
  const valuation = data.valuation;
  const a = valuation.a ? `${valuation.a.date} A股 ${money(valuation.a.close)} 元` : "A股价格未知";
  const h = valuation.h ? `${valuation.h.date} H股 ${money(valuation.h.close)} 港元` : "H股价格未知";
  return `${a} · ${h}`;
}

function render() {
  const row = current();
  state.period = row.period_end;
  state.fp = row.fp;
  const previous = prior(row);
  const valuation = data.valuation;
  const base = valueEquity(valuation.c0, state.g, state.gTerm, state.r, valuation.net_cash, valuation.shares);
  const assumptionValue = (value) => validNumber(value) ? (value * 100).toFixed(2) : "";
  $("workspace").innerHTML = `<div id="overview" class="section">
    <div class="page-head"><div><p class="eyebrow">COMPANY RESEARCH / WUXI APPTEC</p><h1>药明康德 <small>603259.SH · 2359.HK</small></h1>
    <div class="meta"><span class="live-dot">财务至 ${data.latest}</span><span>${priceLine()}</span><span>合并报表 · 亿元人民币</span></div></div>
    <div class="head-controls"><button id="download-csv" type="button">导出财务</button></div></div>
    <div class="kpi-strip">
      <article class="kpi"><p class="kpi-label">营业收入</p><p class="kpi-value" data-kpi="revenue">${yi(row.values.revenue)}</p><p>亿元 · ${yoy(row.values.revenue, previous?.values.revenue)}</p></article>
      <article class="kpi"><p class="kpi-label">归母净利润</p><p class="kpi-value" data-kpi="parent">${yi(row.values.parent_net_income)}</p><p>亿元 · ${yoy(row.values.parent_net_income, previous?.values.parent_net_income)}</p></article>
      <article class="kpi"><p class="kpi-label">经营现金流</p><p class="kpi-value" data-kpi="cfo">${yi(row.values.cfo)}</p><p>亿元 · 不是自由现金流</p></article>
      <article class="kpi"><p class="kpi-label">毛利率</p><p class="kpi-value">${pct(row.values.gross_margin)}</p><p>${labelOf(row)}</p></article>
    </div>
    <div class="controls" style="margin-top:16px"><label>报告期 <select id="report" aria-label="报告期">${rows().map((item) => `<option value="${item.period_end}|${item.fp}" ${item.period_end === row.period_end && item.fp === row.fp ? "selected" : ""}>${labelOf(item)} · ${item.period_end}${item.derived ? " · 差分" : ""}</option>`).join("")}</select></label>
    <div class="segmented" role="group" aria-label="窗口">${[["annual", "年度"], ["quarter", "单季"], ["ttm", "TTM"]].map(([id, name]) => `<button type="button" data-mode="${id}" class="${state.mode === id ? "active" : ""}" aria-pressed="${state.mode === id}">${name}</button>`).join("")}</div></div>
  </div>
  <nav class="section-nav" aria-label="页面章节"><a href="#financials">财务指标</a><a href="#profit-flow">利润流向</a><a href="#business">分部与地区</a><a href="#orders">订单客户与模式</a><a href="#cash-quality">现金与股东回报</a><a href="#valuation">估值实验室</a><a href="#sources">数据来源</a></nav>
  <section id="financials" class="section"><div class="section-title"><h2>财务指标</h2><small>缺失保持空白 · 负基数不算普通同比</small></div>
    <div class="metric-toolbar"><div class="segmented">${data.groups.map((group) => `<button type="button" data-group="${group.id}" class="${state.group === group.id ? "active" : ""}">${group.label}</button>`).join("")}</div>
    <label class="metric-search"><input id="metric-search" type="search" placeholder="搜索指标" aria-label="搜索财务指标" value="${esc(state.query)}"></label></div>
    <div id="metric-content"></div></section>
  <section id="profit-flow" class="section"><div class="section-title"><h2>利润流向</h2><small>${labelOf(row)}</small></div><div id="flow"></div></section>
  <section id="business" class="section"><div class="section-title"><h2>分部与地区</h2><small>快照未按终止经营重述</small></div><div id="business-content"></div></section>
  <section id="orders" class="section"><div class="section-title"><h2>订单、客户与模式</h2><small>只展示已保存定期报告里的数</small></div><div id="orders-content"></div></section>
  <section id="cash-quality" class="section"><div class="section-title"><h2>现金与股东回报</h2></div><div class="chart-grid"><article class="chart-panel"><h3>合并简化剩余现金</h3><div class="chart-box"><canvas id="cash-chart"></canvas></div></article><article class="chart-panel"><h3>期末股本</h3><div class="chart-box"><canvas id="share-chart"></canvas></div></article></div>
    <p class="section-supplement">合并简化剩余现金是经营现金流减去资本开支。现金分红总额尚未从实施公告取得。</p></section>
  <section id="valuation" class="section"><div class="section-title"><h2>A/H 估值实验室</h2><small>假设可改 · 切换财报不重置假设</small></div>
    <div class="snapshot-banner"><div><h2>${priceLine()}</h2><p>比较市值按 ${valuation.shares_date} 的期末股本 ${validNumber(valuation.shares) ? (valuation.shares / 1e8).toFixed(2) : "—"} 亿股计算。股本日和行情日可以不同。这不是 A 股和 H 股两套市值相加。</p></div><div><h2>基准公布值 ${money(valuation.published["基准"])} 元</h2><p>${esc(valuation.preset_note || "")} 五年现金复合增速 ${pct(valuation.cash_cagr_5y)}</p></div></div>
    <div class="valuation-grid"><form id="assumption-form" class="assumption-panel"><h3>显式期假设</h3><div class="scenario-buttons">${Object.keys(valuation.presets).map((name) => `<button type="button" data-scenario="${name}">${name}</button>`).join("")}</div>
      <label>显式增速 % <input id="assumption-g" type="number" step="0.1" value="${assumptionValue(state.g)}"></label>
      <label>永续增长 % <input id="assumption-terminal" type="number" step="0.1" value="${assumptionValue(state.gTerm)}"></label>
      <label>折现率 % <input id="assumption-discount" type="number" step="0.1" value="${assumptionValue(state.r)}"></label>
    </form><div id="valuation-output"></div></div></section>
  <section id="sources" class="section"><div class="section-title"><h2>数据来源</h2></div><div class="source-grid">${data.sources.map((source) => `<article class="source-card"><h3>${esc(source.title)}</h3><a href="/evidence/${source.file}" target="_blank">查看原件</a></article>`).join("")}</div></section>`;
  $("workspace").setAttribute("aria-busy", "false");
  renderMetrics(row, previous);
  renderFlow(row);
  renderBusiness();
  renderOrders();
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
  const bridge = validNumber(values.pretax) && validNumber(values.operating_income) ? values.pretax - values.operating_income : null;
  const items = [
    ["营业收入", values.revenue], ["营业成本", values.cost], ["毛利", values.gross_profit],
    ["销售费用", values.selling], ["管理费用", values.admin], ["研发费用", values.rd],
    ["营业利润", values.operating_income], ["营业利润到税前的差额", bridge],
    ["利润总额", values.pretax], ["所得税", values.tax], ["净利润", values.net_income], ["归母净利润", values.parent_net_income],
  ];
  $("flow").innerHTML = `<div class="table-wrap"><table><thead><tr><th>流向</th><th>金额（亿元）</th></tr></thead><tbody>${items.map(([name, value]) => `<tr><td>${name}</td><td>${yi(value)}</td></tr>`).join("")}</tbody></table></div>
  <p class="section-supplement">营业利润到税前的差额是两个报表数相减。二季、三季和四季的流量由累计数差分得到。资产负债表不差分。</p>`;
}

function renderBusiness() {
  const annualRows = data.segments.rows.filter((row) => row.period_end === data.latest && row.dimension === "按产品分类" && !row.subtotal);
  const region = data.segments.region;
  const box = $("business-content");
  if (!annualRows.length) {
    box.innerHTML = `<div class="empty-state">这一报告期没有解析成功的分部。</div>`;
    return;
  }
  box.innerHTML = `<p class="section-supplement">${data.latest} 的产品与地区来自主营构成快照，是累计数，含终止经营，没有按后来的年报重述。</p>
  <div class="chart-grid"><article class="chart-panel"><h3>产品收入</h3><div class="chart-box"><canvas id="product-chart"></canvas></div></article><article class="chart-panel"><h3>境外收入占比</h3><div class="chart-box"><canvas id="geo-chart"></canvas></div></article></div>
  <div class="table-wrap"><table><thead><tr><th>构成</th><th>亿元</th><th>毛利率</th></tr></thead><tbody>
  ${annualRows.map((row) => `<tr><td>${esc(row.name)}</td><td>${yi(row.revenue)}</td><td>${pct(row.margin)}</td></tr>`).join("")}
  </tbody></table></div>`;
  plot("product-chart", annualRows.map((row) => row.name), annualRows.map((row) => row.revenue / 1e8), "亿", "bar");
  plot("geo-chart", region.map((row) => String(row.fy)), region.map((row) => validNumber(row.overseas_share) ? row.overseas_share * 100 : null), "%");
}

function renderOrders() {
  const operating = data.operating;
  const box = $("orders-content");
  if (!operating) {
    box.innerHTML = `<div class="empty-state">没有已保存的订单与模式数据。</div>`;
    return;
  }
  const geo = operating.geography.map((row) => `<tr><td>${esc(row.name)}</td><td>${yi(row.revenue)}</td><td>${pct(row.yoy)}</td></tr>`).join("");
  const backlog = operating.backlog.map((row) => `<tr><td>${esc(row.period_end)}</td><td>${yi(row.amount)}</td><td>${pct(row.yoy)}</td></tr>`).join("");
  const tides = operating.modes_2025.tides;
  const tidesNow = operating.modes_2026_q3.tides;
  box.innerHTML = `<p class="section-supplement">2025 年客户所在地的分母是持续经营收入。境外占比的历史图在上一节，分母不同，不要叠在一起读。</p>
  <div class="chart-grid"><article class="chart-panel"><h3>2025 年持续经营客户所在地</h3><div class="chart-box"><canvas id="customer-chart"></canvas></div></article><article class="chart-panel"><h3>持续经营在手订单</h3><div class="chart-box"><canvas id="backlog-chart"></canvas></div></article></div>
  <div class="table-wrap"><table><thead><tr><th>客户所在地</th><th>亿元</th><th>同比</th></tr></thead><tbody>${geo}</tbody></table></div>
  <div class="table-wrap"><table><thead><tr><th>订单时点</th><th>亿元</th><th>同比</th></tr></thead><tbody>${backlog}</tbody></table></div>
  <div class="business-cards">
    <article class="business-card"><p>2025 TIDES</p><strong>${yi(tides.revenue)}</strong><div>同比 ${pct(tides.yoy)} · 订单金额未知</div></article>
    <article class="business-card"><p>2026 前三季度 TIDES</p><strong>${yi(tidesNow.revenue)}</strong><div>同比 ${pct(tidesNow.yoy)}</div></article>
    <article class="business-card"><p>2025 小分子 D&M</p><strong>${yi(operating.modes_2025.small_molecule_dm.revenue)}</strong><div>同比 ${pct(operating.modes_2025.small_molecule_dm.yoy)}</div></article>
    <article class="business-card"><p>前五名客户占比</p><strong>${pct(operating.customers.top5_share)}</strong><div>客户名称未披露</div></article>
  </div>
  <p class="section-supplement">模式页：${operating.platforms.map((name) => esc(name)).join("、")}。寡核苷酸和多肽的收入没有从 TIDES 拆出。经调整毛利率 ${pct(operating.adjusted.gross_margin)}，调整明细未入库。</p>`;
  plot("customer-chart", operating.geography.map((row) => row.name), operating.geography.map((row) => row.revenue / 1e8), "亿", "bar");
  plot("backlog-chart", operating.backlog.map((row) => row.period_end), operating.backlog.map((row) => row.amount / 1e8), "亿", "bar");
}

function renderCash() {
  const annual = data.modes.annual;
  plot("cash-chart", annual.map((row) => String(row.fy)), annual.map((row) => chartValue("simplified_cash", row.values.simplified_cash)), "亿");
  plot("share-chart", annual.map((row) => String(row.fy)), annual.map((row) => chartValue("shares_end", row.values.shares_end)), "亿股");
}

function renderValuation(result) {
  const box = $("valuation-output");
  if (!result) {
    const missing = [state.g, state.gTerm, state.r].some((value) => !validNumber(value));
    const rate = validNumber(state.r) && validNumber(state.gTerm) && !(state.r > state.gTerm);
    const message = missing
      ? "请输入显式增速、永续增长和折现率。空着不会算出一个数。"
      : rate
        ? "折现率必须大于永续增长。"
        : "基期现金、净现金或股本不可用，这一情景没有输出。";
    box.innerHTML = `<p role="alert">${message}</p>`;
    return;
  }
  const valuation = data.valuation;
  const aGap = valuation.a ? result.perShare / valuation.a.close - 1 : null;
  const hGap = validNumber(valuation.h_cny) ? result.perShare / valuation.h_cny - 1 : null;
  box.innerHTML = `<div class="valuation-results"><article class="valuation-stat"><p>每股价值</p><strong>${money(result.perShare)} 元</strong><small>终值占比 ${pct(result.terminalWeight)}</small></article>
  <article class="valuation-stat"><p>相对 A 股</p><strong>${pct(aGap)}</strong><small>${valuation.a ? `${money(valuation.a.close)} 元` : "价格未知"}</small></article>
  <article class="valuation-stat"><p>相对 H 股人民币价</p><strong>${pct(hGap)}</strong><small>${validNumber(valuation.h_cny) ? `${money(valuation.h_cny)} 元` : "汇率或 H 股价格未知"}</small></article></div>
  <p class="section-supplement">这是假设输出。A 股反向增速 ${pct(valuation.reverse.a)}，H 股反向增速 ${pct(valuation.reverse.h)}。两个反向都用全部股本。</p>`;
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
    renderMetrics(current(), prior(current()));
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
  state.g = readPercent("assumption-g");
  state.gTerm = readPercent("assumption-terminal");
  state.r = readPercent("assumption-discount");
  renderValuation(valueEquity(data.valuation.c0, state.g, state.gTerm, state.r, data.valuation.net_cash, data.valuation.shares));
}

function readPercent(id) {
  const raw = $(id).value.trim();
  if (raw === "") return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value / 100 : null;
}

function download() {
  const header = ["期间", ...Object.keys(data.metrics)];
  const lines = [header.join(",")];
  rows().forEach((row) => lines.push([labelOf(row), ...Object.keys(data.metrics).map((key) => row.values[key] ?? "")].join(",")));
  const blob = new Blob([`\uFEFF药明康德,603259.SH,2359.HK\n${lines.join("\n")}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "wuxi-apptec-financials.csv";
  link.click();
}

fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  const preset = payload.valuation.presets["基准"];
  state.g = preset ? preset.g : null;
  state.gTerm = preset ? preset.g_term : null;
  state.r = preset ? preset.r : null;
  const latest = payload.modes.annual.at(-1);
  state.period = latest.period_end;
  state.fp = latest.fp;
  render();
}).catch((error) => {
  $("workspace").innerHTML = `<p role="alert">研究数据没有读到：${esc(error.message)}</p>`;
  $("workspace").setAttribute("aria-busy", "false");
});
