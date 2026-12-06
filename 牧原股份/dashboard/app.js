const charts = new Map();
let zoom = null;
let data = null;
const state = { mode: "ytd", period: "", range: 12, sankeyYear: "2025", multiple: 15 };

const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
const fmt = (value, digits = 1) => value == null || Number.isNaN(Number(value)) ? "—" : Number(value).toLocaleString("zh-CN", { maximumFractionDigits: digits, minimumFractionDigits: digits });
const rowsOf = () => state.mode === "quarter" ? data.quarters : state.mode === "year" ? data.cumulative.filter((row) => row.fp === "FY") : data.cumulative;

function label(row) {
  if (state.mode === "quarter") return `${row.fy}${row.fp}`;
  if (row.fp === "FY") return `${row.fy} 年报`;
  if (row.fp === "Q1") return `${row.fy} 一季报`;
  if (row.fp === "H1") return `${row.fy} 半年报`;
  return `${row.fy} 三季报`;
}

function current() {
  return rowsOf().find((row) => row.id === state.period) || rowsOf().at(-1);
}

function prior(row) {
  return rowsOf().find((item) => item.fy === row.fy - 1 && item.fp === row.fp);
}

function change(value, base, unit = "亿元") {
  if (value == null || base == null) return "<span class='change'>缺少同期</span>";
  if (unit === "%") {
    const gap = value - base;
    return `<span class="change ${gap >= 0 ? "positive" : "negative"}">${gap > 0 ? "+" : ""}${fmt(gap)} pp</span>`;
  }
  if (base <= 0) return `<span class="change">基数非正</span>`;
  const rate = (value / base - 1) * 100;
  return `<span class="change ${rate >= 0 ? "positive" : "negative"}">${rate > 0 ? "+" : ""}${fmt(rate)}%</span>`;
}

function windowRows() {
  const rows = rowsOf();
  const index = Math.max(0, rows.findIndex((row) => row.id === state.period));
  const end = index < 0 ? rows.length : index + 1;
  return rows.slice(Math.max(0, end - state.range), end);
}

function destroy(prefix = "") {
  for (const [id, chart] of charts) {
    if (!prefix || id.startsWith(prefix)) {
      chart.destroy();
      charts.delete(id);
    }
  }
}

function panel(id, title, note, unit) {
  return `<article class="chart-panel"><div class="chart-head"><div><h3>${esc(title)}</h3><p>${esc(note)}</p></div><div class="chart-tools"><span class="chart-unit">${esc(unit)}</span><button class="expand" type="button" data-expand="${id}" aria-label="放大${esc(title)}">放大</button></div></div><div class="chart-box"><canvas id="${id}"></canvas></div></article>`;
}

function plot(id, labels, datasets, unit, extra = {}) {
  const canvas = $(id);
  if (!canvas) return;
  charts.get(id)?.destroy();
  const chart = new Chart(canvas, {
    type: extra.type || "line",
    data: {
      labels,
      datasets: datasets.map((set, index) => ({
        borderWidth: 2,
        pointRadius: labels.length > 24 ? 0 : 3,
        tension: 0.2,
        spanGaps: false,
        borderColor: ["#087f70", "#be4c48", "#3679cc", "#a97920"][index % 4],
        backgroundColor: ["#087f70cc", "#be4c48cc", "#3679cccc", "#a97920cc"][index % 4],
        ...set,
      })),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 11 } } },
        tooltip: { callbacks: { label: (item) => `${item.dataset.label}：${fmt(item.parsed.y)} ${item.dataset.unit || unit}` } },
      },
      scales: extra.scales || {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0 } },
        y: { grid: { color: "#edf1ee" } },
      },
    },
  });
  charts.set(id, chart);
}

function bindExpand() {
  document.querySelectorAll("[data-expand]").forEach((button) => {
    button.onclick = () => {
      const chart = charts.get(button.dataset.expand);
      if (!chart) return;
      zoom?.destroy();
      $("dialog-title").textContent = button.closest(".chart-panel").querySelector("h3").textContent;
      $("chart-dialog").showModal();
      zoom = new Chart($("zoom-chart"), { type: chart.config.type, data: structuredClone(chart.data), options: { ...chart.config.options, animation: false } });
    };
  });
}

function kpi(title, value, unit, foot) {
  return `<div class="kpi"><div class="kpi-label">${title}</div><div class="kpi-value">${value} <small>${unit}</small></div><div class="kpi-foot">${foot}</div></div>`;
}

function renderSankey() {
  const annual = data.cumulative.filter((row) => row.fp === "FY" && row.revenue != null && row.operating_income != null);
  const pack = { years: {} };
  for (const row of annual) {
    pack.years[String(row.fy)] = {
      revenue: row.revenue,
      total: row.revenue,
      cogs: row.cost,
      tax_add: row.tax_surcharge ?? 0,
      sale: row.selling,
      manage: row.admin,
      research: row.rd,
      finance: row.finance,
      operate_profit: row.operating_income,
      total_profit: row.pretax,
      tax: row.tax,
      parent: row.net_income_parent,
      minority: row.minority_pnl,
    };
  }
  if (!pack.years[state.sankeyYear]) state.sankeyYear = Object.keys(pack.years).at(-1);
  window.LiquorSankey.render($("sankey"), {
    pack,
    name: "牧原股份",
    year: state.sankeyYear,
    prevYear: String(Number(state.sankeyYear) - 1),
    yearList: Object.keys(pack.years),
    onYearChange: (year) => { state.sankeyYear = year; renderSankey(); },
  });
}

function render() {
  destroy();
  const rows = rowsOf();
  if (!rows.some((row) => row.id === state.period)) state.period = rows.at(-1).id;
  const row = current();
  const previous = prior(row);
  const view = windowRows();
  const labels = view.map(label);
  const valuation = data.valuation;
  const implied = valuation.equity_yi / state.multiple;
  $("workspace").innerHTML = `
    <div id="overview" class="section">
      <div class="page-head"><div>
        <p class="eyebrow">COMPANY RESEARCH / HOG CYCLE</p>
        <h1>牧原股份 <small>002714.SZ · 02714.HK</small></h1>
        <div class="meta"><span class="live-dot">财务至 2026 三季报 · 更正后</span><span>行情 2026-12-04</span><span>母猪截至 2026-09-30</span></div>
      </div></div>
      <div class="metric-toolbar"><div class="controls">
        <label>报告期 <select id="report">${rows.map((item) => `<option value="${item.id}" ${item.id === state.period ? "selected" : ""}>${label(item)}</option>`).reverse().join("")}</select></label>
        <div class="segmented" aria-label="财务窗口">
          <button type="button" data-mode="ytd" class="${state.mode === "ytd" ? "active" : ""}">累计</button>
          <button type="button" data-mode="quarter" class="${state.mode === "quarter" ? "active" : ""}">单季</button>
          <button type="button" data-mode="year" class="${state.mode === "year" ? "active" : ""}">年度</button>
        </div>
        <label>趋势 <select id="range">${[8, 12, 20, 40].map((count) => `<option value="${count}" ${state.range === count ? "selected" : ""}>${count === 40 ? "全部" : "近 " + count + " 期"}</option>`).join("")}</select></label>
      </div><span class="pill-note">${label(row)} · 流量按当前窗口，余额取期末</span></div>
      <div class="kpi-strip">
        ${kpi("营业收入", fmt(row.revenue), "亿元", `同比 ${change(row.revenue, previous?.revenue)}`)}
        ${kpi("归母净利润", fmt(row.net_income_parent), "亿元", `同比 ${change(row.net_income_parent, previous?.net_income_parent)}`)}
        ${kpi("毛利率", fmt(row.gross_margin), "%", `同比 ${change(row.gross_margin, previous?.gross_margin, "%")}`)}
        ${kpi("经营现金流", fmt(row.cfo), "亿元", `资本开支 ${fmt(row.capex)} 亿`)}
      </div>
      <div class="overview-note">
        <article class="insight-card"><h3>周期位置</h3><p>价格在深亏段。2026 年 11 月行情宝月均 9.21 元/公斤，公司 10 月销售均价 9.64 元，低于约 11.5 元完全成本和约 10 元现金成本。能繁母猪 3,602 万头，为 3,750 万头正常保有量的 96%，仍在绿色区间下半。全国出栏前三季度仍同比增加 1.4%。</p></article>
        <article class="insight-card caution"><h3>反转窗口</h3><p>基准推断是 2027 年二季度到三季度，价格回到完全成本之上，深亏结束。这不是利润高峰。母猪若降到 3,450 万头以下，高点后移到 2027 年底至 2028 年，高度仍受绿色区间限制。现价约对应 2025 年那种利润，市净率 ${fmt(valuation.pb)} 倍。</p></article>
      </div>
    </div>
    <nav class="section-nav" aria-label="本页章节"><a href="#cycle">生猪周期</a><a href="#competition">竞争格局</a><a href="#financials">财务指标</a><a href="#flow">利润流向</a><a href="#operations">出栏与成本</a><a href="#valuation">估值</a><a href="#sources">来源</a></nav>
    <section id="competition" class="section"><div class="section-title"><h2>竞争格局</h2><small>同一新浪利润表口径 · 2018–2025 年报 · 2026 年同行季报未入库</small></div>
      <div class="business-cards">${data.competition.companies.map((company) => `<article class="business-card"><p>${esc(company.model)}</p><strong>${esc(company.name)}</strong><div>${esc(company.note)}</div></article>`).join("")}</div>
      <div class="business-cards">${data.competition.shares.map((item) => `<article class="business-card"><p>${esc(item.label)}</p><strong>${esc(item.value)}</strong><div>${esc(item.note)}</div></article>`).join("")}</div>
      <div class="chart-grid">${panel("cmp-profit", "归母净利润对照", "差年份看谁少亏，普通年份看谁多赚", "亿元")}${panel("cmp-revenue", "营业收入对照", "新希望收入含饲料，不能当成养猪规模", "亿元")}</div>
      <div class="table-wrap"><table><thead><tr><th>年度</th>${data.competition.companies.map((company) => `<th>${esc(company.name)}归母净利</th>`).join("")}</tr></thead><tbody>
        ${data.competition.years.filter((year) => year >= 2021).map((year) => `<tr><td>${year}</td>${data.competition.companies.map((company) => `<td>${fmt(company.points.find((point) => point.year === year).parent)}</td>`).join("")}</tr>`).join("")}
      </tbody></table></div>
      <p class="section-supplement">2021 年温氏亏损 134 亿元时牧原仍盈利 69 亿元，2025 年牧原 155 亿元、温氏 53 亿元。利润差和自繁自养的方向一致，但本库没有同行的公斤完全成本，不能把这个差写成每公斤成本优势。牧原约占全国出栏一成，大到自己的放量会拖慢去化，又还没有大到单独决定猪价。</p>
    </section>
    <section id="cycle" class="section"><div class="section-title"><h2>生猪周期</h2><small>行情宝成交价 · 统计局母猪 · 公司销售简报</small></div>
      <div class="chart-grid">${panel("cycle-price", "全国成交均价", "2018 年以来月均 · 虚线为公司 9 月完全成本锚 11.5 元", "元/公斤")}${panel("cycle-sow", "能繁母猪", "绿区 3450–3862.5 万头 · 2026Q3 为 3602", "万头")}</div>
    </section>
    <section id="financials" class="section"><div class="section-title"><h2>财务指标</h2><small>${label(view[0])} – ${label(view.at(-1))} · 缺失留空，负基数不算同比</small></div>
      <div class="chart-grid">${panel("fin-profit", "收入与归母净利润", label(row), "亿元")}${panel("fin-margin", "毛利率与归母净利率", "比率取当前窗口", "%")}${panel("fin-cash", "经营现金流与资本开支", "简化剩余现金不是自由现金流", "亿元")}${panel("fin-debt", "货币资金与有息负债", "有息负债含一年内到期，不含租赁负债", "亿元")}</div>
    </section>
    <section id="flow" class="section"><div class="section-title"><h2>利润从哪里来，又流向哪里</h2><small>只使用完整年度 · 与上方单季窗口分开</small></div><div class="wide-panel"><div id="sankey"></div></div><p class="section-supplement">2026 年还没有年报，最近完整年度是 2025。亏损年度的营业利润为负时，图按报表原值标注。</p></section>
    <section id="operations" class="section"><div class="section-title"><h2>出栏、售价与成本</h2><small>10 月销售简报未经审计，可能与定期报告有尾差</small></div>
      <div class="business-cards">
        <article class="business-card"><p>1–10 月商品猪</p><strong>6,464.3</strong><small>万头</small><div>10 月单月同比 -16.4%</div></article>
        <article class="business-card"><p>10 月销售均价</p><strong>9.64</strong><small>元/公斤</small><div>低于约 10 元现金成本</div></article>
        <article class="business-card"><p>9 月完全成本</p><strong>11.5</strong><small>元/公斤以下</small><div>2025 年全年约 12 元</div></article>
      </div>
      <div class="chart-grid">${panel("ops-month", "2026 年公司月度销量与均价", "柱为销量，线为销售均价", "万头 / 元")}${panel("ops-mix", "分部收入", "最近一期产品构成，未抵消内部销售", "亿元")}</div>
      <div class="table-wrap"><table><thead><tr><th>2026</th><th>销量 / 万头</th><th>均价 / 元/公斤</th><th>销售收入 / 亿元</th></tr></thead><tbody>
        ${data.company_month_2026.map((item) => `<tr><td>${item.month} 月</td><td>${fmt(item.volume)}</td><td>${fmt(item.price, 2)}</td><td>${fmt(item.revenue)}</td></tr>`).join("")}
      </tbody></table></div>
    </section>
    <section id="valuation" class="section"><div class="section-title"><h2>估值</h2><small>行情与股本日期不同，页面同时保留 · 倍数是假设</small></div>
      <div class="snapshot-banner"><div><h2>A 股 ¥${fmt(valuation.a_price, 2)} <span class="tag">2026-12-04</span></h2><p>H 股 HK$${fmt(valuation.h_price, 2)} · 港元汇率 ${valuation.fx}（12 月 5 日）</p></div><div><h2>股权价值 ${fmt(valuation.equity_yi)} 亿</h2><p>市净率 ${fmt(valuation.pb)} 倍 · 净债务 ${fmt(valuation.net_debt_yi)} 亿</p></div></div>
      <div class="valuation-grid">
        <form id="assumption-form" class="assumption-panel"><h3>现价在要求多少利润</h3><p>股权价值除以假设倍数，得到需要持续赚到的归母净利润。不是目标价。</p>
          <label class="assumption-field">假设倍数<span><input id="multiple" type="number" min="5" max="40" step="1" value="${state.multiple}"> 倍</span></label>
          <p id="multiple-error" class="model-error hidden"></p>
          <div class="scenario-buttons"><button type="button" data-multiple="12">12 倍</button><button type="button" data-multiple="15">15 倍</button><button type="button" data-multiple="20">20 倍</button></div>
        </form>
        <div>
          <div class="valuation-results">
            <article class="valuation-stat"><p>隐含归母净利润</p><strong>${fmt(implied)} 亿</strong><small>2025 年实际 154.9 亿 · 2024 年 178.8 亿</small></article>
            <article class="valuation-stat"><p>相对 2025 年</p><strong>${fmt((implied / 154.9 - 1) * 100)}%</strong><small>正数表示现价要求比 2025 年更高的利润</small></article>
            <article class="valuation-stat"><p>基准情景</p><strong>2027Q2–Q3</strong><small>价格回到完全成本之上，深亏结束</small></article>
          </div>
          <div class="chart-panel" style="margin-top:15px"><div class="chart-head"><div><h3>不同倍数下的隐含利润</h3><p>竖线是当前倍数</p></div></div><div class="chart-box"><canvas id="val-implied"></canvas></div></div>
        </div>
      </div>
    </section>
    <section id="sources" class="section"><div class="section-title"><h2>数据来源</h2><small>原始文件在本库，链接由本地服务打开</small></div>
      <div class="source-grid">${data.sources.map((source) => `<article class="source-card"><h3>${esc(source.title)}</h3><p>${esc(source.note)}</p><a href="/evidence/${esc(source.file)}" target="_blank">打开原件</a></article>`).join("")}</div>
    </section>`;

  $("report").onchange = (event) => { state.period = event.target.value; render(); };
  $("range").onchange = (event) => { state.range = Number(event.target.value); render(); };
  document.querySelectorAll("[data-mode]").forEach((button) => { button.onclick = () => { state.mode = button.dataset.mode; render(); }; });
  $("multiple").oninput = (event) => {
    const value = Number(event.target.value);
    const error = $("multiple-error");
    if (!Number.isFinite(value) || value < 5 || value > 40) {
      error.textContent = "倍数请填 5 到 40 之间的数字。";
      error.classList.remove("hidden");
      return;
    }
    error.classList.add("hidden");
    state.multiple = value;
    render();
  };
  document.querySelectorAll("[data-multiple]").forEach((button) => { button.onclick = () => { state.multiple = Number(button.dataset.multiple); render(); }; });
  $("close-dialog").onclick = () => { zoom?.destroy(); zoom = null; $("chart-dialog").close(); };

  plot("cycle-price", data.price_monthly.map((item) => item.month), [
    { label: "成交均价", data: data.price_monthly.map((item) => item.price) },
    { label: "11.5 元成本锚", data: data.price_monthly.map(() => 11.5), borderDash: [5, 4], pointRadius: 0 },
  ], "元/公斤");
  const competitionYears = data.competition.years.map(String);
  plot("cmp-profit", competitionYears, data.competition.companies.map((company) => ({
    label: company.name,
    data: company.points.map((point) => point.parent),
  })), "亿元");
  plot("cmp-revenue", competitionYears, data.competition.companies.map((company) => ({
    label: company.name,
    data: company.points.map((point) => point.revenue),
  })), "亿元");
  plot("cycle-sow", data.sows.map((item) => item.label), [
    { label: "能繁母猪", data: data.sows.map((item) => item.sows) },
    { label: "绿区上沿", data: data.sows.map(() => data.bands.green_high), borderDash: [4, 4], pointRadius: 0 },
    { label: "绿区下沿", data: data.sows.map(() => data.bands.green_low), borderDash: [4, 4], pointRadius: 0 },
  ], "万头");
  plot("fin-profit", labels, [
    { label: "营业收入", data: view.map((item) => item.revenue) },
    { label: "归母净利润", data: view.map((item) => item.net_income_parent) },
  ], "亿元");
  plot("fin-margin", labels, [
    { label: "毛利率", data: view.map((item) => item.gross_margin) },
    { label: "归母净利率", data: view.map((item) => item.net_margin) },
  ], "%");
  plot("fin-cash", labels, [
    { type: "bar", label: "经营现金流", data: view.map((item) => item.cfo) },
    { type: "bar", label: "资本开支", data: view.map((item) => item.capex) },
  ], "亿元");
  plot("fin-debt", labels, [
    { label: "货币资金", data: view.map((item) => item.cash) },
    { label: "有息负债", data: view.map((item) => item.interest_debt) },
  ], "亿元");
  plot("ops-month", data.company_month_2026.map((item) => item.month + "月"), [
    { type: "bar", label: "销量", data: data.company_month_2026.map((item) => item.volume), yAxisID: "y" },
    { type: "line", label: "均价", data: data.company_month_2026.map((item) => item.price), yAxisID: "y1", unit: "元/公斤" },
  ], "万头", { scales: { x: { grid: { display: false } }, y: { position: "left" }, y1: { position: "right", min: 8, max: 14, grid: { drawOnChartArea: false } } } });
  const mixPeriod = data.segments.map((item) => item.period_end).sort().at(-1);
  const mix = data.segments.filter((item) => item.period_end === mixPeriod);
  plot("ops-mix", mix.map((item) => item.name), [{ type: "bar", label: mixPeriod.slice(0, 4) + " 收入", data: mix.map((item) => item.revenue) }], "亿元");
  const multiples = [8, 10, 12, 15, 18, 20];
  plot("val-implied", multiples.map(String), [{ type: "bar", label: "隐含利润", data: multiples.map((multiple) => valuation.equity_yi / multiple) }], "亿元");
  renderSankey();
  bindExpand();
  document.querySelectorAll(".topbar nav a").forEach((link) => {
    link.classList.toggle("active", link.getAttribute("href") === "#overview");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  $("close-dialog").addEventListener("click", () => { zoom?.destroy(); zoom = null; $("chart-dialog").close(); });
  fetch("data.json").then((response) => response.json()).then((payload) => { data = payload; render(); }).catch((error) => {
    $("workspace").innerHTML = `<p class="loading">数据没有读出来：${esc(error.message)}</p>`;
  });
});
