const charts = new Map();
let zoom = null;
let data = null;
const state = {
  mode: "year",
  period: "",
  range: 8,
  query: "",
  group: "all",
  metric: "revenue",
  scenario: "base",
  assumptions: null,
};

const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
const fmt = (value, digits = 2) => value == null || Number.isNaN(Number(value)) ? "—" : Number(value).toLocaleString("zh-CN", { maximumFractionDigits: digits, minimumFractionDigits: digits });
const pctText = (value) => value == null ? "—" : `${value > 0 ? "+" : ""}${fmt(value, 1)}%`;

function rowsOf() {
  if (state.mode === "quarter") return data.quarters;
  if (state.mode === "year") return data.cumulative.filter((row) => row.fp === "FY");
  return data.cumulative;
}

function label(row) {
  if (state.mode === "quarter" || row.single) return `${row.fy} ${row.fp}`;
  if (row.fp === "FY") return `${row.fy} 年报`;
  if (row.fp === "Q1") return `${row.fy} 一季报`;
  if (row.fp === "H1") return `${row.fy} 半年报`;
  return `${row.fy} 三季报`;
}

function current() {
  return rowsOf().find((row) => row.id === state.period) || rowsOf().at(-1);
}

function priorYear(row) {
  const fp = state.mode === "quarter" ? row.fp : row.fp;
  return rowsOf().find((item) => item.fy === row.fy - 1 && item.fp === fp);
}

function yoy(value, base) {
  if (value == null || base == null || base <= 0) return null;
  return (value / base - 1) * 100;
}

function changeHtml(value, base, unit) {
  if (value == null || base == null) return "<span class='kpi-foot'>缺少同期</span>";
  if (unit === "%") {
    const gap = value - base;
    const klass = gap >= 0 ? "positive" : "negative";
    return `<span class="${klass}">${gap > 0 ? "+" : ""}${fmt(gap, 1)} 个百分点</span>`;
  }
  if (unit === "倍" || unit === "天") {
    const gap = value - base;
    const klass = gap >= 0 ? "positive" : "negative";
    return `<span class="${klass}">${gap > 0 ? "+" : ""}${fmt(gap, 1)}</span>`;
  }
  const rate = yoy(value, base);
  if (rate == null) return "<span class='kpi-foot'>基数非正</span>";
  const klass = rate >= 0 ? "positive" : "negative";
  return `<span class="${klass}">${pctText(rate)}</span>`;
}

function windowRows() {
  const rows = rowsOf();
  const index = Math.max(0, rows.findIndex((row) => row.id === state.period));
  const end = index + 1;
  const start = state.range >= 80 ? 0 : Math.max(0, end - state.range);
  return rows.slice(start, end);
}

function destroy(prefix = "") {
  for (const [id, chart] of charts) {
    if (!prefix || id.startsWith(prefix)) {
      chart.destroy();
      charts.delete(id);
    }
  }
}

function equityValue(c0, growth, terminal, discount, netCash) {
  if (!(c0 > 0) || !(discount > terminal) || !Number.isFinite(growth)) return null;
  let present = 0;
  let cash = 0;
  for (let year = 1; year <= 10; year += 1) {
    cash = c0 * (1 + growth) ** year;
    present += cash / (1 + discount) ** year;
  }
  const terminalValue = cash * (1 + terminal) / (discount - terminal);
  return present + terminalValue / (1 + discount) ** 10 + netCash;
}

function plot(id, config) {
  const canvas = $(id);
  if (!canvas) return;
  charts.get(id)?.destroy();
  const chart = new Chart(canvas, config);
  charts.set(id, chart);
}

function lineChart(id, labels, datasets, unit) {
  plot(id, {
    type: "line",
    data: {
      labels,
      datasets: datasets.map((set, index) => ({
        borderWidth: 2,
        pointRadius: labels.length > 18 ? 0 : 3,
        tension: 0.15,
        spanGaps: false,
        borderColor: ["#0b6e8a", "#c26b3a", "#1f7a4d", "#8a4b6b", "#8a5a00"][index % 5],
        backgroundColor: ["#0b6e8acc", "#c26b3acc", "#1f7a4dcc", "#8a4b6bcc", "#8a5a00cc"][index % 5],
        ...set,
      })),
    },
    options: chartOptions(unit),
  });
}

function barChart(id, labels, datasets, unit, stacked = false) {
  plot(id, {
    type: "bar",
    data: {
      labels,
      datasets: datasets.map((set, index) => ({
        backgroundColor: ["#0b6e8a", "#c26b3a", "#1f7a4d", "#8a4b6b", "#8a5a00", "#8aa0a8"][index % 6],
        ...set,
      })),
    },
    options: chartOptions(unit, stacked),
  });
}

function chartOptions(unit, stacked = false) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { position: "bottom", labels: { boxWidth: 10, font: { size: 11 } } },
      tooltip: { callbacks: { label: (item) => `${item.dataset.label}：${fmt(item.parsed.y)} ${item.dataset.unit || unit}` } },
    },
    scales: {
      x: { stacked, grid: { display: false }, ticks: { maxRotation: 0, maxTicksLimit: 8 } },
      y: { stacked, grid: { color: "#e6eef0" } },
    },
  };
}

function panel(id, title, note, unit) {
  return `<article class="panel"><div class="chart-head"><div><h3>${esc(title)}</h3><p>${esc(note)}</p></div><button class="expand" type="button" data-expand="${id}">放大</button></div><div class="chart-box"><canvas id="${id}"></canvas></div></article>`;
}

function kpi(label, value, unit, foot) {
  return `<div class="kpi"><div class="kpi-label">${esc(label)}</div><div class="kpi-value">${value} <small>${esc(unit)}</small></div><div class="kpi-foot">${foot}</div></div>`;
}

function visibleMetrics() {
  const query = state.query.trim().toLowerCase();
  const items = data.metrics.flatMap((group) => group.items.map((item) => ({ ...item, group: group.label, groupId: group.id })));
  return items.filter((item) => {
    if (state.group !== "all" && item.groupId !== state.group) return false;
    if (!query) return true;
    return `${item.label} ${item.formula} ${item.group}`.toLowerCase().includes(query);
  });
}

function render() {
  destroy();
  const row = current();
  state.period = row.id;
  const previous = priorYear(row);
  const fy2025 = data.cumulative.find((item) => item.fy === 2025 && item.fp === "FY");
  const q3 = data.cumulative.find((item) => item.period_end === "2026-09-30");
  const product = data.segments.product;
  const latestProduct = product.find((item) => item.period === "2025");
  const priorProduct = product.find((item) => item.period === "2024");
  const region = data.segments.region.find((item) => item.period === "2025");
  const cal = data.calibers;
  const serviceMix = latestProduct.service / fy2025.revenue * 100;
  const serviceMixPrior = priorProduct.service / data.cumulative.find((item) => item.fy === 2024 && item.fp === "FY").revenue * 100;
  const rows = rowsOf();
  const view = windowRows();
  const metrics = visibleMetrics();
  const assumption = state.assumptions[state.scenario];
  $("app").innerHTML = `
    <div id="overview" class="page-head">
      <div>
        <h1>联影医疗<small>${esc(data.ticker)} · 高端医学影像、放疗与服务</small></h1>
        <div class="meta">研究日 ${esc(data.as_of)} · 收盘 ${esc(data.price.date)} ${fmt(data.price.close)} 元 · 总股本 ${fmt(data.shares / 1e8, 3)} 亿股 · 市值 ${fmt(data.market_cap_yi, 1)} 亿元</div>
      </div>
      <div class="controls">
        <div class="segmented" role="group" aria-label="报告口径">
          ${[["year", "年度"], ["ytd", "累计"], ["quarter", "单季"]].map(([id, name]) => `<button type="button" data-mode="${id}" class="${state.mode === id ? "on" : ""}">${name}</button>`).join("")}
        </div>
        <label>报告期 <select id="period">${rows.map((item) => `<option value="${item.id}" ${item.id === state.period ? "selected" : ""}>${esc(label(item))}</option>`).reverse().join("")}</select></label>
        <label>窗口 <select id="range">${[[8, "近 8 期"], [12, "近 12 期"], [20, "近 20 期"], [80, "全部"]].map(([count, name]) => `<option value="${count}" ${state.range === count ? "selected" : ""}>${name}</option>`).join("")}</select></label>
      </div>
    </div>
    <section class="kpis" aria-label="当前报告期">
      ${kpi("营业收入", fmt(row.revenue), "亿元", changeHtml(row.revenue, previous?.revenue, "亿元"))}
      ${kpi("归母净利润", fmt(row.parent_np), "亿元", changeHtml(row.parent_np, previous?.parent_np, "亿元"))}
      ${kpi("毛利率", fmt(row.gross_margin, 1), "%", changeHtml(row.gross_margin, previous?.gross_margin, "%"))}
      ${kpi("经营现金流", fmt(row.cfo), "亿元", changeHtml(row.cfo, previous?.cfo, "亿元"))}
    </section>
    <div class="cards">
      <article class="card ok"><h3>2025 年设备回暖，服务仍更赚钱</h3><p>收入 <strong>${fmt(fy2025.revenue)} 亿元</strong>，同比 34.0%。设备收入 <strong>${fmt(latestProduct.equipment)} 亿元</strong>，毛利率 ${fmt(latestProduct.equipment_gm, 1)}%。维修服务 <strong>${fmt(latestProduct.service)} 亿元</strong>，毛利率 ${fmt(latestProduct.service_gm, 1)}%，占收入 ${fmt(serviceMix, 1)}%，比 2024 年的 ${fmt(serviceMixPrior, 1)}% 略低，因为设备恢复得更快。</p></article>
      <article class="card watch"><h3>现金留在四季度，2026 年 9 月存货先上去了</h3><p>2025 年经营现金流 <strong>${fmt(fy2025.cfo)} 亿元</strong>，第四季度占了大头。2026 年 9 月末存货 <strong>${fmt(q3.inventory)} 亿元</strong>，其他非流动资产 <strong>${fmt(q3.other_noncurrent)} 亿元</strong>。三季报没有解释后一项的构成。净现金从年初的 ${fmt(fy2025.net_cash)} 亿元降到 ${fmt(q3.net_cash)} 亿元。</p></article>
    </div>

    <section id="industry" class="section">
      <div class="section-head"><h2>行业读法</h2><small>影像设备看四件事：境内招标节奏、装机后的服务、境外放量、医院回款季节</small></div>
      <div class="readings">
        <article class="reading"><span>境内主营 2025</span><b>${fmt(region.domestic)}</b><em>亿元 · 毛利率 ${fmt(region.domestic_gm, 1)}%</em></article>
        <article class="reading"><span>境外主营 2025</span><b>${fmt(region.overseas)}</b><em>亿元 · 同比 ${fmt(cal.overseas_main_yoy, 1)}% · 毛利率 ${fmt(region.overseas_gm, 1)}%</em></article>
        <article class="reading"><span>服务收入占比</span><b>${fmt(serviceMix, 1)}%</b><em>2024 年为 ${fmt(serviceMixPrior, 1)}% · 全球装机 ${esc(cal.installed_base)}</em></article>
        <article class="reading"><span>2025 研发投入</span><b>${fmt(cal.rd_ratio_2025, 1)}%</b><em>其中资本化 ${fmt(cal.rd_capitalized_ratio_2025, 1)}% · 加权 ROE ${fmt(cal.roe_2025, 1)}%</em></article>
      </div>
      <p class="note">境外有两个口径。主营境外按终端装机地 ${fmt(cal.overseas_main_yi)} 亿元，占主营 ${fmt(cal.overseas_main_share_of_main, 1)}%，同比 ${fmt(cal.overseas_main_yoy, 1)}%。正文里的海外业务收入 ${fmt(cal.overseas_narrative_yi)} 亿元，占总收入 ${fmt(cal.overseas_narrative_share, 1)}%，同比 ${fmt(cal.overseas_narrative_yoy, 1)}%。页面并列，不互相替换。市场份额排名来自公司转述的灼识咨询，原始报告未入库。</p>
      <div class="grid">
        ${panel("chart-region", "境内与境外主营收入", "2019–2021 为东财口径，2025 已与年报核对", "亿元")}
        ${panel("chart-cfo", "单季经营现金流", "影像设备的回款集中在第四季度", "亿元")}
      </div>
    </section>

    <section id="mix" class="section">
      <div class="section-head"><h2>产品与地区</h2><small>2022–2023 年报的东财快照没有 MR/CT/MI 分线，这两年留空</small></div>
      <div class="grid">
        ${panel("chart-product", "设备、服务与软件", "2019–2021 服务科目叫维保服务，其后叫维修服务", "亿元")}
        ${panel("chart-margin", "设备与服务毛利率", "服务毛利率高于整机，是装机基数的变现", "%")}
        ${panel("chart-modality", "2024 与 2025 设备分线", "年报第 97 页，单位由万元换算", "亿元")}
        ${panel("chart-price", "不复权收盘价", data.price.date + " 收于 " + fmt(data.price.close) + " 元", "元")}
      </div>
      <div class="table-wrap" style="margin-top:12px">
        <table>
          <caption class="note" style="caption-side:bottom;text-align:left;padding:8px 10px">2025 年产销量，年报第 98 页。超声和生命科学仪器没有单独的销量行。经销收入占主营 ${fmt(data.segments.channel.dealer_share_of_main, 1)}%，前五名客户占年度销售 ${fmt(data.segments.channel.top5_share, 1)}%。</caption>
          <thead><tr><th>产品</th><th>生产（台）</th><th>销售（台）</th><th>库存（台）</th><th>销量同比</th></tr></thead>
          <tbody>${data.segments.volume.map((item) => `<tr><td>${esc(item.name)}</td><td>${item.produced}</td><td>${item.sold}</td><td>${item.stock}</td><td>${fmt(item.sold_yoy, 1)}%</td></tr>`).join("")}</tbody>
        </table>
      </div>
    </section>

    <section id="financials" class="section">
      <div class="section-head"><h2>财务指标</h2><small>${esc(label(view[0]))} – ${esc(label(view.at(-1)))} · 点一行看趋势 · 缺失留空</small></div>
      <div class="toolbar">
        <div class="controls">
          <label>分组 <select id="metric-group"><option value="all">全部</option>${data.metrics.map((group) => `<option value="${group.id}" ${state.group === group.id ? "selected" : ""}>${esc(group.label)}</option>`).join("")}</select></label>
          <input id="metric-search" class="metric-search" type="search" placeholder="搜索指标或口径" value="${esc(state.query)}" aria-label="搜索指标">
        </div>
        <button id="export-csv" type="button">导出 CSV</button>
      </div>
      <div class="grid" style="margin-bottom:12px">
        ${panel("chart-focus", "所选指标", metrics.find((item) => item.key === state.metric)?.formula || "", "")}
        ${panel("chart-work", "应收、存货与合同负债", "期末余额。单季视图仍用期末数，不做差分", "亿元")}
      </div>
      ${metrics.length ? `<div class="table-wrap"><table id="metric-table"><thead><tr><th>指标</th><th>口径</th>${view.map((item) => `<th>${esc(label(item))}</th>`).join("")}</tr></thead><tbody>
        ${metrics.map((item) => `<tr data-metric="${item.key}" class="${item.key === state.metric ? "hit" : ""}"><td>${esc(item.label)}</td><td class="formula">${esc(item.formula)}</td>${view.map((period) => `<td>${fmt(period[item.key], item.unit === "%" || item.unit === "天" ? 1 : 2)}</td>`).join("")}</tr>`).join("")}
      </tbody></table></div>` : `<div class="empty-state" role="status">没有匹配的指标。换个词，或把分组改回全部。</div>`}
    </section>

    <section id="valuation" class="section">
      <div class="section-head"><h2>估值</h2><small>每股价值只跟左边的假设一起出现。${esc(data.price.date)} 收盘 ${fmt(data.price.close)} 元</small></div>
      <div class="valuation">
        <form id="assumption-form" class="panel assumption">
          <h3>10 年资本开支后现金</h3>
          <p class="note">起点是 2025 年经营现金流减去资本开支，${fmt(data.valuation.c0_yuan / 1e8)} 亿元。净现金 ${fmt(data.valuation.net_cash_yuan / 1e8)} 亿元，含已核对的交易性金融资产。2021–2025 这组现金的复合增速是 ${fmt((data.valuation.cagr || 0) * 100, 2)}%。</p>
          <div class="scenario-row">
            ${[["bear", "悲观"], ["base", "基准"], ["bull", "乐观"]].map(([id, name]) => `<button type="button" data-scenario="${id}" class="${state.scenario === id ? "on" : ""}">${name}</button>`).join("")}
          </div>
          <label class="field">显式增速 %<input id="input-g" type="number" step="0.1" value="${fmt(assumption.g * 100, 2)}"></label>
          <label class="field">永续增长 %<input id="input-gt" type="number" step="0.1" value="${fmt(assumption.g_term * 100, 2)}"></label>
          <label class="field">折现率 %<input id="input-r" type="number" step="0.1" value="${fmt(assumption.r * 100, 2)}"></label>
          <p id="model-error" class="model-error"></p>
          <button id="reset-assumptions" type="button">恢复这一情景的预设</button>
        </form>
        <div>
          <div class="results" id="value-cards"></div>
          <article class="panel" style="margin-top:12px"><div class="chart-head"><div><h3>基准折现率下，增速对应的股权价值</h3><p>横线是 ${esc(data.price.date)} 的市值 ${fmt(data.market_cap_yi, 1)} 亿元</p></div></div><div class="chart-box"><canvas id="chart-value"></canvas></div></article>
          <p id="reverse-note" class="note"></p>
        </div>
      </div>
    </section>

    <section id="sources" class="section">
      <div class="section-head"><h2>数据来源</h2><small>链接由本地服务打开原件</small></div>
      <div class="sources">
        ${data.sources.map((item) => `<article class="card"><h3>${esc(item.title)} <span class="tag">${esc(item.level)}</span></h3><p>${esc(item.id)}</p><p><a href="/evidence/${esc(item.path)}">${esc(item.path)}</a></p></article>`).join("")}
      </div>
      <div class="table-wrap" style="margin-top:12px">
        <table><thead><tr><th>公告日</th><th>分红</th><th>每 10 股（元）</th><th>股权登记日</th></tr></thead>
        <tbody>${data.dividends.map((item) => `<tr><td>${esc(item.announce)}</td><td>${esc(item.kind)}</td><td>${fmt(item.per_10)}</td><td>${esc(item.register)}</td></tr>`).join("")}</tbody></table>
      </div>
      <p class="note">2025 年度末期预案现金红利 1.476 亿元，基数扣掉了 2026-03-31 回购专户的 413.4 万股。市值仍用全部 8.242 亿股乘收盘价。东财快照没有交易性金融资产，2024 年末、2025 年末和 2026 年 9 月末这三项用定期报告补过。</p>
    </section>`;
  bind();
  draw(view, metrics);
  paintValuation();
}

function draw(view, metrics) {
  const labels = view.map((row) => label(row));
  const metric = data.metrics.flatMap((group) => group.items).find((item) => item.key === state.metric) || data.metrics[0].items[0];
  lineChart("chart-focus", labels, [{ label: metric.label, data: view.map((row) => row[metric.key]), unit: metric.unit }], metric.unit);
  barChart("chart-work", labels, [
    { label: "应收账款", data: view.map((row) => row.receivables) },
    { label: "存货", data: view.map((row) => row.inventory) },
    { label: "合同负债", data: view.map((row) => row.contract_liab) },
  ], "亿元");
  const quarters = data.quarters.filter((row) => row.fy >= 2022);
  barChart("chart-cfo", quarters.map((row) => `${row.fy}${row.fp}`), [{ label: "经营现金流", data: quarters.map((row) => row.cfo) }], "亿元");
  const regions = data.segments.region;
  lineChart("chart-region", regions.map((row) => row.period), [
    { label: "境内", data: regions.map((row) => row.domestic) },
    { label: "境外", data: regions.map((row) => row.overseas) },
  ], "亿元");
  const products = data.segments.product;
  barChart("chart-product", products.map((row) => row.period), [
    { label: "设备", data: products.map((row) => row.equipment) },
    { label: "服务", data: products.map((row) => row.service) },
    { label: "软件", data: products.map((row) => row.software) },
    { label: "其他", data: products.map((row) => row.other) },
  ], "亿元", true);
  lineChart("chart-margin", products.map((row) => row.period), [
    { label: "设备毛利率", data: products.map((row) => row.equipment_gm) },
    { label: "服务毛利率", data: products.map((row) => row.service_gm) },
  ], "%");
  const modality = data.segments.modality;
  barChart("chart-modality", ["CT", "MR", "MI", "XR", "RT"], modality.map((row) => ({
    label: String(row.year),
    data: ["CT", "MR", "MI", "XR", "RT"].map((key) => row[key]),
  })), "亿元");
  lineChart("chart-price", data.prices.map((row) => row.date.slice(2)), [{ label: "收盘价", data: data.prices.map((row) => row.close) }], "元");
  const curve = data.valuation.curve;
  plot("chart-value", {
    type: "line",
    data: {
      labels: curve.map((point) => `${fmt(point.g * 100, 0)}%`),
      datasets: [
        { label: "股权价值", data: curve.map((point) => point.equity_yi), borderColor: "#0b6e8a", pointRadius: 0, tension: 0.15 },
        { label: "市值", data: curve.map(() => data.market_cap_yi), borderColor: "#b42318", borderDash: [4, 4], pointRadius: 0 },
      ],
    },
    options: chartOptions("亿元"),
  });
}

function paintValuation() {
  const box = $("model-error");
  const cards = $("value-cards");
  const note = $("reverse-note");
  if (!box || !cards) return;
  const parsed = readAssumptions();
  if (parsed.error) {
    box.textContent = parsed.error;
    cards.innerHTML = ["股权价值", "每股价值", "相对收盘价"].map((name) => `<article class="result"><span>${name}</span><b>—</b><small>输入不合法，没有算出数</small></article>`).join("");
    return;
  }
  box.textContent = "";
  const equity = equityValue(data.valuation.c0_yuan, parsed.g, parsed.gTerm, parsed.r, data.valuation.net_cash_yuan);
  const perShare = equity / data.valuation.shares;
  const gap = perShare / data.price.close - 1;
  cards.innerHTML = `
    <article class="result"><span>股权价值</span><b>${fmt(equity / 1e8, 1)}</b><small>亿元，含净现金</small></article>
    <article class="result"><span>每股价值</span><b>${fmt(perShare)}</b><small>元 · 分母是期末总股本</small></article>
    <article class="result"><span>相对 ${esc(data.price.date)} 收盘价</span><b class="${gap >= 0 ? "positive" : "negative"}">${pctText(gap * 100)}</b><small>收盘 ${fmt(data.price.close)} 元。这是假设下的差额，不是目标价</small></article>`;
  const top = data.valuation.curve.at(-1);
  note.textContent = data.valuation.implied_g == null
    ? `反向估值在 -20% 到 25% 内无解。按基准折现率 8%、永续增长 2.5%，显式增速 25% 时股权价值 ${fmt(top.equity_yi, 1)} 亿元，仍低于市值 ${fmt(data.market_cap_yi, 1)} 亿元。起点现金只有 ${fmt(data.valuation.c0_yuan / 1e8)} 亿元，因为 2025 年资本开支 20.93 亿元。`
    : `使股权价值等于市值的显式增速约为 ${fmt(data.valuation.implied_g * 100, 1)}%。`;
}

function readAssumptions() {
  const g = Number($("input-g").value);
  const gTerm = Number($("input-gt").value);
  const r = Number($("input-r").value);
  if (![g, gTerm, r].every((value) => Number.isFinite(value))) return { error: "请输入数字。空值或无法解析时不计算。" };
  if (g < -20 || g > 40) return { error: "显式增速只接受 -20% 到 40%。" };
  if (gTerm < 0 || gTerm > 8) return { error: "永续增长只接受 0% 到 8%。" };
  if (r <= 0 || r > 25) return { error: "折现率只接受大于 0 且不超过 25%。" };
  if (r / 100 <= gTerm / 100) return { error: "折现率必须高于永续增长，否则终值没有意义。" };
  return { g: g / 100, gTerm: gTerm / 100, r: r / 100 };
}

function bind() {
  document.querySelectorAll("[data-mode]").forEach((button) => {
    button.onclick = () => {
      state.mode = button.dataset.mode;
      state.period = rowsOf().at(-1).id;
      render();
    };
  });
  $("period").onchange = () => { state.period = $("period").value; render(); };
  $("range").onchange = () => { state.range = Number($("range").value); render(); };
  $("metric-group").onchange = () => { state.group = $("metric-group").value; render(); };
  $("metric-search").oninput = () => {
    state.query = $("metric-search").value;
    const caret = $("metric-search").selectionStart;
    render();
    const box = $("metric-search");
    if (box) { box.focus(); box.setSelectionRange(caret, caret); }
  };
  document.querySelectorAll("[data-metric]").forEach((row) => {
    row.onclick = () => { state.metric = row.dataset.metric; render(); };
  });
  $("assumption-form").onsubmit = (event) => event.preventDefault();
  $("export-csv").onclick = exportCsv;
  document.querySelectorAll("[data-scenario]").forEach((button) => {
    button.onclick = () => {
      const parsed = readAssumptions();
      if (!parsed.error) state.assumptions[state.scenario] = { g: parsed.g, g_term: parsed.gTerm, r: parsed.r };
      state.scenario = button.dataset.scenario;
      render();
    };
  });
  ["input-g", "input-gt", "input-r"].forEach((id) => {
    $(id).oninput = () => {
      const parsed = readAssumptions();
      if (!parsed.error) state.assumptions[state.scenario] = { g: parsed.g, g_term: parsed.gTerm, r: parsed.r };
      paintValuation();
    };
  });
  $("reset-assumptions").onclick = () => {
    state.assumptions[state.scenario] = { ...data.valuation.presets[state.scenario] };
    render();
  };
  document.querySelectorAll("[data-expand]").forEach((button) => {
    button.onclick = () => {
      const chart = charts.get(button.dataset.expand);
      if (!chart) return;
      zoom?.destroy();
      $("dialog-title").textContent = button.closest(".panel").querySelector("h3").textContent;
      $("chart-dialog").showModal();
      zoom = new Chart($("zoom-chart"), { type: chart.config.type, data: structuredClone(chart.data), options: { ...chart.config.options, animation: false } });
    };
  });
  document.querySelectorAll(".topbar nav a").forEach((link) => {
    link.onclick = () => {
      document.querySelectorAll(".topbar nav a").forEach((item) => item.classList.remove("active"));
      link.classList.add("active");
    };
  });
}

function exportCsv() {
  const view = windowRows();
  const metrics = visibleMetrics();
  const header = ["指标", "单位", "口径", ...view.map((row) => label(row))];
  const lines = [header, ...metrics.map((item) => [item.label, item.unit, item.formula, ...view.map((row) => row[item.key] ?? "")])];
  const csv = lines.map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
  const blob = new Blob([`\uFEFF公司,联影医疗\n代码,688271.SH\n${csv}`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "联影医疗财务指标.csv";
  link.click();
  URL.revokeObjectURL(url);
}

function checkFormula() {
  const base = data.valuation.scenarios.base;
  const equity = equityValue(data.valuation.c0_yuan, base.g, base.g_term, base.r, data.valuation.net_cash_yuan);
  const gap = Math.abs(equity / data.valuation.shares - base.per_share);
  if (gap > 0.05) {
    const banner = document.createElement("p");
    banner.className = "model-error";
    banner.textContent = "页面里的估值公式和数据包不一致，已停止显示每股价值。";
    $("app").prepend(banner);
    return false;
  }
  return true;
}

$("close-dialog").onclick = () => $("chart-dialog").close();
fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  state.period = data.cumulative.filter((row) => row.fp === "FY").at(-1).id;
  state.assumptions = structuredClone(data.valuation.presets);
  if (checkFormula()) render();
}).catch((error) => {
  $("app").innerHTML = `<p class="empty-state">没有读到 data.json。${esc(error.message)}</p>`;
});
