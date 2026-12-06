(function () {
  "use strict";
  const state = { data: null, mode: "ytd", group: "all", query: "", metric: "revenue", period: "20260930", sankeyYear: "2025", charts: [] };
  const $ = (id) => document.getElementById(id);

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }
  function num(value) {
    if (value == null || value === "") return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  function fmt(value, digits = 2) {
    const n = num(value);
    if (n == null) return "—";
    return n.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  function periodName(day) {
    const year = day.slice(0, 4);
    return { "0331": year + "年一季报", "0630": year + "年中报", "0930": year + "年三季报", "1231": year + "年报" }[day.slice(4)] || day;
  }
  function samePoint(day) {
    return state.data.periods.filter((item) => item.slice(4) === day.slice(4)).sort();
  }
  function prior(day) {
    return String(Number(day.slice(0, 4)) - 1) + day.slice(4);
  }
  function yoy(current, previous) {
    const a = num(current);
    const b = num(previous);
    if (a == null || b == null || b <= 0) return null;
    return (a - b) / b * 100;
  }
  function changeText(value, suffix = "%") {
    if (value == null) return "—";
    const text = (value > 0 ? "+" : "") + fmt(value, 1) + suffix;
    return `<span class="${value >= 0 ? "positive" : "negative"}">${text}</span>`;
  }
  function compare(current, previous, unit) {
    const a = num(current);
    const b = num(previous);
    if (a == null || b == null) return "—";
    if (unit === "%") return changeText(a - b, "个百分点");
    if (unit === "倍") return changeText(a - b, "倍");
    return changeText(yoy(current, previous));
  }
  function destroyCharts() {
    state.charts.forEach((chart) => chart.destroy());
    state.charts = [];
  }
  function chart(id, config) {
    const canvas = $(id);
    if (!canvas) return;
    state.charts.push(new Chart(canvas, config));
  }
  function lineConfig(labels, series, unit) {
    return {
      type: "line",
      data: { labels, datasets: series.map((item) => ({ label: item.label, data: item.data, borderColor: item.color, backgroundColor: item.color, tension: 0.15, spanGaps: false, pointRadius: 3 })) },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { boxWidth: 12 } } }, scales: { y: { title: { display: true, text: unit } } } },
    };
  }

  function render() {
    destroyCharts();
    const data = state.data;
    const row = data.records[state.mode][state.period];
    const previous = data.records[state.mode][prior(state.period)] || {};
    const groups = [["all", "全部"], ...[...new Map(data.metrics.map((item) => [item.group, item.group])).entries()]];
    const groupNames = { profit: "盈利", expense: "费用与收益", cash: "现金流", balance: "资产负债", working: "营运", returns: "回报" };
    $("workspace").innerHTML = `
      <section id="overview" class="section">
        <div class="page-head"><div><p class="eyebrow">CHINA SHENHUA · 601088.SH / 01088.HK</p><h1>一体化煤电运研究台</h1><p class="meta"><span class="live-dot">行情 ${esc(data.market.date)}</span><span>财务截至 2026-09-30</span><span>AKShare 优先，财报原文核对，iFinD 补汇率</span></p></div><div class="head-controls"><a class="primary" href="../Home.md">打开 Wiki</a></div></div>
        <div class="snapshot-banner"><div><h2>A股观察，H股优先复核</h2><p>这是 2026-12-05 研究判断，不是交易指令。基准简化自由现金流 23.83 元，低于 A 股 49.66 元；H 股人民币等价 ${fmt(data.market.h_rmb)} 元，仍高于现金法。</p></div><div class="badge-stack"><span class="tag warn">事实与假设分开</span><span class="tag blue">重述序列不拼接</span></div></div>
        <div class="kpi-strip">
          ${kpi("A股收盘", fmt(data.market.a_price), "元", "2026-12-04 · 东方财富")}
          ${kpi("H股收盘", fmt(data.market.h_price), "港元", "人民币等价 " + fmt(data.market.h_rmb) + " 元")}
          ${kpi("前三季度营收", fmt(row.revenue), "亿元", changeText(yoy(row.revenue, previous.revenue)) + " 同口径")}
          ${kpi("前三季度归母利润", fmt(row.net_profit), "亿元", changeText(yoy(row.net_profit, previous.net_profit)) + " · 不是原披露同比")}
        </div>
        <div class="overview-note">
          <article class="insight-card"><h3>自产煤贡献利润，外购煤贡献规模</h3><p>前三季度自产煤毛利占两类煤产品毛利的 96.6%，外购煤毛利率只有 4.3%。总销量稳定不能代替自产资源租金。</p></article>
          <article class="insight-card caution"><h3>并购后的现金约束已经改变旧印象</h3><p>前三季度经营现金 927 亿元，现金资本开支 471.81 亿元，简化剩余 455.19 亿元。这是合并口径，不能直接宣布足够覆盖归母股息。</p></article>
        </div>
        <div class="chart-grid">
          ${panel("chart-original-profit", "原年报收入与归母利润", "2016—2025 各年当时披露，不接重述序列", "亿元")}
          ${panel("chart-original-cash", "原年报经营现金与资本开支", "CFO − 现金CapEx 为合并简化剩余", "亿元")}
        </div>
      </section>
      <section id="financials" class="section">
        <div class="section-title"><h2>财务深度</h2><small>${data.metrics.length} 项 · 渠道快照可切累计、单季、滚动十二个月</small></div>
        <div class="metric-toolbar">
          <div class="controls">
            <label>报告期<select id="period">${data.periods.slice().reverse().map((day) => `<option value="${day}"${day === state.period ? " selected" : ""}>${esc(periodName(day))}</option>`).join("")}</select></label>
            <div class="segmented" id="modes">${[["ytd", "累计"], ["quarter", "单季"], ["ttm", "TTM"]].map(([id, label]) => `<button type="button" data-mode="${id}" class="${state.mode === id ? "active" : ""}">${label}</button>`).join("")}</div>
          </div>
          <input id="search" class="metric-search search-input" type="search" placeholder="搜索指标" value="${esc(state.query)}" aria-label="搜索指标">
        </div>
        <p class="section-supplement">新浪快照里的 2025 年三季报归母利润是重述后的 427.80 亿元，不是当初公布的 390.52 亿元。单季和 TTM 只在这份快照里差分，2025 年四季度因此不是原披露单季。资产负债表保持期末值。它的“上年同期”也来自这份快照，不一定等于三季报重述后的比较数。缺失不补零。</p>
        <div class="segmented" id="groups">${groups.map(([id]) => `<button type="button" data-group="${id}" class="${state.group === id ? "active" : ""}">${esc(groupNames[id] || "全部")}</button>`).join("")}</div>
        <div class="chart-grid" style="margin-top:16px">
          ${panel("chart-metric", "所选指标", ({ "0331": "各年一季报", "0630": "各年中报", "0930": "各年三季报", "1231": "各年年报" }[state.period.slice(4)] || "") + " · 同期", "")}
          ${panel("chart-cash", "现金与资本开支", periodName(state.period) + " · " + modeName(), "亿元")}
        </div>
        <div class="table-wrap" id="metric-table"></div>
        <div class="toolbar"><button type="button" id="export" class="primary">导出当前视图 CSV</button><span class="section-supplement">点击指标名称切换上方曲线。</span></div>
        <div class="wide-panel"><h3>利润流向</h3><div id="sankey"></div><p class="pnl-caption">年报流向来自同一新浪快照。2024 年及更早年份可能已按 2026 年同一控制合并重述，不与原年报曲线混用。</p></div>
      </section>
      <section id="operations" class="section">
        <div class="section-title"><h2>煤电运经营</h2><small>2026 年前三季度 · 三季报原文，渠道三表没有这些实物量</small></div>
        <div class="business-cards">${data.operations.map((item) => `<article class="business-card"><p>${esc(item.name)}</p><strong>${fmt(item.value, item.unit === "元/吨" || item.unit === "元/兆瓦时" ? 1 : 2)}</strong><small>${esc(item.unit)}</small><div>${esc(item.note)}</div></article>`).join("")}</div>
        <div class="chart-grid">
          ${panel("chart-segment", "分部税前利润", "抵销前 · 2026年前三季度", "亿元")}
          <div class="table-wrap"><table><thead><tr><th>分部</th><th>税前利润</th><th>变化</th><th>读法</th></tr></thead><tbody>${data.segments.map((item) => `<tr><td>${esc(item.name)}</td><td>${fmt(item.pbt)}</td><td>${esc(item.change)}</td><td>${esc(item.note)}</td></tr>`).join("")}</tbody></table></div>
        </div>
      </section>
      <section id="valuation" class="section">
        <div class="section-title"><h2>估值对照</h2><small>${esc(data.valuation.note)}</small></div>
        <div class="valuation-results">${data.valuation.cases.map((item) => `<article class="valuation-stat"><p>${esc(item.name)} · 简化自由现金流</p><strong>${fmt(item.fcfe)}</strong><small>元/股 · PE比较 ${fmt(item.pe)} · DDM ${fmt(item.ddm)}</small></article>`).join("")}</div>
        <div class="table-wrap" style="margin-top:16px"><table><thead><tr><th>情景</th><th>2027归母利润</th><th>EPS</th><th>假设DPS</th><th>静态PE</th><th>有限期DDM</th><th>简化FCFE</th><th>相对A股49.66元</th></tr></thead><tbody>${data.valuation.cases.map((item) => `<tr><td>${esc(item.name)}</td><td>${fmt(item.profit)}</td><td>${fmt(item.eps, 3)}</td><td>${fmt(item.dps, 3)}</td><td>${fmt(item.pe)}</td><td>${fmt(item.ddm)}</td><td>${fmt(item.fcfe)}</td><td>${Number(item.fcfe) < data.market.a_price ? "现金法低于现价" : "现金法高于现价"}</td></tr>`).join("")}</tbody></table></div>
        <div class="chart-grid">
          ${panel("chart-value", "基准折现率压力", "经营路径固定 · 摘自已复算模型", "元/股")}
          <form class="assumption-panel" id="yield-form"><h3>股息率试算</h3><p>只把输入的每股股息除以价格。它不是自由现金流价值，也不证明股息会维持。</p><label class="assumption-field">A股价格<span><input id="try-price" type="number" step="0.01" value="${data.market.a_price}"></span></label><label class="assumption-field">每股股息<span><input id="try-dps" type="number" step="0.01" value="2.01"></span></label><p id="try-yield" class="section-supplement"></p></form>
        </div>
      </section>
      <section id="sources" class="section">
        <div class="section-title"><h2>数据与来源</h2><small>取数顺序：AKShare，缺项回查财报 PDF，汇率用已归档 iFinD</small></div>
        <div class="source-grid">${data.sources.map((item) => `<article class="source-card"><h3>${esc(item.title)}</h3><p>${esc(item.provider)}</p><p><a href="../${esc(item.file)}">打开原始文件</a></p></article>`).join("")}</div>
        <div class="methodology"><p>本次核验 ${data.checks.filter((item) => item.passed).length} / ${data.checks.length} 通过。</p><ul>${data.limitations.map((item) => `<li>${esc(item)}</li>`).join("")}</ul></div>
      </section>`;
    draw(data, row);
    bind();
    if (window.lucide) lucide.createIcons();
    $("workspace").removeAttribute("aria-busy");
  }

  function kpi(label, value, unit, foot) {
    return `<article class="kpi"><div class="kpi-label">${esc(label)}</div><div class="kpi-value">${value}<small>${esc(unit)}</small></div><div class="kpi-foot">${foot}</div></article>`;
  }
  function panel(id, title, note, unit) {
    return `<article class="chart-panel"><div class="chart-head"><div><h3>${esc(title)}</h3><p>${esc(note)}</p></div><div class="chart-tools"><span class="chart-unit">${esc(unit)}</span><button type="button" class="expand" data-zoom="${id}" aria-label="放大${esc(title)}">＋</button></div></div><div class="chart-box"><canvas id="${id}"></canvas></div></article>`;
  }
  function modeName() {
    return { ytd: "累计", quarter: "单季", ttm: "TTM" }[state.mode];
  }
  function visibleMetrics() {
    const query = state.query.trim();
    return state.data.metrics.filter((item) => (state.group === "all" || item.group === state.group) && (!query || item.label.includes(query) || item.formula.includes(query)));
  }
  function draw(data, row) {
    const years = data.original.map((item) => item.year);
    chart("chart-original-profit", lineConfig(years, [
      { label: "营业收入", data: data.original.map((item) => item.revenue), color: "#087f70" },
      { label: "归母净利润", data: data.original.map((item) => item.profit), color: "#3679cc" },
    ], "亿元"));
    chart("chart-original-cash", lineConfig(years, [
      { label: "经营现金流", data: data.original.map((item) => item.cfo), color: "#087f70" },
      { label: "现金资本开支", data: data.original.map((item) => item.capex), color: "#be4c48" },
    ], "亿元"));
    const spec = data.metrics.find((item) => item.key === state.metric) || data.metrics[0];
    const points = samePoint(state.period);
    chart("chart-metric", lineConfig(points.map(periodName), [{ label: spec.label, data: points.map((day) => data.records[state.mode][day][spec.key]), color: "#087f70" }], spec.unit));
    chart("chart-cash", lineConfig(points.map(periodName), [
      { label: "经营现金流", data: points.map((day) => data.records[state.mode][day].cfo), color: "#087f70" },
      { label: "现金资本开支", data: points.map((day) => data.records[state.mode][day].capex), color: "#be4c48" },
    ], "亿元"));
    chart("chart-segment", { type: "bar", data: { labels: data.segments.map((item) => item.name), datasets: [{ label: "税前利润", data: data.segments.map((item) => item.pbt), backgroundColor: "#087f70" }] }, options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } } });
    chart("chart-value", { type: "bar", data: { labels: data.valuation.rates.map((item) => item.rate), datasets: [{ label: "基准简化FCFE", data: data.valuation.rates.map((item) => Number(item.fcfe)), backgroundColor: "#087f70" }, { label: "A股现价", data: data.valuation.rates.map(() => data.market.a_price), type: "line", borderColor: "#be4c48", pointRadius: 0 }] }, options: { responsive: true, maintainAspectRatio: false } });
    paintTable();
    if (window.LiquorSankey) LiquorSankey.render($("sankey"), { pack: data.sankey, year: state.sankeyYear, prevYear: String(Number(state.sankeyYear) - 1), yearList: Object.keys(data.sankey.years), name: "中国神华" });
    updateYield();
  }
  function paintTable() {
    const data = state.data;
    const row = data.records[state.mode][state.period];
    const oldRow = data.records[state.mode][prior(state.period)] || {};
    const cell = (item, value) => `${fmt(value)}${num(value) == null ? "" : esc(item.unit)}`;
    $("metric-table").innerHTML = `<table class="metric-table"><thead><tr><th>指标</th><th>本期</th><th>上年同期</th><th>变化</th><th>公式</th></tr></thead><tbody>${visibleMetrics().map((item) => `<tr><td><button type="button" data-metric="${item.key}">${esc(item.label)}</button></td><td>${cell(item, row[item.key])}</td><td>${fmt(oldRow[item.key])}</td><td>${compare(row[item.key], oldRow[item.key], item.unit)}</td><td class="formula">${esc(item.formula)}</td></tr>`).join("")}</tbody></table>`;
  }
  function updateYield() {
    const price = Number($("try-price")?.value);
    const dps = Number($("try-dps")?.value);
    const box = $("try-yield");
    if (!box) return;
    if (!(price > 0) || !(dps >= 0)) { box.textContent = "请输入正的价格。"; return; }
    box.textContent = `税前股息率 ${(dps / price * 100).toFixed(2)}%。若要求 5% / 6%，对应价格 ${(dps / 0.05).toFixed(2)} / ${(dps / 0.06).toFixed(2)} 元。`;
  }
  function bind() {
    $("period").addEventListener("change", (event) => { state.period = event.target.value; render(); });
    $("modes").addEventListener("click", (event) => { const mode = event.target.dataset.mode; if (mode) { state.mode = mode; render(); } });
    $("groups").addEventListener("click", (event) => { const group = event.target.dataset.group; if (group) { state.group = group; render(); } });
    $("search").addEventListener("input", (event) => { state.query = event.target.value; paintTable(); });
    $("metric-table").addEventListener("click", (event) => { const key = event.target.dataset.metric; if (key) { state.metric = key; render(); } });
    $("export").addEventListener("click", exportCsv);
    $("yield-form").addEventListener("input", updateYield);
    $("sankey").addEventListener("change", (event) => { if (event.target.classList.contains("pnl-year-select")) { state.sankeyYear = event.target.value; render(); } });
    $("sankey").addEventListener("click", (event) => {
      const button = event.target.closest("[data-year-step]");
      if (!button) return;
      const years = Object.keys(state.data.sankey.years).sort();
      const next = years[years.indexOf(state.sankeyYear) + Number(button.dataset.yearStep)];
      if (next) { state.sankeyYear = next; render(); }
    });
    document.querySelectorAll("[data-zoom]").forEach((button) => button.addEventListener("click", () => zoom(button.dataset.zoom)));
    document.querySelectorAll(".topbar nav a").forEach((link) => link.classList.toggle("active", link.getAttribute("href") === location.hash || (!location.hash && link.getAttribute("href") === "#overview")));
  }
  function exportCsv() {
    const rows = [["指标", "报告期", "口径", "数值", "单位"]];
    visibleMetrics().forEach((item) => state.data.periods.forEach((day) => rows.push([item.label, day, state.mode, state.data.records[state.mode][day][item.key] ?? "", item.unit])));
    const blob = new Blob(["\uFEFF" + rows.map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n")], { type: "text/csv" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `中国神华财务_${state.mode}.csv`;
    link.click();
  }
  function zoom(id) {
    const source = Chart.getChart(id);
    if (!source) return;
    $("dialog-title").textContent = source.canvas.closest(".chart-panel").querySelector("h3").textContent;
    const dialog = $("chart-dialog");
    dialog.showModal();
    if (state.zoom) state.zoom.destroy();
    state.zoom = new Chart($("zoom-chart"), { type: source.config.type, data: structuredClone(source.data), options: source.options });
  }
  $("close-dialog").addEventListener("click", () => $("chart-dialog").close());
  fetch("data.json").then((response) => response.json()).then((data) => { state.data = data; state.period = data.latest; render(); }).catch((error) => { $("workspace").innerHTML = `<p class="loading">数据没有读到：${esc(error.message)}</p>`; });
})();
