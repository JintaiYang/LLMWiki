const GROUPS = {
  profit: [
    ["revenue", "营业额"], ["cost", "销售成本"], ["gross_profit", "毛利"], ["selling", "销售及分销费用"],
    ["admin", "行政开支"], ["operating_income", "经营溢利"], ["interest_income", "利息收入"],
    ["finance", "融资成本"], ["associate", "应占联营公司溢利"], ["pretax", "除税前溢利"],
    ["tax", "税项"], ["net_income", "除税后溢利"], ["net_income_parent", "股东应占溢利"],
  ],
  dairy: [
    ["gross_margin", "毛利率"], ["selling_ratio", "销售费用率"], ["associate", "应占联营公司溢利"],
    ["goodwill", "商誉"], ["inventory", "存货"], ["receivables", "应收帐款"],
  ],
  cash: [
    ["cfo", "经营现金流"], ["capex", "资本开支"], ["owner_cash", "简化股东现金"],
    ["dividend", "已付股息"], ["cash", "现金及等价物"],
  ],
  balance: [
    ["assets", "总资产"], ["liabilities", "总负债"], ["equity", "总权益"],
    ["debt_total", "贷款合计"], ["goodwill", "商誉"],
  ],
};
const FLOW = GROUPS.profit.filter(([field]) => !["interest_income", "finance", "associate"].includes(field)).concat([
  ["interest_income", "利息收入"], ["finance", "融资成本"], ["associate", "应占联营公司溢利"],
]);
const RATIO = new Set(["gross_margin", "selling_ratio"]);

let data = null;
let chart = null;

function yi(value) {
  if (value == null || Number.isNaN(value)) return "—";
  const negative = value < 0;
  const rounded = Math.round((Math.abs(value) / 1e8) * 10) / 10;
  return `${negative ? "-" : ""}${rounded.toFixed(1)}`;
}

function show(field, value) {
  if (value == null || Number.isNaN(value)) return "—";
  if (RATIO.has(field)) return `${(value * 100).toFixed(1)}%`;
  return `${yi(value)} 亿元`;
}

function windowRows() {
  const name = document.querySelector("#window-select").value;
  if (name === "annual") return data.annual;
  if (name === "h1") return data.h1;
  if (name === "h2") return data.h2;
  return data.ttm;
}

function currentRow() {
  return windowRows()[document.querySelector("#period-select").value] || {};
}

function metrics() {
  const group = document.querySelector("#group-select").value;
  const selected = group === "all" ? Object.values(GROUPS).flat() : GROUPS[group];
  const seen = new Set();
  return selected.filter(([field]) => {
    if (seen.has(field)) return false;
    seen.add(field);
    return true;
  });
}

function renderMetrics() {
  const query = document.querySelector("#metric-search").value.trim();
  const rows = metrics().filter(([, label]) => !query || label.includes(query));
  const empty = document.querySelector("#search-empty");
  empty.hidden = rows.length > 0;
  const period = currentRow();
  document.querySelector("#metric-list").innerHTML = rows.map(([field, label]) => `<p class="metric"><span>${label}</span><span>${show(field, period[field])}</span></p>`).join("");
  const present = FLOW.filter(([field]) => period[field] != null);
  const missing = FLOW.filter(([field]) => period[field] == null).map(([, label]) => label);
  document.querySelector("#flow-list").innerHTML = present.map(([field, label]) => `<p class="metric"><span>${label}</span><span>${show(field, period[field])}</span></p>`).join("");
  document.querySelector("#flow-gap").textContent = missing.length ? `这一期没有单列：${missing.join("、")}` : "";
  const annualKey = periodKeyForSegments();
  const segment = annualKey ? data.segments[annualKey] : null;
  document.querySelector("#segment-list").innerHTML = segment
    ? segment.lines.map((line) => `<p class="metric"><span>${line.name}</span><span>${yi(line.revenue)} 亿元 · PDF 第 ${line.page} 页</span></p>`).join("")
    : "<p>这个报告期没有解析成功的产品分项。中期分部还没有从原文拆出来。</p>";
  document.querySelector("#cash-list").innerHTML = `<p>简化股东现金：${show("owner_cash", period.owner_cash)}</p><p>已付股息：${show("dividend", period.dividend)}</p><p>现金及等价物：${show("cash", period.cash)}。这笔钱不进入股权价值。</p>`;
  drawChart();
}

function periodKeyForSegments() {
  const key = document.querySelector("#period-select").value;
  if (data.segments[key]) return key;
  if (key.endsWith("H2")) {
    const annual = `${key.slice(0, 4)}1231`;
    return data.segments[annual] ? annual : null;
  }
  return null;
}

function drawChart() {
  const keys = Object.keys(data.annual).filter((key) => key >= "20151231").sort();
  if (chart) chart.destroy();
  chart = new Chart(document.querySelector("#metric-chart"), {
    type: "line",
    data: {
      labels: keys.map((key) => key.slice(0, 4)),
      datasets: [
        { label: "营业额（亿元）", data: keys.map((key) => data.annual[key].revenue / 1e8), borderColor: "#1b7a4e", tension: 0.15 },
        { label: "液态奶（亿元）", data: keys.map((key) => (data.segments[key]?.lines || []).find((line) => line.name === "液态奶")?.revenue / 1e8 ?? null), borderColor: "#c47b2b", tension: 0.15 },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

function renderValuation() {
  const c0 = data.valuation.c0;
  const shares = data.valuation.shares;
  const gText = document.querySelector("#g-input").value;
  const termText = document.querySelector("#gterm-input").value;
  const rText = document.querySelector("#r-input").value;
  const status = document.querySelector("#valuation-status");
  const perShare = document.querySelector("#per-share");
  perShare.textContent = "";
  const g = Number(gText);
  const gTerm = Number(termText);
  const r = Number(rText);
  if (gText === "" || termText === "" || rText === "" || [g, gTerm, r].some((value) => Number.isNaN(value))) {
    status.textContent = "请输入数字";
    return;
  }
  if (!(r > gTerm)) {
    status.textContent = "折现率必须大于永续增长率";
    return;
  }
  if (!(c0 > 0) || !(shares > 0)) {
    status.textContent = "简化股东现金或股数不足，不能计算";
    return;
  }
  let explicit = 0;
  let yearCash = 0;
  for (let t = 1; t <= 10; t += 1) {
    yearCash = c0 * ((1 + g) ** t);
    explicit += yearCash / ((1 + r) ** t);
  }
  const equity = explicit + (yearCash * (1 + gTerm) / (r - gTerm)) / ((1 + r) ** 10);
  status.textContent = "这是假设下的每股价值，单位人民币。现金及等价物没有加进去。";
  perShare.textContent = `${(equity / shares).toFixed(2)} 元`;
}

function fillPeriods() {
  const select = document.querySelector("#period-select");
  const current = select.value;
  const periods = Object.keys(windowRows()).sort();
  select.innerHTML = periods.map((period) => `<option>${period}</option>`).join("");
  select.value = periods.includes(current) ? current : periods[periods.length - 1];
  const name = document.querySelector("#window-select").value;
  document.querySelector("#window-note").textContent = name === "h2"
    ? "下半年等于年度减上半年，只减流量。资产负债表用年末余额。"
    : "港股不披露单季。TTM 在中期等于上年全年减上年中期再加本年中期。";
}

function exportCsv() {
  const period = document.querySelector("#period-select").value;
  const windowName = document.querySelector("#window-select").value;
  const row = currentRow();
  const lines = [["公司", data.company], ["代码", data.ticker], ["报告期", period], ["窗口", windowName]];
  metrics().forEach(([field, label]) => lines.push([label, row[field] ?? ""]));
  const blob = new Blob([lines.map((line) => line.join(",")).join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "mengniu.csv";
  link.click();
  URL.revokeObjectURL(url);
}

fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  document.querySelector("#overview-title").textContent = payload.company;
  const price = payload.price?.close == null ? "股价未知" : `${payload.price.date} 收盘 ${payload.price.close} 港币`;
  document.querySelector("#overview-meta").textContent = `${payload.ticker} · 基准日 ${payload.as_of} · 最新完整财年 ${payload.latest_period} · ${price}`;
  const shown = payload.latest_display;
  const props = payload.propositions;
  document.querySelector("#overview").innerHTML = `<p>2025 年营业额 ${shown.revenue} 亿元，股东应占溢利 ${shown.net_income_parent} 亿元，经营现金流 ${shown.cfo} 亿元。</p><p>机械状态：液态奶 ${props.prop1.status}；冰淇淋、奶粉与奶酪 ${props.prop2.status}；利润到现金 ${props.prop3.status}。待人确认。</p>`;
  document.querySelector("#structural-note").textContent = payload.structural_absent.length ? `这份港股利润表没有单列：${payload.structural_absent.join("、")}。` : "";
  document.querySelector("#source-list").innerHTML = payload.sources.map((item) => `<p><a href="${item.href}">${item.title}</a></p>`).join("");
  const base = payload.valuation.scenarios.base;
  if (base.g != null) document.querySelector("#g-input").value = String(base.g);
  document.querySelector("#gterm-input").value = String(base.g_term);
  document.querySelector("#r-input").value = String(base.r);
  fillPeriods();
  renderMetrics();
  renderValuation();
});

document.querySelector("#window-select").addEventListener("change", () => { fillPeriods(); renderMetrics(); });
document.querySelector("#period-select").addEventListener("change", renderMetrics);
document.querySelector("#group-select").addEventListener("change", renderMetrics);
document.querySelector("#metric-search").addEventListener("input", renderMetrics);
document.querySelector("#csv-button").addEventListener("click", exportCsv);
["g-input", "gterm-input", "r-input"].forEach((id) => {
  document.querySelector(`#${id}`).addEventListener("input", renderValuation);
});
