const FLOW = [
  ["revenue", "营业收入"],
  ["cost", "营业成本"],
  ["tax_surcharge", "税金及附加"],
  ["selling", "销售费用"],
  ["admin", "管理费用"],
  ["rd", "研发费用"],
  ["finance", "财务费用"],
  ["operating_income", "营业利润"],
  ["tax", "所得税费用"],
  ["net_income", "净利润"],
  ["net_income_parent", "归母净利润"],
];
const STOCKS = new Set(["cash", "assets", "liabilities", "equity", "shares"]);
const METRICS = FLOW.concat([
  ["gross_profit", "毛利"],
  ["cfo", "经营现金流"],
  ["capex", "资本开支"],
  ["owner_cash", "简化股东现金"],
  ["dividend", "现金分红"],
  ["cash", "货币资金"],
  ["assets", "总资产"],
]);

let data = null;
let chart = null;
let pharmaChart = null;

function yi(value) {
  if (value == null || Number.isNaN(value)) return "—";
  return (value / 1e8).toFixed(1);
}

function ratio(part, whole) {
  if (part == null || whole == null || whole <= 0) return null;
  return part / whole;
}

function pct(value) {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

function flowValue(field, period, windowName) {
  if (windowName === "annual") return data.annual[period]?.[field] ?? null;
  if (windowName === "quarter") return data.quarters[period]?.[field] ?? null;
  if (STOCKS.has(field)) return data.ytd[period]?.[field] ?? data.quarters[period]?.[field] ?? null;
  if (period.endsWith("1231")) return data.annual[period]?.[field] ?? null;
  const year = Number(period.slice(0, 4));
  const md = period.slice(4);
  const parts = [data.annual[`${year - 1}1231`]?.[field], data.ytd[period]?.[field], data.ytd[`${year - 1}${md}`]?.[field]];
  if (parts.some((part) => part == null)) return null;
  return parts[0] + parts[1] - parts[2];
}

function periodsFor(windowName) {
  const source = windowName === "annual" ? data.annual : windowName === "quarter" ? data.quarters : data.ytd;
  return Object.keys(source).filter((key) => key >= "20160331").sort();
}

function renderMetrics() {
  const period = document.querySelector("#period-select").value;
  const windowName = document.querySelector("#window-select").value;
  const query = document.querySelector("#metric-search").value.trim();
  const rows = METRICS.filter(([, label]) => !query || label.includes(query));
  const empty = document.querySelector("#search-empty");
  const list = document.querySelector("#metric-list");
  empty.hidden = rows.length > 0;
  list.innerHTML = rows.map(([field, label]) => `<p>${label}：${yi(flowValue(field, period, windowName))} 亿元</p>`).join("");
  const present = FLOW.map(([field, label]) => [label, flowValue(field, period, windowName)]).filter(([, value]) => value != null);
  const missing = FLOW.filter(([field]) => flowValue(field, period, windowName) == null).map(([, label]) => label);
  document.querySelector("#flow-list").innerHTML = present.map(([label, value]) => `<p>${label}：${yi(value)} 亿元</p>`).join("");
  document.querySelector("#flow-gap").textContent = missing.length ? `缺失：${missing.join("、")}` : "";
  const segment = data.segments[period];
  const innov = data.innovative?.[period];
  const innovLine = innov ? `<p>创新药销售收入：${yi(innov.value)} 亿元，年报第 ${innov.page} 页</p>` : "";
  document.querySelector("#segment-list").innerHTML = (segment
    ? segment.lines.map((line) => `<p>${line.name}：${yi(line.revenue)} 亿元，第 ${line.page} 页</p>`).join("")
    : "<p>这个报告期没有解析成功的产品分项。</p>") + innovLine;
  const revenue = flowValue("revenue", period, windowName);
  const rd = flowValue("rd", period, windowName);
  const selling = flowValue("selling", period, windowName);
  const gross = flowValue("gross_profit", period, windowName);
  document.querySelector("#pharma-list").innerHTML = [
    `<p>研发费用：${yi(rd)} 亿元，费用率 ${pct(ratio(rd, revenue))}</p>`,
    `<p>销售费用：${yi(selling)} 亿元，费用率 ${pct(ratio(selling, revenue))}</p>`,
    `<p>毛利率：${pct(ratio(gross, revenue))}</p>`,
  ].join("");
  const host = data.annual[period] || data.ytd[period] || {};
  document.querySelector("#cash-list").innerHTML = `<p>简化股东现金：${yi(flowValue("owner_cash", period, windowName))} 亿元</p><p>现金分红：${yi(host.dividend)} 亿元</p><p>货币资金：${yi(host.cash)} 亿元，不进入股权价值</p>`;
  if (chart) chart.destroy();
  const annualKeys = periodsFor("annual").filter((key) => key.endsWith("1231"));
  chart = new Chart(document.querySelector("#metric-chart"), {
    type: "line",
    data: {
      labels: annualKeys.map((key) => key.slice(0, 4)),
      datasets: [
        { label: "营业收入（亿元）", data: annualKeys.map((key) => data.annual[key].revenue / 1e8), borderColor: "#0b5f73" },
        { label: "研发费用（亿元）", data: annualKeys.map((key) => data.annual[key].rd == null ? null : data.annual[key].rd / 1e8), borderColor: "#b4532a" },
      ],
    },
    options: { responsive: true, spanGaps: false, plugins: { legend: { display: true } } },
  });
  if (pharmaChart) pharmaChart.destroy();
  pharmaChart = new Chart(document.querySelector("#pharma-chart"), {
    type: "line",
    data: {
      labels: annualKeys.map((key) => key.slice(0, 4)),
      datasets: [
        { label: "研发费用率", data: annualKeys.map((key) => ratio(data.annual[key].rd, data.annual[key].revenue)), borderColor: "#b4532a" },
        { label: "销售费用率", data: annualKeys.map((key) => ratio(data.annual[key].selling, data.annual[key].revenue)), borderColor: "#0b5f73" },
      ],
    },
    options: {
      responsive: true,
      spanGaps: false,
      plugins: { legend: { display: true } },
      scales: { y: { ticks: { callback: (value) => `${(value * 100).toFixed(0)}%` } } },
    },
  });
}

function renderValuation() {
  const c0 = data.latest.owner_cash;
  const shares = data.latest.shares;
  const g = Number(document.querySelector("#g-input").value);
  const gTerm = Number(document.querySelector("#gterm-input").value);
  const r = Number(document.querySelector("#r-input").value);
  const status = document.querySelector("#valuation-status");
  const perShare = document.querySelector("#per-share");
  perShare.textContent = "";
  if (document.querySelector("#g-input").value === "" || document.querySelector("#gterm-input").value === "" || document.querySelector("#r-input").value === "" || [g, gTerm, r].some((value) => Number.isNaN(value))) {
    status.textContent = "请输入数字";
    return;
  }
  if (!(r > gTerm)) {
    status.textContent = "折现率必须大于永续增长率";
    return;
  }
  if (!(c0 > 0) || !(shares > 0)) {
    status.textContent = "简化股东现金或股本不足，不能计算";
    return;
  }
  let explicit = 0;
  let yearCash = 0;
  for (let t = 1; t <= 10; t += 1) {
    yearCash = c0 * ((1 + g) ** t);
    explicit += yearCash / ((1 + r) ** t);
  }
  const equity = explicit + (yearCash * (1 + gTerm) / (r - gTerm)) / ((1 + r) ** 10);
  status.textContent = "这是假设下的每股价值。货币资金没有加进去，管线也没有单独估值。";
  perShare.textContent = `${(equity / shares).toFixed(2)} 元`;
}

function fillPeriods() {
  const windowName = document.querySelector("#window-select").value;
  const select = document.querySelector("#period-select");
  const current = select.value;
  const periods = periodsFor(windowName);
  select.innerHTML = periods.map((period) => `<option>${period}</option>`).join("");
  select.value = periods.includes(current) ? current : periods[periods.length - 1];
}

function exportCsv() {
  const period = document.querySelector("#period-select").value;
  const windowName = document.querySelector("#window-select").value;
  const lines = [["公司", data.company], ["代码", data.ticker], ["报告期", period], ["窗口", windowName]];
  METRICS.forEach(([field, label]) => lines.push([label, flowValue(field, period, windowName) ?? ""]));
  const blob = new Blob([lines.map((line) => line.join(",")).join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "hengrui.csv";
  link.click();
  URL.revokeObjectURL(url);
}

fetch("data.json").then((response) => response.json()).then((payload) => {
  data = payload;
  document.querySelector("#overview-title").textContent = payload.company;
  document.querySelector("#overview-meta").textContent = `${payload.ticker} · 基准日 ${payload.as_of} · 最新完整财年 ${payload.latest_period}`;
  const innov = payload.innovative?.[payload.latest_period];
  const innovText = innov
    ? `创新药销售收入 ${yi(innov.value)} 亿元，见年报第 ${innov.page} 页。`
    : "创新药销售收入尚未从年报句子中解析出来。";
  document.querySelector("#overview").innerHTML = `<p>营业收入 ${yi(payload.latest.revenue)} 亿元，归母净利润 ${yi(payload.latest.net_income_parent)} 亿元，经营现金流 ${yi(payload.latest.cfo)} 亿元，研发费用 ${yi(payload.latest.rd)} 亿元。</p><p>${innovText}</p>`;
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
document.querySelector("#metric-search").addEventListener("input", renderMetrics);
document.querySelector("#csv-button").addEventListener("click", exportCsv);
["g-input", "gterm-input", "r-input"].forEach((id) => {
  document.querySelector(`#${id}`).addEventListener("input", renderValuation);
});
