const INK = "#202824";
const PRIMARY = "#087f70";
const AMBER = "#a97920";
const MUTED = "#6b746f";
const charts = [];
const finCharts = [];
const finState = { period: "2025-12-31", range: 10, group: "profit", query: "", window: "reported", sankeyYear: "2025" };
let financial = null;

function num(value, digits = 2) {
  if (value == null || Number.isNaN(value)) return "—";
  return Number(value).toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function signed(value) {
  const text = num(value);
  return value > 0 ? `+${text}%` : `${text}%`;
}

function destroyCharts() {
  while (charts.length) charts.pop().destroy();
}

function chartDefaults() {
  Chart.defaults.font.family = '"PingFang SC", "Microsoft YaHei", sans-serif';
  Chart.defaults.color = MUTED;
  Chart.defaults.plugins.legend.labels.boxWidth = 12;
}

function makeChart(canvas, config) {
  const chart = new Chart(canvas, config);
  charts.push(chart);
  return chart;
}

function kpi(label, value, foot) {
  return `<article class="kpi"><p>${label}</p><strong>${value}</strong><span>${foot}</span></article>`;
}

function renderOverview(data) {
  const latest = data.annual[data.annual.length - 1];
  const sales = data.sales;
  return `
    <section id="overview">
      <h1>${data.company}</h1>
      <p class="lede">${data.judgment} 股价未知，本台不计算市值。</p>
      <div class="kpis">
        ${kpi("2025 年收入", num(latest.revenue, 2), "同比 +3.46% · 年报")}
        ${kpi("2025 年归母净利润", num(latest.net_parent), "同比 −18.97% · ROE " + num(latest.roe, 2) + "%")}
        ${kpi("2025 年集团销量", "460.24 万辆", "同比 +7.73% · 含出口")}
        ${kpi("2026 年 1–11 月销量", "412.19 万辆", "同比 −1.44% · 快报未经审计")}
        ${kpi("2025 年国内新能源零售份额", "27.2%", "2024 年 34.1% · 二次转载")}
        ${kpi("2025 年境外收入", num(data.regions_2025[1].revenue), "占比 38.65% · 同比 +40.05%")}
      </div>
      <p class="note">集团销量、国内零售和出口不是同一个口径，不能相减。</p>
    </section>`;
}

function renderFinancials(fin) {
  const count = Object.keys(fin.catalog.metrics).length;
  const periods = fin.periods.map((item) => item.report_date);
  const options = [...periods].reverse().map((day) => `<option value="${day}"${day === finState.period ? " selected" : ""}>${periodLabel(day)}</option>`).join("");
  return `
    <section class="section" id="financials">
      <div class="section-head">
        <div>
          <h2>财务</h2>
          <p>${periods.length} 个报告期 · ${count} 项指标 · 2025 年关键行已与年报核对。经营现金流不是自由现金流，ROE 用平均权益。</p>
        </div>
        <button id="csv-button" type="button">导出 CSV</button>
      </div>
      <div class="toolbar controls">
        <label>报告期 <select id="fin-period">${options}</select></label>
        <label>窗口 <select id="fin-range">${[5, 10, 20, 30].map((value) => `<option value="${value}"${value === finState.range ? " selected" : ""}>最近 ${value} 年</option>`).join("")}</select></label>
        <div class="segmented" role="group" aria-label="累计或单季">
          <button type="button" data-window="reported" aria-pressed="true">报表累计</button>
          <button type="button" data-window="quarter" aria-pressed="false">单季</button>
        </div>
      </div>
      <div class="tabs" id="fin-tabs" role="group" aria-label="财务指标分组"></div>
      <div class="toolbar"><label>搜索指标 <input id="metric-search" placeholder="收入、ROE、现金流、存货"></label></div>
      <p id="search-empty" class="empty" hidden>没有匹配的指标</p>
      <div class="panel" id="metric-wrap"><table class="metric-table" id="metric-table"></table></div>
      <div id="metric-charts" class="chart-grid"></div>
      <h3 style="margin:22px 0 8px">利润桑基图</h3>
      <div class="panel" id="sankey"></div>
      <div class="split" style="margin-top:12px">
        <div class="panel"><h3>收入到归母净利润</h3><div class="chart-box"><canvas id="profit-bridge"></canvas></div></div>
        <div class="panel"><h3>经营现金流与资本开支</h3><div class="chart-box"><canvas id="cash-bridge"></canvas></div></div>
      </div>
      <p class="note">${fin.catalog.source_note}</p>
      <p class="note">${fin.pending.map((item) => `${item.label}：${item.reason}`).join(" ")}</p>
    </section>`;
}

function periodLabel(day) {
  const suffix = { "03-31": "一季报", "06-30": "中报", "09-30": "三季报", "12-31": "年报" }[day.slice(5)] || day.slice(5);
  return `${day.slice(0, 4)} ${suffix}`;
}

function finRecord(day) {
  const item = financial.periods.find((row) => row.report_date === day);
  if (!item) return null;
  return finState.window === "quarter" ? item.quarter : item.reported;
}

function priorDay(day) {
  return `${Number(day.slice(0, 4)) - 1}-${day.slice(5)}`;
}

function seriesDays() {
  const slot = finState.period.slice(5);
  const days = financial.periods.map((item) => item.report_date).filter((day) => day.slice(5) === slot && day <= finState.period);
  return days.slice(-finState.range);
}

function rawAmount(value, unit) {
  if (value == null || Number.isNaN(value)) return null;
  if (unit === "亿元") return value / 1e8;
  return value;
}

function formatMetric(value, unit) {
  const amount = rawAmount(value, unit);
  if (amount == null) return "—";
  const text = num(amount, unit === "元/股" ? 2 : 2);
  if (unit === "%") return `${text}%`;
  if (unit === "亿元") return text;
  return `${text} ${unit}`;
}

function metricChange(current, previous, unit) {
  if (current == null || previous == null) return "—";
  if (unit === "%") {
    const delta = current - previous;
    return `${delta > 0 ? "+" : ""}${num(delta)} 个百分点`;
  }
  if (previous === 0) return "—";
  const rate = (current - previous) / Math.abs(previous) * 100;
  return `${rate > 0 ? "+" : ""}${num(rate)}%`;
}

function activeSpecs() {
  const query = finState.query.trim();
  const metrics = financial.catalog.metrics;
  if (query) return Object.values(metrics).filter((spec) => (spec.label + spec.key).toLowerCase().includes(query.toLowerCase()));
  const group = financial.catalog.groups.find((item) => item.id === finState.group) || financial.catalog.groups[0];
  return group.metrics.map((key) => metrics[key]);
}

function renderCompetition(data) {
  return `
    <section class="section" id="competition">
      <div class="section-head">
        <div>
          <h2>竞争格局</h2>
          <p>2025 年厂商榜是乘联会数据的二次转载，证据等级 medium。2026 年 10 月单月零售来自乘联会月报摘录。</p>
        </div>
      </div>
      <div class="cards">
        <article class="card"><p>2024 → 2025 零售份额</p><strong>34.1% → 27.2%</strong><span>仍是第一，领先幅度收窄</span></article>
        <article class="card"><p>2026 年 10 月国内零售</p><strong>25.03 万辆</strong><span>第一；吉利 13.17 万辆</span></article>
        <article class="card warn"><p>2026 年纯电 / 插混</p><strong>+9.3% / −13.0%</strong><span>1–11 月乘用车累计同比</span></article>
      </div>
      <div class="split" style="margin-top:12px">
        <div class="panel">
          <h3>2025 年新能源乘用车零售 <span class="badge">medium</span></h3>
          <div class="chart-box"><canvas id="rank-chart"></canvas></div>
        </div>
        <div class="panel">
          <h3>2026 年 10 月比亚迪三种口径</h3>
          <div class="chart-box short"><canvas id="caliber-chart"></canvas></div>
          <p class="note">零售、批发、出口统计时点不同，三根柱子不能相加。</p>
        </div>
      </div>
      <div class="panel" style="margin-top:12px">
        <table>
          <thead><tr><th>厂商</th><th>零售（万辆）</th><th>份额</th><th>同比</th></tr></thead>
          <tbody>
            ${data.rank_2025.map((row) => `<tr class="${row.name === "比亚迪" ? "byd" : ""}"><td>${row.name}</td><td>${num(row.volume)}</td><td>${num(row.share, 1)}%</td><td>${signed(row.yoy)}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    </section>`;
}

function renderBusiness(data) {
  return `
    <section class="section" id="business">
      <div class="section-head">
        <div>
          <h2>业务结构</h2>
          <p>2025 年合并口径。境外和经销都含手机部件，不是单独的汽车净利率。</p>
        </div>
      </div>
      <div class="split">
        <div class="panel"><h3>收入与毛利率</h3><div class="chart-box"><canvas id="mix-chart"></canvas></div></div>
        <div class="panel"><h3>2026 年 1–11 月动力形式</h3><div class="chart-box"><canvas id="power-chart"></canvas></div></div>
      </div>
      <div class="cards" style="margin-top:12px">
        ${data.regions_2025.map((row) => `<article class="card"><p>${row.name}</p><strong>${num(row.revenue)}</strong><span>毛利率 ${num(row.margin, 2)}% · ${signed(row.yoy)}</span></article>`).join("")}
        ${data.channels_2025.map((row) => `<article class="card"><p>${row.name}</p><strong>${num(row.revenue)}</strong><span>毛利率 ${num(row.margin, 2)}% · ${signed(row.yoy)}</span></article>`).join("")}
      </div>
    </section>`;
}

function renderSources(data) {
  return `
    <section class="section" id="sources">
      <div class="section-head"><div><h2>来源</h2><p>链接打开本库原始文件。</p></div></div>
      <div class="sources">
        ${data.sources.map((item) => `<article class="source panel"><h3>${item.title} <span class="badge ${item.grade}">${item.grade}</span></h3><p>${item.id}</p><p><a href="${item.href}">打开原文</a></p></article>`).join("")}
      </div>
    </section>`;
}

function drawRank(data) {
  makeChart(document.querySelector("#rank-chart"), {
    type: "bar",
    data: {
      labels: data.rank_2025.map((row) => row.name),
      datasets: [{
        label: "零售（万辆）",
        data: data.rank_2025.map((row) => row.volume),
        backgroundColor: data.rank_2025.map((row) => row.name === "比亚迪" ? PRIMARY : "#c5ddd6"),
      }],
    },
    options: { indexAxis: "y", responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });
}

function drawCaliber(data) {
  const row = data.oct_2026;
  makeChart(document.querySelector("#caliber-chart"), {
    type: "bar",
    data: {
      labels: ["国内零售", "批发", "新能源出口"],
      datasets: [{ label: "万辆", data: [row.retail, row.wholesale, row.export], backgroundColor: [PRIMARY, "#3d8f84", AMBER] }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
  });
}

function drawMix(data) {
  const rows = data.segments_2025.concat(data.regions_2025);
  makeChart(document.querySelector("#mix-chart"), {
    type: "bar",
    data: {
      labels: rows.map((row) => row.name.replace("、汽车相关产品及其他产品", "").replace("、组装及其他产品", "")),
      datasets: [
        { label: "收入", data: rows.map((row) => row.revenue), backgroundColor: PRIMARY, yAxisID: "y" },
        { type: "line", label: "毛利率 %", data: rows.map((row) => row.margin), borderColor: AMBER, yAxisID: "y1" },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y1: { position: "right", grid: { drawOnChartArea: false } } },
    },
  });
}

function drawPower(data) {
  const sales = data.sales.ytd_2026;
  makeChart(document.querySelector("#power-chart"), {
    type: "doughnut",
    data: {
      labels: ["纯电", "插混"],
      datasets: [{ data: [sales.bev / 10000, sales.phev / 10000], backgroundColor: [PRIMARY, AMBER] }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { title: { display: true, text: "万辆", color: INK } } },
  });
}

function renderFinTable() {
  const specs = activeSpecs();
  const current = finRecord(finState.period);
  const previous = finRecord(priorDay(finState.period));
  document.querySelector("#search-empty").hidden = specs.length > 0;
  document.querySelector("#metric-wrap").hidden = specs.length === 0;
  const rows = specs.map((spec) => {
    const now = current ? current[spec.key] : null;
    const then = previous ? previous[spec.key] : null;
    return `<tr><td>${spec.label}<div class="note">${spec.formula}</div></td><td>${formatMetric(now, spec.unit)}</td><td>${formatMetric(then, spec.unit)}</td><td>${metricChange(now, then, spec.unit)}</td></tr>`;
  }).join("");
  document.querySelector("#metric-table").innerHTML = `<thead><tr><th>指标</th><th>${periodLabel(finState.period)}</th><th>${periodLabel(priorDay(finState.period))}</th><th>同比</th></tr></thead><tbody>${rows}</tbody>`;
}

function renderFinCharts() {
  while (finCharts.length) finCharts.pop().destroy();
  const specs = activeSpecs().slice(0, 8);
  const days = seriesDays();
  const host = document.querySelector("#metric-charts");
  host.innerHTML = specs.map((spec) => `<div class="panel"><h3>${spec.label}</h3><div class="chart-box"><canvas id="chart-${spec.key}"></canvas></div></div>`).join("");
  specs.forEach((spec) => {
    const canvas = document.querySelector(`#chart-${spec.key}`);
    if (!canvas) return;
    finCharts.push(new Chart(canvas, {
      type: "line",
      data: {
        labels: days.map(periodLabel),
        datasets: [{
          label: spec.unit,
          data: days.map((day) => rawAmount(finRecord(day)?.[spec.key], spec.unit)),
          borderColor: PRIMARY,
          spanGaps: false,
          tension: 0.15,
        }],
      },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } },
    }));
  });
}

function renderSankey() {
  const years = Object.keys(financial.sankey.years).sort();
  if (!financial.sankey.years[finState.sankeyYear]) finState.sankeyYear = years[years.length - 1];
  window.LiquorSankey.render(document.querySelector("#sankey"), {
    pack: financial.sankey,
    year: finState.sankeyYear,
    prevYear: String(Number(finState.sankeyYear) - 1),
    yearList: years,
    name: "比亚迪",
    onYearChange: (year) => {
      finState.sankeyYear = year;
      renderSankey();
      renderBridges();
    },
  });
}

function renderBridges() {
  const row = financial.periods.find((item) => item.report_date === `${finState.sankeyYear}-12-31`)?.reported;
  const pack = financial.sankey.years[finState.sankeyYear];
  ["profit-bridge", "cash-bridge"].forEach((id) => {
    const existing = finCharts.find((chart) => chart.canvas?.id === id);
    if (existing) {
      existing.destroy();
      finCharts.splice(finCharts.indexOf(existing), 1);
    }
  });
  if (!row || !pack) return;
  finCharts.push(new Chart(document.querySelector("#profit-bridge"), {
    type: "bar",
    data: {
      labels: ["营业收入", "营业成本", "研发费用", "归母净利润"],
      datasets: [{ data: [pack.revenue, pack.cogs, pack.research, pack.parent], backgroundColor: [PRIMARY, "#c5ddd6", AMBER, "#1a9e5c"] }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, title: { display: true, text: `${finState.sankeyYear} 年报 · 亿元`, color: INK } } },
  }));
  finCharts.push(new Chart(document.querySelector("#cash-bridge"), {
    type: "bar",
    data: {
      labels: ["经营现金流", "资本开支", "开支后现金"],
      datasets: [{ data: [row.cfo, row.capex, row.owner_fcf].map((value) => value / 1e8), backgroundColor: [PRIMARY, AMBER, "#be4c48"] }],
    },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, title: { display: true, text: `${finState.sankeyYear} 年报 · 亿元`, color: INK } } },
  }));
}

function renderTabs() {
  document.querySelector("#fin-tabs").innerHTML = financial.catalog.groups.map((group) => `<button type="button" data-group="${group.id}" aria-pressed="${group.id === finState.group && !finState.query}">${group.label}</button>`).join("");
  document.querySelectorAll("#fin-tabs button").forEach((button) => {
    button.onclick = () => {
      finState.group = button.dataset.group;
      finState.query = "";
      document.querySelector("#metric-search").value = "";
      refreshFinancial();
    };
  });
}

function refreshFinancial() {
  document.querySelectorAll("[data-window]").forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.window === finState.window)));
  renderTabs();
  renderFinTable();
  renderFinCharts();
  renderSankey();
  renderBridges();
}

function exportFinancial() {
  const specs = activeSpecs();
  const days = seriesDays();
  const header = ["指标", ...days];
  const lines = [header.join(",")].concat(specs.map((spec) => [spec.label, ...days.map((day) => formatMetric(finRecord(day)?.[spec.key], spec.unit))].join(",")));
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "比亚迪研究台-财务指标.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

function bindFinancial() {
  document.querySelector("#fin-period").onchange = (event) => { finState.period = event.target.value; refreshFinancial(); };
  document.querySelector("#fin-range").onchange = (event) => { finState.range = Number(event.target.value); refreshFinancial(); };
  document.querySelectorAll("[data-window]").forEach((button) => {
    button.onclick = () => { finState.window = button.dataset.window; refreshFinancial(); };
  });
  document.querySelector("#metric-search").oninput = (event) => { finState.query = event.target.value.trim(); refreshFinancial(); };
  document.querySelector("#csv-button").onclick = exportFinancial;
  refreshFinancial();
}

function drawAll(data) {
  destroyCharts();
  drawRank(data);
  drawCaliber(data);
  drawMix(data);
  drawPower(data);
}

async function main() {
  const app = document.querySelector("#app");
  try {
    const [page, books] = await Promise.all([fetch("data.json"), fetch("financial.json")]);
    if (!page.ok || !books.ok) throw new Error("data");
    const data = await page.json();
    financial = await books.json();
    chartDefaults();
    app.innerHTML = renderOverview(data) + renderFinancials(financial) + renderCompetition(data) + renderBusiness(data) + renderSources(data);
    drawAll(data);
    bindFinancial();
  } catch (error) {
    app.innerHTML = `<p class="empty">研究数据没有读到（${error.message}）。请在比亚迪目录运行 python3 scripts/build_financials.py，再运行 python3 scripts/dashboard_server.py。</p>`;
  }
}

main();
