# 伊利股份 LLM Wiki Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `伊利/` 建立伊利股份（600887.SH）的独立研究库和本机研究台，数字只来自本库保存的 AKShare 快照、巨潮定期报告和带日期的不复权收盘价。

**Architecture:** 获取脚本把三表、分项、公告和行情写进 `02_原始资料/`，已有文件不覆盖。`extract_financials.py` 只读这些文件，产出 `extract.json`。命题、估值、Markdown 数字和研究台都只读 extract 与 `valuation.json`。叙述句必须带已入库原文的页码。

**Tech Stack:** Python 3 标准库、`akshare`、`pdftotext`（没有则用 `pypdf`）、本地 Chart.js / Lucide、`dashboard_server.py` 绑定 `127.0.0.1:8770`。

## Global Constraints

- 规格：`docs/superpowers/specs/2026-12-06-yili-llm-wiki-design.md`
- 公司：内蒙古伊利实业集团股份有限公司；`ticker: 600887.SH`；研究基准日 `2026-12-06`
- 不读取、不引用 `护城河50/05_知识库/03_公司库/伊利股份.md` 或其他公司库的页面、数字和结论
- 原始金额用人民币元；展示用亿元、一位小数、`ROUND_HALF_UP`；每股用元、两位小数
- 缺失保持 null，不用 0 代替；基数不是正数时不计算普通同比
- 简化股东现金 = 经营现金流 − 资本开支绝对值；不称为自由现金流；货币资金和有息负债不进入股权价值
- 现金分红只接受列名「分配股利、利润支付的现金」，或年报利润分配表 / 分红实施公告里的现金分红总额
- 不输出买入、卖出、仓位或脱离假设的目标价
- 不覆盖已有原始文件，除非该脚本显式传入 `--refresh`
- 不提交 git，除非用户在执行时明确要求

## 文件职责

| 文件 | 职责 |
|---|---|
| `伊利/scripts/common.py` | 数值清洗、勾稽、单季差分、同比、亿元格式、TTM |
| `伊利/scripts/fetch_financials.py` | 下载三表快照 |
| `伊利/scripts/fetch_segments.py` | 下载 `stock_zygc_em` |
| `伊利/scripts/fetch_reports.py` | 筛选并下载年报、半年报，抽文本 |
| `伊利/scripts/fetch_price.py` | 下载不复权日线并选出收盘价 |
| `伊利/scripts/extract_text.py` | 从年报文本读面值、现金分红、产品表、原文句子 |
| `伊利/scripts/extract_financials.py` | 写出 `02_原始资料/extract.json` |
| `伊利/scripts/propositions.py` | 三条命题的机械状态 |
| `伊利/scripts/valuation.py` | 三情景与反向估值，写出 `08_估值/valuation.json` |
| `伊利/scripts/render_wiki.py` | 用 extract 写数字页，并创建尚不存在的叙述骨架 |
| `伊利/scripts/build_dashboard.py` | 写出 `dashboard/data.json` |
| `伊利/scripts/dashboard_server.py` | 只监听 `127.0.0.1:8770` |
| `伊利/scripts/test_*.py` | 不访问网络的单元测试 |

`extract.json` 的形状：

```python
{
  "company": "内蒙古伊利实业集团股份有限公司",
  "ticker": "600887.SH",
  "as_of": "2026-12-06",
  "unit": "CNY",
  "par": {"value": 1.0, "page": 12, "source": "定期报告/....txt"} ,  # 或 None
  "price": {"date": "2026-12-04", "close": 0.0, "source": "AKShare/20261206/a_history.json"},  # 或 None
  "annual": {"20251231": period},
  "quarters": {"20250930": period},
  "ytd": {"20250930": period},
  "segments": {"20251231": {"lines": [{"name": "液体乳", "revenue": 0.0, "cost": None, "gross_margin": None, "page": 1, "source": "pdf"}], "denominator": "revenue", "shares_ok": True, "conflict": None}},
  "rejected": [{"period": "20101231", "gap": 0.0, "limit": 0.0}],
}
```

`period` 的数值字段用元，缺失为 `None`。另有 `displayed`（bool）、`identity`（`"pass"` / `"round"` / `"fail"`）、`identity_gap`、`columns`（字段到列名）、`dividend`、`dividend_source`、`owner_cash`、`debt_total`、`gross_profit_source`。

---

### Task 1: 公共计算与三表抽取

**Files:**
- Create: `伊利/scripts/common.py`
- Create: `伊利/scripts/extract_financials.py`
- Create: `伊利/scripts/test_extract.py`

**Interfaces:**
- Produces: `assess_identity(assets, liabilities, equity) -> tuple[str, float | None]`
- Produces: `owner_cash(cfo, capex) -> float | None`
- Produces: `resolve_gross(reported, revenue, cost) -> tuple[float | None, str | None]`
- Produces: `single_quarter(later, earlier) -> dict`
- Produces: `ttm_flow(ytd, annual, period, field) -> float | None`
- Produces: `build_extract(snapshots: dict, par: dict | None, dividends: dict, segments: dict, price: dict | None) -> dict`
- Consumes: 三张表的记录列表，每行含 `报告日` 和中文列名

- [ ] **Step 1: 写失败测试**

把下面的文件写成 `伊利/scripts/test_extract.py`。此时 `common.py` 尚不存在，运行应失败。

```python
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import extract_financials as ex


def bal(period, assets, liabilities, equity, **kw):
    row = {"报告日": period, "资产总计": assets, "负债合计": liabilities, "所有者权益合计": equity}
    row.update(kw)
    return row


class IdentityTest(unittest.TestCase):
    def test_pass_within_one_yuan(self):
        self.assertEqual(common.assess_identity(100, 40, 60)[0], "pass")

    def test_round_within_limit(self):
        assets, liabilities, equity = 100_000_000, 40_000_000, 59_995_000
        status, gap = common.assess_identity(assets, liabilities, equity)
        self.assertEqual(status, "round")
        self.assertAlmostEqual(gap, 5_000)

    def test_fail_above_limit(self):
        status, _ = common.assess_identity(100_000_000, 10_000_000, 10_000_000)
        self.assertEqual(status, "fail")


class TransformTest(unittest.TestCase):
    def test_missing_is_not_zero(self):
        self.assertIsNone(common.to_float(None))
        self.assertIsNone(common.to_float("--"))
        self.assertIsNone(common.to_float(""))
        self.assertEqual(common.to_float(0), 0.0)

    def test_owner_cash_null_when_capex_missing(self):
        self.assertIsNone(common.owner_cash(10, None))
        self.assertEqual(common.owner_cash(10, -3), 7)

    def test_gross_keeps_reported_when_diff_exceeds_one_million(self):
        value, source = common.resolve_gross(5_000_000, 10_000_000, 3_000_000)
        self.assertEqual(value, 5_000_000)
        self.assertEqual(source, "reported_diff")

    def test_gross_calculated_when_reported_missing(self):
        value, source = common.resolve_gross(None, 10, 4)
        self.assertEqual(value, 6)
        self.assertEqual(source, "calculated")

    def test_yoy_blank_when_base_not_positive(self):
        self.assertIsNone(common.yoy(10, 0))
        self.assertIsNone(common.yoy(10, -1))
        self.assertAlmostEqual(common.yoy(110, 100), 0.1)

    def test_yi_half_up(self):
        self.assertEqual(common.yuan_to_yi(123455000000), "1234.6")
        self.assertIsNone(common.yuan_to_yi(None))

    def test_quarter_diff_and_balance_not_differenced(self):
        later = {"revenue": 10, "assets": 100}
        earlier = {"revenue": 4, "assets": 80}
        quarter = common.single_quarter(later, earlier)
        self.assertEqual(quarter["revenue"], 6)
        self.assertEqual(quarter["assets"], 100)

    def test_quarter_null_when_either_side_missing(self):
        self.assertIsNone(common.single_quarter({"revenue": 10}, {"revenue": None})["revenue"])

    def test_ttm_uses_prior_annual_plus_ytd_minus_prior_ytd(self):
        ytd = {"20250930": {"revenue": 80}, "20240930": {"revenue": 70}}
        annual = {"20241231": {"revenue": 100}}
        self.assertEqual(common.ttm_flow(ytd, annual, "20250930", "revenue"), 110)
        self.assertEqual(common.ttm_flow(ytd, annual, "20241231", "revenue"), 100)

    def test_debt_total_null_when_any_component_missing(self):
        period = {"st_debt": 1, "lt_debt": 2, "bonds": None, "current_noncurrent": 0, "lease": 0}
        self.assertIsNone(common.debt_total(period))
        period["bonds"] = 0
        self.assertEqual(common.debt_total(period), 3)


class BuildTest(unittest.TestCase):
    def test_q4_sums_to_annual_and_failed_period_is_rejected(self):
        income = [
            {"报告日": "20250331", "营业收入": 10, "营业成本": 6},
            {"报告日": "20250630", "营业收入": 30, "营业成本": 16},
            {"报告日": "20250930", "营业收入": 60, "营业成本": 31},
            {"报告日": "20251231", "营业收入": 100, "营业成本": 50},
            {"报告日": "20241231", "营业收入": 90, "营业成本": 40},
        ]
        balance = [
            bal("20250331", 200, 80, 120),
            bal("20250630", 210, 80, 130),
            bal("20250930", 220, 90, 130),
            bal("20251231", 230, 90, 140, **{"实收资本(或股本)": 1000}),
            bal("20241231", 200, 80, 120, **{"实收资本(或股本)": 1000}),
            bal("20101231", 100_000_000, 10_000_000, 10_000_000),
        ]
        cash = [
            {"报告日": "20251231", "经营活动产生的现金流量净额": 40, "购建固定资产、无形资产和其他长期资产支付的现金": -15},
            {"报告日": "20241231", "经营活动产生的现金流量净额": 30, "购建固定资产、无形资产和其他长期资产支付的现金": 10},
        ]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par={"value": 1.0, "page": 1, "source": "note"},
            dividends={"20251231": {"value": 5, "source": "分配股利、利润支付的现金"}},
            segments={},
            price=None,
        )
        annual = extract["annual"]["20251231"]
        self.assertTrue(annual["displayed"])
        self.assertEqual(annual["revenue"], 100)
        self.assertEqual(annual["owner_cash"], 25)
        self.assertEqual(annual["shares"], 1000)
        self.assertEqual(annual["dividend"], 5)
        q4 = extract["quarters"]["20251231"]["revenue"]
        q1 = extract["quarters"]["20250331"]["revenue"]
        q2 = extract["quarters"]["20250630"]["revenue"]
        q3 = extract["quarters"]["20250930"]["revenue"]
        self.assertEqual(q1 + q2 + q3 + q4, 100)
        self.assertEqual(extract["quarters"]["20251231"]["assets"], 230)
        self.assertEqual(extract["rejected"][0]["period"], "20101231")
        self.assertNotIn("20101231", extract["annual"])

    def test_mixed_dividend_line_is_ignored(self):
        income = [{"报告日": "20251231", "营业收入": 10, "营业成本": 4}]
        balance = [bal("20251231", 20, 5, 15)]
        cash = [{"报告日": "20251231", "经营活动产生的现金流量净额": 8,
                 "购建固定资产、无形资产和其他长期资产支付的现金": 1,
                 "分配股利、利润或偿付利息所支付的现金": 99}]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par={"value": 1.0, "page": 1, "source": "note"},
            dividends={},
            segments={},
            price=None,
        )
        self.assertIsNone(extract["annual"]["20251231"]["dividend"])

    def test_capex_missing_makes_owner_cash_null(self):
        income = [{"报告日": "20251231", "营业收入": 10}]
        balance = [bal("20251231", 20, 5, 15)]
        cash = [{"报告日": "20251231", "经营活动产生的现金流量净额": 8}]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par=None, dividends={}, segments={}, price=None,
        )
        self.assertIsNone(extract["annual"]["20251231"]["owner_cash"])
        self.assertIsNone(extract["annual"]["20251231"]["shares"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 伊利/scripts/test_extract.py`

Expected: FAIL，`ModuleNotFoundError` 或 `ImportError`，提示没有 `common`。

- [ ] **Step 3: 实现 `common.py` 与 `extract_financials.py`**

`伊利/scripts/common.py`：

```python
from decimal import Decimal, ROUND_HALF_UP

FLOW_FIELDS = [
    "revenue", "cost", "gross_profit", "tax_surcharge", "selling", "admin", "rd",
    "finance", "operating_income", "pretax", "tax", "net_income", "net_income_parent",
    "cfo", "capex", "dividend",
]
STOCK_FIELDS = [
    "cash", "assets", "liabilities", "equity", "equity_parent", "shares",
    "st_debt", "lt_debt", "bonds", "current_noncurrent", "lease",
]
DEBT_FIELDS = ["st_debt", "lt_debt", "bonds", "current_noncurrent", "lease"]
FIELD_COLUMNS = {
    "revenue": ["营业收入", "营业总收入"],
    "cost": ["营业成本"],
    "gross_profit": ["毛利"],
    "tax_surcharge": ["税金及附加"],
    "selling": ["销售费用"],
    "admin": ["管理费用"],
    "rd": ["研发费用"],
    "finance": ["财务费用"],
    "operating_income": ["营业利润"],
    "pretax": ["利润总额"],
    "tax": ["所得税费用"],
    "net_income": ["净利润"],
    "net_income_parent": ["归属于母公司所有者的净利润"],
    "eps_basic": ["基本每股收益"],
    "eps_diluted": ["稀释每股收益"],
    "cfo": ["经营活动产生的现金流量净额"],
    "capex": ["购建固定资产、无形资产和其他长期资产支付的现金"],
    "cash": ["货币资金"],
    "assets": ["资产总计", "资产合计"],
    "liabilities": ["负债合计"],
    "equity": ["所有者权益合计", "股东权益合计"],
    "equity_parent": ["归属于母公司所有者权益合计"],
    "shares": ["实收资本(或股本)", "实收资本（或股本）"],
    "st_debt": ["短期借款"],
    "lt_debt": ["长期借款"],
    "bonds": ["应付债券"],
    "current_noncurrent": ["一年内到期的非流动负债"],
    "lease": ["租赁负债"],
    "dividend": ["分配股利、利润支付的现金"],
}
AS_OF = "20261206"
VALID_MD = {"0331", "0630", "0930", "1231"}


def to_float(value):
    if value is None or value == "" or value == "--":
        return None
    if isinstance(value, float) and value != value:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def norm_period(value):
    if value is None:
        return None
    text = str(value).replace("-", "")[:8]
    if len(text) != 8 or not text.isdigit() or text[4:] not in VALID_MD:
        return None
    if text > AS_OF:
        return None
    return text


def assess_identity(assets, liabilities, equity):
    if assets is None or liabilities is None or equity is None:
        return "fail", None
    gap = abs(assets - liabilities - equity)
    if gap <= 1:
        return "pass", gap
    limit = max(10_000, assets * 0.0001)
    if gap <= limit:
        return "round", gap
    return "fail", gap


def owner_cash(cfo, capex):
    if cfo is None or capex is None:
        return None
    return cfo - abs(capex)


def resolve_gross(reported, revenue, cost):
    if reported is not None and revenue is not None and cost is not None:
        if abs(reported - (revenue - cost)) > 1_000_000:
            return reported, "reported_diff"
        return reported, "reported"
    if reported is not None:
        return reported, "reported"
    if revenue is not None and cost is not None:
        return revenue - cost, "calculated"
    return None, None


def yoy(current, base):
    if current is None or base is None or base <= 0:
        return None
    return current / base - 1


def yuan_to_yi(yuan):
    if yuan is None:
        return None
    quant = (Decimal(str(yuan)) / Decimal("100000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return format(quant, "f")


def yuan_per_share(value):
    if value is None:
        return None
    quant = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(quant, "f")


def debt_total(period):
    values = [period.get(field) for field in DEBT_FIELDS]
    if any(value is None for value in values):
        return None
    return sum(values)


def single_quarter(later, earlier):
    out = {}
    for field in FLOW_FIELDS:
        left, right = later.get(field), earlier.get(field)
        out[field] = None if left is None or right is None else left - right
    for field in STOCK_FIELDS:
        out[field] = later.get(field)
    return out


def ttm_flow(ytd, annual, period, field):
    if period.endswith("1231"):
        return annual.get(period, {}).get(field)
    year, md = int(period[:4]), period[4:]
    parts = [
        annual.get(f"{year - 1}1231", {}).get(field),
        ytd.get(period, {}).get(field),
        ytd.get(f"{year - 1}{md}", {}).get(field),
    ]
    if any(part is None for part in parts):
        return None
    return parts[0] + parts[1] - parts[2]
```

`伊利/scripts/extract_financials.py` 的纯函数 `build_extract` 按下面的规则组装。命令行入口在 Task 3 有了真实快照后再写文件；本任务先让 `build_extract` 可被测试调用。

```python
import json
from pathlib import Path
import common

UNIT_SCALE = {"元": 1, "万元": 10_000, "亿元": 100_000_000}


def pick(row, names, scale):
    for name in names:
        if name in row and common.to_float(row.get(name)) is not None:
            return name, common.to_float(row.get(name)) * scale
        if name in row and row.get(name) in (None, "", "--"):
            return name, None
    return None, None


def index_rows(records, scale):
    out = {}
    for row in records:
        period = common.norm_period(row.get("报告日"))
        if period is None:
            continue
        values, columns = {}, {}
        for field, names in common.FIELD_COLUMNS.items():
            column, value = pick(row, names, scale)
            if field == "capex" and value is not None:
                value = abs(value)
            values[field] = value
            if column:
                columns[field] = column
        gross, gross_source = common.resolve_gross(values.get("gross_profit"), values.get("revenue"), values.get("cost"))
        values["gross_profit"] = gross
        values["gross_profit_source"] = gross_source
        values["owner_cash"] = common.owner_cash(values.get("cfo"), values.get("capex"))
        values["columns"] = columns
        values["period"] = period
        out[period] = values
    return out


def apply_identity(balance_index):
    accepted, rejected = {}, []
    for period, row in balance_index.items():
        status, gap = common.assess_identity(row.get("assets"), row.get("liabilities"), row.get("equity"))
        row["identity"] = status
        row["identity_gap"] = gap
        row["displayed"] = status != "fail"
        if status == "fail":
            limit = None if row.get("assets") is None else max(10_000, row["assets"] * 0.0001)
            rejected.append({"period": period, "gap": gap, "limit": limit})
        else:
            accepted[period] = row
    return accepted, rejected


def merge_period(period, income, cash, balance, dividends, par_ok):
    base = {field: None for field in list(common.FIELD_COLUMNS) + ["owner_cash", "gross_profit_source"]}
    columns = {}
    for source in (income, cash, balance):
        if not source:
            continue
        for field, value in source.items():
            if field in common.FIELD_COLUMNS and value is not None:
                base[field] = value
            if field == "columns":
                columns.update(value)
        if source.get("gross_profit_source"):
            base["gross_profit_source"] = source.get("gross_profit_source")
    base["period"] = period
    base["columns"] = columns
    base["identity"] = balance.get("identity") if balance else "fail"
    base["identity_gap"] = balance.get("identity_gap") if balance else None
    base["displayed"] = bool(balance and balance.get("displayed"))
    base["owner_cash"] = common.owner_cash(base.get("cfo"), base.get("capex"))
    base["debt_total"] = common.debt_total(base)
    dividend = dividends.get(period)
    if base.get("dividend") is None and dividend:
        base["dividend"] = dividend["value"]
        base["dividend_source"] = dividend["source"]
    elif base.get("dividend") is not None:
        base["dividend_source"] = base["columns"].get("dividend")
    else:
        base["dividend_source"] = None
    if not par_ok:
        base["shares"] = None
    return base


def build_extract(snapshots, par, dividends, segments, price):
    scale = UNIT_SCALE.get(snapshots.get("unit"))
    if scale is None:
        raise ValueError("unit")
    par_ok = bool(par and par.get("value") == 1.0)
    income = index_rows(snapshots["income"], scale)
    cash = index_rows(snapshots["cashflow"], scale)
    balance, rejected = apply_identity(index_rows(snapshots["balance"], scale))
    periods = set(income) | set(cash) | set(balance)
    ytd = {}
    for period in periods:
        if period not in balance:
            continue
        ytd[period] = merge_period(period, income.get(period), cash.get(period), balance.get(period), dividends, par_ok)
    annual = {period: row for period, row in ytd.items() if period.endswith("1231")}
    quarters = {}
    for period, row in ytd.items():
        if period.endswith("0331"):
            quarter = dict(row)
            quarters[period] = quarter
            continue
        year, md = period[:4], period[4:]
        previous_md = {"0630": "0331", "0930": "0630", "1231": "0930"}[md]
        previous = ytd.get(year + previous_md)
        if previous is None:
            continue
        flowed = common.single_quarter(row, previous)
        quarter = dict(row)
        for field in common.FLOW_FIELDS:
            quarter[field] = flowed[field]
        quarter["owner_cash"] = common.owner_cash(quarter.get("cfo"), quarter.get("capex"))
        quarter["gross_profit"], quarter["gross_profit_source"] = common.resolve_gross(
            None, quarter.get("revenue"), quarter.get("cost")
        )
        quarters[period] = quarter
    shares = None
    latest = max(annual) if annual else None
    if latest and par_ok:
        shares = annual[latest].get("shares")
    return {
        "company": "内蒙古伊利实业集团股份有限公司",
        "ticker": "600887.SH",
        "as_of": "2026-12-06",
        "unit": "CNY",
        "par": par if par_ok else None,
        "price": price,
        "annual": annual,
        "quarters": quarters,
        "ytd": ytd,
        "segments": segments,
        "rejected": rejected,
        "shares_latest": shares,
    }
```

单位不是「元 / 万元 / 亿元」时，`build_extract` 抛 `ValueError`。调用方把整表标为未展示，并在质量检查写明单位无法识别。事实底账对 `identity == "round"` 的报告期写出勾稽差，对 `gross_profit_source == "reported_diff"` 的报告期写出毛利与收入减成本的差额。

- [ ] **Step 4: 运行测试**

Run: `python3 伊利/scripts/test_extract.py`

Expected: `OK`。若 Q4 毛利用差分后的收入减成本覆盖了年报毛利，年度记录仍保留报表毛利；只有单季在报表没有毛利时标记 `calculated`。

- [ ] **Step 5: 不提交**

列出本任务新建的文件。不执行 `git commit`。

---

### Task 2: 下载三表、分项、定期报告和行情

**Files:**
- Create: `伊利/scripts/fetch_financials.py`
- Create: `伊利/scripts/fetch_segments.py`
- Create: `伊利/scripts/fetch_reports.py`
- Create: `伊利/scripts/fetch_price.py`
- Create: `伊利/scripts/test_fetch.py`
- Create: `伊利/02_原始资料/AKShare/20261206/`
- Create: `伊利/02_原始资料/定期报告/`

**Interfaces:**
- Consumes: AkShare `stock_financial_report_sina(stock='sh600887')`、`stock_zygc_em`、`stock_zh_a_disclosure_report_cninfo(symbol='600887')`、`stock_zh_a_hist(symbol='600887', adjust='')`
- Produces: `select_filings(rows) -> list[dict]`、`select_close(rows, cutoff='2026-12-04') -> dict | None`
- Produces: 原始 JSON。成功文件已存在且没有 `--refresh` 时不覆盖

- [ ] **Step 1: 写筛选测试**

`伊利/scripts/test_fetch.py`：

```python
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_reports
import fetch_price


class FilingFilterTest(unittest.TestCase):
    def test_drops_abstract_english_and_cancelled(self):
        rows = [
            {"title": "2024年年度报告", "date": "2025-04-20", "url": "a"},
            {"title": "2024年年度报告摘要", "date": "2025-04-20", "url": "b"},
            {"title": "2024年年度报告（英文版）", "date": "2025-04-21", "url": "c"},
            {"title": "关于取消2024年年度报告说明会的公告", "date": "2025-04-22", "url": "d"},
            {"title": "2024年半年度报告", "date": "2024-08-30", "url": "e"},
        ]
        picked = fetch_reports.select_filings(rows)
        self.assertEqual([row["url"] for row in picked], ["a", "e"])

    def test_keeps_later_revision(self):
        rows = [
            {"title": "2023年年度报告", "date": "2024-04-20", "url": "old"},
            {"title": "2023年年度报告（更正后）", "date": "2024-04-28", "url": "new"},
        ]
        picked = fetch_reports.select_filings(rows)
        self.assertEqual(picked[0]["url"], "new")


class PriceTest(unittest.TestCase):
    def test_last_close_on_or_before_cutoff(self):
        rows = [
            {"日期": "2026-12-03", "收盘": 10},
            {"日期": "2026-12-04", "收盘": 11},
            {"日期": "2026-12-05", "收盘": 12},
        ]
        chosen = fetch_price.select_close(rows, "2026-12-04")
        self.assertEqual(chosen, {"date": "2026-12-04", "close": 11.0})

    def test_missing_price_is_none(self):
        self.assertIsNone(fetch_price.select_close([], "2026-12-04"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 伊利/scripts/test_fetch.py`

Expected: FAIL，无法导入 `fetch_reports`。

- [ ] **Step 3: 实现筛选与下载**

`select_filings` 的规则：

```python
def kind_of(title):
    if any(word in title for word in ("摘要", "英文", "取消")):
        return None
    if "半年度报告" in title:
        return "interim"
    if "年度报告" in title:
        return "annual"
    return None


def select_filings(rows):
    import re
    grouped = {}
    for row in rows:
        kind = kind_of(row["title"])
        match = re.search(r"(20\d{2})", row["title"]) if kind else None
        if match is None:
            continue
        key = (kind, match.group(1))
        current = grouped.get(key)
        if current is None or row["date"] > current["date"]:
            grouped[key] = row
    return list(grouped.values())
```

`select_close`：

```python
def select_close(rows, cutoff):
    best = None
    for row in rows:
        date = str(row.get("日期", ""))[:10]
        close = row.get("收盘")
        if not date or date > cutoff or close is None:
            continue
        if best is None or date > best["date"]:
            best = {"date": date, "close": float(close)}
    return best
```

下载脚本各自保存 `{retrieved_at, akshare_version, function, records}`。`fetch_financials.py` 写 `sina_income.json`、`sina_balance.json`、`sina_cashflow.json`。文件已存在且 argv 没有 `--refresh` 时跳过。异常写同名 `.error.json`，不删除已有成功文件。

`fetch_segments.py` 先调用 `ak.stock_zygc_em(symbol="SH600887")`，异常后再试 `symbol="600887"`。成功写 `ak_segments.json` 并记录实际 symbol。两次都失败写 `ak_segments.error.json`。

`fetch_reports.py` 日期 `20160101` 到 `20261206`。先用关键词「年度报告」「半年度报告」。两组都空时，去掉关键词再取列表。PDF 用返回行里的链接下载到 `02_原始资料/定期报告/`。同路径已存在则跳过。`reports.json` 记录标题、公告日期、页数、SHA256、本地路径。文本优先 `pdftotext -layout`；命令不存在时用 `pypdf` 逐页写文本，页与页之间用 `\f`。两种都失败则写空 txt，并在 `reports.json` 记 `text: false`。

`fetch_price.py` 请求 `stock_zh_a_hist(symbol="600887", start_date="20261101", end_date="20261205", adjust="")`，保存 `a_history.json`，并把 `select_close` 的结果写进同一文件的 `selected` 字段。

- [ ] **Step 4: 运行筛选测试和真实下载**

Run: `python3 伊利/scripts/test_fetch.py`

Expected: `OK`。

然后在仓库根目录运行四个 fetch 脚本。预期：三表 JSON 的 `records` 非空；行情 `selected.date` 不晚于 `2026-12-04`；定期报告目录里有 PDF 和 txt。任一脚本失败时保留 `.error.json`，不编造记录。

- [ ] **Step 5: 不提交**

不执行 `git commit`。

---

### Task 3: 原文抽取、命题和估值

**Files:**
- Create: `伊利/scripts/extract_text.py`
- Create: `伊利/scripts/propositions.py`
- Create: `伊利/scripts/valuation.py`
- Create: `伊利/scripts/test_propositions.py`
- Create: `伊利/scripts/test_valuation.py`
- Create: `伊利/02_原始资料/extract.json`
- Create: `伊利/08_估值/valuation.json`

**Interfaces:**
- Consumes: `build_extract(...)`、年报分页文本、`price.selected`
- Produces: `find_par(pages) -> dict | None`、`find_dividend(pages) -> dict | None`、`find_segments(pages) -> list[dict]`
- Produces: `proposition_status(extract) -> dict`，键为 `prop1`、`prop2`、`prop3`，每项含 `status`、`line`、`evidence`
- Produces: `value_equity(c0, g, g_term, r, shares) -> dict`，返回 `explicit_pv`、`terminal_pv`、`equity_value`、`per_share`，参数里没有现金
- Produces: `solve_growth(c0, g_term, r, shares, market_cap) -> dict`
- Produces: `build_valuation(extract) -> dict`

- [ ] **Step 1: 写命题、估值和原文测试**

`伊利/scripts/test_propositions.py`：

```python
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import propositions as prop


def annual_row(revenue, owner_cash=None, dividend=None):
    return {"displayed": True, "revenue": revenue, "owner_cash": owner_cash, "dividend": dividend}


class PropositionTest(unittest.TestCase):
    def test_uses_liquid_milk_when_present(self):
        segments = {"20251231": {"lines": [
            {"name": "液体乳", "revenue": 80},
            {"name": "奶粉及奶制品", "revenue": 10},
            {"name": "冷饮产品", "revenue": 5},
        ], "shares_ok": True}, "20241231": {"lines": [
            {"name": "液体乳", "revenue": 70},
            {"name": "奶粉及奶制品", "revenue": 10},
            {"name": "冷饮产品", "revenue": 5},
        ], "shares_ok": True}, "20201231": {"lines": [
            {"name": "液体乳", "revenue": 60},
            {"name": "奶粉及奶制品", "revenue": 20},
            {"name": "冷饮产品", "revenue": 10},
        ], "shares_ok": True}}
        annual = {key: annual_row(100) for key in segments}
        status = prop.proposition_status({"annual": annual, "segments": segments})
        self.assertEqual(status["prop1"]["line"], "液体乳")
        self.assertEqual(status["prop1"]["status"], "部分验证")
        self.assertIn(status["prop1"]["status"], {"待验证", "部分验证", "已证伪"})

    def test_largest_line_when_liquid_milk_missing(self):
        lines = [{"name": "纯牛奶", "revenue": 30}, {"name": "酸奶", "revenue": 70}]
        self.assertEqual(prop.choose_lines(lines), ("酸奶", ["纯牛奶"]))

    def test_secondary_pair_rules(self):
        both = [{"name": "液体乳", "revenue": 50}, {"name": "奶粉及奶制品", "revenue": 20}, {"name": "冷饮产品", "revenue": 10}]
        one = [{"name": "液体乳", "revenue": 50}, {"name": "奶粉及奶制品", "revenue": 20}]
        neither = [{"name": "液体乳", "revenue": 50}, {"name": "酸奶", "revenue": 20}, {"name": "奶酪", "revenue": 10}]
        self.assertEqual(prop.choose_lines(both)[1], ["奶粉及奶制品", "冷饮产品"])
        self.assertEqual(prop.choose_lines(one)[1], ["奶粉及奶制品"])
        self.assertEqual(prop.choose_lines(neither)[1], ["酸奶", "奶酪"])

    def test_prop3_pending_when_dividend_missing(self):
        annual = {"20251231": annual_row(10, owner_cash=5, dividend=None), "20241231": annual_row(10, owner_cash=4, dividend=1)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "待验证")

    def test_prop3_falsified_after_two_negative_years(self):
        annual = {"20251231": annual_row(10, owner_cash=-1, dividend=2), "20241231": annual_row(10, owner_cash=-2, dividend=2), "20231231": annual_row(10, owner_cash=3, dividend=2)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "已证伪")

    def test_prop3_partial_when_cash_and_dividend_positive(self):
        annual = {"20251231": annual_row(10, owner_cash=5, dividend=2), "20241231": annual_row(10, owner_cash=4, dividend=2)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "部分验证")


if __name__ == "__main__":
    unittest.main()
```

`test_valuation.py`：

```python
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import valuation as val


class ValuationTest(unittest.TestCase):
    def test_terminal_discounted_once(self):
        result = val.value_equity(100, 0, 0.02, 0.09, 10)
        terminal = 100 * 1.02 / 0.07
        self.assertAlmostEqual(result["terminal_pv"], terminal / (1.09 ** 10))
        explicit = sum(100 / (1.09 ** t) for t in range(1, 11))
        self.assertAlmostEqual(result["explicit_pv"], explicit)
        self.assertAlmostEqual(result["equity_value"], explicit + result["terminal_pv"])
        self.assertNotIn("cash", result)

    def test_rejects_rate_not_above_terminal_growth(self):
        result = val.value_equity(100, 0.02, 0.09, 0.09, 10)
        self.assertIsNone(result["equity_value"])

    def test_null_when_c0_not_positive(self):
        self.assertIsNone(val.value_equity(0, 0.02, 0.025, 0.09, 10)["per_share"])
        self.assertIsNone(val.value_equity(-1, 0.02, 0.025, 0.09, 10)["per_share"])

    def test_reverse_round_trip(self):
        shares = 1_000_000_000
        target = val.value_equity(1_000_000_000, 0.04, 0.025, 0.09, shares)
        solved = val.solve_growth(1_000_000_000, 0.025, 0.09, shares, target["equity_value"])
        self.assertAlmostEqual(solved["g"], 0.04, places=3)
        back = val.value_equity(1_000_000_000, solved["g"], 0.025, 0.09, shares)
        self.assertLess(abs(back["equity_value"] - target["equity_value"]) / target["equity_value"], 0.001)

    def test_reverse_unknown_without_price(self):
        solved = val.solve_growth(100, 0.025, 0.09, 10, None)
        self.assertEqual(solved["status"], "未知")
        self.assertIsNone(solved["g"])

    def test_cagr_does_not_substitute_missing_year(self):
        annual = {
            "20251231": {"owner_cash": 200, "displayed": True},
            "20211231": {"owner_cash": None, "displayed": True},
        }
        self.assertIsNone(val.cagr5(annual, "20251231"))


if __name__ == "__main__":
    unittest.main()
```

`test_extract.py` 再加原文夹具：文本含「分配股利、利润或偿付利息所支付的现金 99」时 `find_dividend` 返回 `None`；含「现金分红总额 123456789元」时返回该金额和页码；含「每股面值1元」时 `find_par` 返回 `1.0` 和页码。

- [ ] **Step 2: 运行新测试，确认失败**

Run: `python3 伊利/scripts/test_valuation.py`

Expected: FAIL，没有 `valuation` 模块。

- [ ] **Step 3: 实现原文、命题和估值**

`value_equity`：

```python
def value_equity(c0, g, g_term, r, shares):
    empty = {"explicit_pv": None, "terminal_pv": None, "equity_value": None, "per_share": None}
    if c0 is None or c0 <= 0 or g is None or g_term is None or r is None or r <= g_term:
        return empty
    explicit = 0.0
    year_cash = None
    for t in range(1, 11):
        year_cash = c0 * ((1 + g) ** t)
        explicit += year_cash / ((1 + r) ** t)
    terminal = year_cash * (1 + g_term) / (r - g_term)
    terminal_pv = terminal / ((1 + r) ** 10)
    equity = explicit + terminal_pv
    per_share = None if shares is None or shares <= 0 else equity / shares
    return {"explicit_pv": explicit, "terminal_pv": terminal_pv, "equity_value": equity, "per_share": per_share}
```

```python
def clamp(x, lo, hi):
    return min(max(x, lo), hi)


def cagr5(annual, latest):
    prior = f"{int(latest[:4]) - 4}{latest[4:]}"
    current, previous = annual.get(latest) or {}, annual.get(prior) or {}
    c0, c1 = current.get("owner_cash"), previous.get("owner_cash")
    if not current.get("displayed") or not previous.get("displayed"):
        return None
    if c0 is None or c1 is None or c0 <= 0 or c1 <= 0:
        return None
    return (c0 / c1) ** 0.25 - 1


def solve_growth(c0, g_term, r, shares, market_cap):
    if c0 is None or c0 <= 0 or shares is None or shares <= 0 or market_cap is None or r is None or g_term is None or r <= g_term:
        return {"g": None, "status": "未知"}
    lo, hi = -0.20, 0.25
    low_value = value_equity(c0, lo, g_term, r, shares)["equity_value"]
    high_value = value_equity(c0, hi, g_term, r, shares)["equity_value"]
    if low_value is None or high_value is None or market_cap < low_value or market_cap > high_value:
        return {"g": None, "status": "区间内无解"}
    for _ in range(60):
        mid = (lo + hi) / 2
        equity = value_equity(c0, mid, g_term, r, shares)["equity_value"]
        if equity < market_cap:
            lo = mid
        else:
            hi = mid
    return {"g": (lo + hi) / 2, "status": "ok"}
```

预设：

- 悲观：`g = clamp(cagr5 - 0.02, -0.05, 0.04)`，`g_term = 0.015`，`r = 0.10`，`pe = 12`
- 基准：`g = clamp(cagr5, 0, 0.08)`，`g_term = 0.025`，`r = 0.09`，`pe = 18`
- 乐观：`g = clamp(cagr5 + 0.02, 0.02, 0.12)`，`g_term = 0.030`，`r = 0.08`，`pe = 24`

`cagr5` 为 `None` 时，三个情景的 `g`、`equity_value`、`per_share` 都是 `None`。基本每股收益为正时，`pe_value = eps_basic * pe`，否则 `pe_value` 为 `None`。

市值 = 收盘价 × `shares_latest`。

`propositions.py`：

```python
import common

NAMED = ("奶粉及奶制品", "冷饮产品")


def choose_lines(lines):
    named = [line for line in lines if line.get("revenue") is not None]
    names = [line["name"] for line in named]
    if "液体乳" in names:
        primary = "液体乳"
    elif named:
        primary = max(named, key=lambda line: line["revenue"])["name"]
    else:
        return None, []
    if all(name in names for name in NAMED):
        secondary = list(NAMED)
    elif any(name in names for name in NAMED):
        secondary = [name for name in NAMED if name in names]
    else:
        secondary = [name for name in names if name != primary]
    return primary, secondary


def line_revenue(segments, period, name):
    for line in (segments.get(period) or {}).get("lines") or []:
        if line.get("name") == name:
            return line.get("revenue")
    return None


def proposition_status(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed")}
    segments = extract.get("segments") or {}
    latest = max(annual) if annual else None
    result = {
        "prop1": {"status": "待验证", "line": None, "evidence": []},
        "prop2": {"status": "待验证", "line": [], "evidence": []},
        "prop3": {"status": "待验证", "line": "owner_cash", "evidence": []},
    }
    if latest is None:
        return result
    year = int(latest[:4])

    def key(offset):
        return f"{year - offset}1231"

    primary, secondary = choose_lines((segments.get(latest) or {}).get("lines") or [])
    result["prop1"]["line"] = primary
    result["prop2"]["line"] = secondary
    if primary:
        now, prev, prev2, back = (line_revenue(segments, key(n), primary) for n in (0, 1, 2, 5))
        if None not in (now, prev, prev2) and now < prev and prev < prev2:
            result["prop1"]["status"] = "已证伪"
        elif None not in (now, prev, back) and common.yoy(now, prev) is not None and common.yoy(now, prev) > 0 and now > back:
            result["prop1"]["status"] = "部分验证"

    def secondary_sum(period):
        total = 0.0
        if not secondary:
            return None
        for name in secondary:
            value = line_revenue(segments, period, name)
            if value is None:
                return None
            total += value
        return total

    def share(period, total):
        revenue = annual.get(period, {}).get("revenue")
        if not (segments.get(period) or {}).get("shares_ok") or total is None or revenue is None or revenue <= 0:
            return None
        return total / revenue

    if secondary:
        totals = [secondary_sum(key(n)) for n in (0, 1, 2, 5)]
        shares = [share(key(n), total) for n, total in zip((0, 1, 2, 5), totals)]
        combined_yoy = common.yoy(totals[0], totals[1])
        if (None not in shares[:3] and shares[0] < shares[1] and shares[1] < shares[2]) or (combined_yoy is not None and combined_yoy < 0):
            result["prop2"]["status"] = "已证伪"
        elif None not in (shares[0], shares[3]) and shares[0] > shares[3] and combined_yoy is not None and combined_yoy > 0:
            result["prop2"]["status"] = "部分验证"
    cash_now = annual.get(latest, {}).get("owner_cash")
    cash_prev = annual.get(key(1), {}).get("owner_cash")
    dividend = annual.get(latest, {}).get("dividend")
    if cash_now is not None and cash_prev is not None and cash_now < 0 and cash_prev < 0:
        result["prop3"]["status"] = "已证伪"
    elif cash_now is not None and dividend is not None and cash_now > 0 and dividend > 0:
        result["prop3"]["status"] = "部分验证"
    return result
```

`extract_text.py`：

```python
import re


def find_par(pages):
    for index, page in enumerate(pages, start=1):
        if re.search(r"每股面值\s*1(?:\.0+)?\s*元", page):
            return {"value": 1.0, "page": index, "source": "par"}
    return None


def find_dividend(pages):
    for index, page in enumerate(pages, start=1):
        if "偿付利息" in page and "现金分红总额" not in page:
            continue
        match = re.search(r"现金分红总额\s*([0-9,]+(?:\.[0-9]+)?)\s*元", page)
        if match:
            return {"value": float(match.group(1).replace(",", "")), "page": index, "source": "现金分红总额"}
    return None
```

把这两条断言加进 `test_extract.py`：`find_dividend(["分配股利、利润或偿付利息所支付的现金 99"])` 为 `None`；`find_dividend(["现金分红总额 123,456,789元"])["value"]` 为 `123456789`；`find_par(["每股面值1元"])` 的 `value` 为 `1.0`、`page` 为 `1`。

产品表只在同一页同时出现产品名称和可解析的收入时记录，并保存页码。解析不了的年份留空。PDF 收入与 `ak_segments` 相差超过 100 万元时采用 PDF，并在 `segments[period]["conflict"]` 写下两边的数。占比分母优先用能与分项合计对上的收入；两边都差超过 100 万元则 `shares_ok` 为 `False`，占比不计算。

命令行把真实快照、`find_par`、`find_dividend` 和分项送进 `build_extract`，写 `02_原始资料/extract.json`。`build_valuation(extract)` 写 `08_估值/valuation.json`。

- [ ] **Step 4: 运行测试并生成 JSON**

Run: `python3 伊利/scripts/test_extract.py && python3 伊利/scripts/test_valuation.py && python3 伊利/scripts/test_propositions.py && python3 伊利/scripts/extract_financials.py && python3 伊利/scripts/valuation.py`

Expected: 三个测试 `OK`。`extract.json` 的展示年度都 `displayed: true`。行情文件没有 `selected` 时，`price` 为 `null`。

- [ ] **Step 5: 不提交**

不执行 `git commit`。

---

### Task 4: 写出研究库页面

**Files:**
- Create: `伊利/scripts/render_wiki.py`
- Create: `伊利/Home.md`
- Create: `伊利/00_导航与规则/` 至 `伊利/13_模板/` 中规格列出的全部 Markdown
- Create: `伊利/.obsidian/app.json`
- Create: `伊利/.obsidian/core-plugins.json`
- Create: `伊利/scripts/test_render.py`

**Interfaces:**
- Consumes: `extract.json`、`valuation.json`、`proposition_status(extract)`
- Produces: 事实底账、历史财务、一页摘要中的数字、三情景数字、命题机械状态
- 叙述骨架可以先写标题。没有页码的句子不写进正式段落

- [ ] **Step 1: 写渲染测试**

用一份内存中的 extract：最新年收入 `123455000000`。渲染到临时目录后，事实底账和历史财务都含 `1234.6`，且不含「买入」「卖出」「目标价」。`预测与实际对照.md` 在没有已登记预测时只有表头，没有假数字。

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 伊利/scripts/test_render.py`

Expected: FAIL，没有 `render_wiki`。

- [ ] **Step 3: 生成页面**

每页 YAML 含 `type`、`company: 内蒙古伊利实业集团股份有限公司`、`ticker: 600887.SH`、`status`、`evidence_level`、`as_of: 2026-12-06`、`last_verified: 2026-12-06`、`related`、`next_action`。双链只写文件名。

`render_wiki.py` 负责写入这些文件里的数字表：`05_财务/事实底账.md`、`05_财务/历史财务数据.md`、`05_财务/财务质量总览.md`、`01_投资驾驶舱/一页投资摘要.md`、`08_估值/三情景估值.md`、`08_估值/反向估值.md`、三条命题页、`10_验证与跟踪/关键指标跟踪器.md`。数字函数只用 `common.yuan_to_yi` 和 `common.yuan_per_share`。命题页写明「机械状态，待人确认」。

下列文件由同一脚本在文件不存在时创建骨架，已存在则不覆盖叙述段：

- `00_导航与规则/导航首页.md`、`维护契约.md`、`页面索引.md`、`操作日志.md`
- `01_投资驾驶舱/核心投资命题.md`、`反方论证.md`、`市场预期与预期差.md`、`研究待办.md`
- `02_原始资料/原始资料索引.md`
- `03_公司/商业模式.md`、`产品与价格带.md`、`渠道结构.md`、`管理层与资本配置.md`
- `04_行业/行业与竞争格局.md`、`护城河与定价权.md`、`增长驱动树.md`
- `05_财务/预测与实际对照.md`
- `06_行业插件/乳业关键指标.md`
- `08_估值/估值方法选择.md`
- `09_风险与催化剂/风险与证伪.md`、`催化剂日历.md`
- `10_验证与跟踪/投资命题验证日志.md`、`财报更新记录.md`
- `11_决策与复盘/初始研究备忘录.md`、`判断变更记录.md`
- `12_来源库/来源索引.md`、`数据口径说明.md`
- `13_模板/财报更新模板.md`、`投资命题模板.md`、`季度复盘模板.md`
- `Home.md`

维护契约写明：本库从巨潮原文和本库快照重建事实；同级 Vault 的页面和结论不是证据；六类陈述；证据等级；命题闭环；简化股东现金不叫自由现金流；没有日期的股价不进页面。

市场预期页写：一致预期未知。本版未调用 Wind 或 iFind。

预测对照页只有空表。催化剂页在 Task 5 从原文补日期之前写「未知」。

模板里的产品行用「液体乳」「奶粉及奶制品」「冷饮产品」，不用白酒品类。

`.obsidian/app.json` 为 `{"legacyEditor": false, "livePreview": true}`。不创建 `workspace.json`。

`Home.md` 链接导航首页，并写启动命令：`python3 scripts/dashboard_server.py --port 8770`，地址 `http://127.0.0.1:8770/`。

- [ ] **Step 4: 运行渲染测试和脚本**

Run: `python3 伊利/scripts/test_render.py && python3 伊利/scripts/render_wiki.py`

Expected: 测试 `OK`。页面索引能链到上面每一个文件名。

- [ ] **Step 5: 不提交**

不执行 `git commit`。

---

### Task 5: 用已入库原文补叙述

**Files:**
- Modify: Task 4 列出的 `03_公司`、`04_行业`、`06_行业插件`、`09_风险与催化剂`、`12_来源库` 页面
- Modify: `伊利/02_原始资料/原始资料索引.md`

**Interfaces:**
- Consumes: `02_原始资料/定期报告/*.txt` 与 `reports.json`
- Produces: 带来源编号的句子。来源编号形如 `YILI-2025AR`，在来源索引写本地路径、SHA256 和页码

- [ ] **Step 1: 只打开本库文本**

最新完整财年以 `extract["annual"]` 里最大的已展示 `1231` 为准。叙述用标题年份等于该财年的年报。另读最新一份半年报。季报原句未入库则写未知。

不打开 `护城河50/05_知识库/03_公司库/伊利股份.md`。

- [ ] **Step 2: 逐页写入有页码的事实**

每一条事实保留原句、文件名和页码。页面需要覆盖：公司如何取得收入、产品线名称、渠道是否在原文出现、董事和高管姓名职务任期、年报里点名的竞争者、原文中的风险和未来日期。

原文没有的市场份额、原奶价格、销量、吨价、经销商数量，写未知。管理层好坏判断写「待人确认」。

催化剂只收录原文中的日期，且该日期晚于 `2026-12-06`。没有这样的日期就保持未知。不编写下一次财报发布时间。

数据口径说明写：新浪三表的单位、勾稽阈值、单季差分、分红列名、产品分项 PDF 与 `ak_segments` 冲突时采用 PDF、面值页码、行情日期和股本日期。

- [ ] **Step 3: 检查叙述**

搜索 `伊利/03_公司`、`伊利/04_行业`、`伊利/06_行业插件`、`伊利/09_风险与催化剂`。每一段定量句子都能在来源索引找到编号。没有编号的定量句删掉，改成未知。

- [ ] **Step 4: 不提交**

不执行 `git commit`。

---

### Task 6: 本地研究台

**Files:**
- Create: `伊利/dashboard/index.html`
- Create: `伊利/dashboard/app.js`
- Create: `伊利/dashboard/style.css`
- Create: `伊利/dashboard/favicon.svg`
- Create: `伊利/dashboard/vendor/chart.umd.min.js`
- Create: `伊利/dashboard/vendor/lucide.min.js`
- Create: `伊利/dashboard/data.json`
- Create: `伊利/scripts/build_dashboard.py`
- Create: `伊利/scripts/dashboard_server.py`
- Create: `伊利/scripts/test_dashboard_data.py`

**Interfaces:**
- Consumes: `extract.json`、`valuation.json`
- Produces: `data.json`，含 `company`、`ticker`、`annual`、`quarters`、`ytd`、`segments`、`valuation`、`sources`
- 图表脚本只从 `dashboard/vendor/` 加载

- [ ] **Step 1: 写数据测试**

`test_dashboard_data.py` 用与 Task 1 相同的夹具跑 `build_dashboard.build_payload`。断言：最新年收入、归母净利润、经营现金流与 extract 原始元一致；`valuation` 里没有把 `cash` 加进 `equity_value`；来源路径指向 `02_原始资料/AKShare/20261206/sina_income.json`。

- [ ] **Step 2: 运行测试，确认失败**

Run: `python3 伊利/scripts/test_dashboard_data.py`

Expected: FAIL，没有 `build_dashboard`。

- [ ] **Step 3: 实现研究台**

从 `宁德时代/dashboard/vendor/` 只复制 `chart.umd.min.js` 和 `lucide.min.js`。不复制宁德时代的 `data.json`、截图或页面文案。

`dashboard_server.py` 以本计划开头引用的宁德时代服务器为结构，目录改成本库 `dashboard/`，默认端口 `8770`，绑定 `127.0.0.1`。`/evidence/` 只从 `伊利/` 根目录提供 `.json`、`.pdf`、`.md`、`.txt`、`.csv`，路径必须落在库内。

`index.html` 按这个顺序放章节：`#overview`、`#metrics`、`#flow`、`#segments`、`#cash`、`#valuation`、`#sources`。财务区有报告期选择、`annual` / `quarter` / `ttm` 切换、搜索框 `#metric-search`、空态 `#search-empty`。估值区有 `g`、`g_term`、`r` 输入。

`app.js` 的规则：

- TTM 调用与 `common.ttm_flow` 相同的口径：存量用当期末余额，流量用上年年报 + 本期累计 − 上年同期累计。
- 搜索无结果时显示「没有匹配的指标」。
- `r <= g_term`、空值或非数字时，`#valuation-status` 说明原因，`#per-share` 保持空白。
- 切换报告期不改用户已经编辑过的 `g`、`g_term`、`r`。
- 利润流向按营业收入、营业成本、税金及附加、销售费用、管理费用、研发费用、财务费用、营业利润、所得税、净利润、归母净利润排列。缺失节点跳过，并在 `#flow-gap` 写出缺失字段名。
- 产品结构只画 `segments` 里有收入的报告期。
- CSV 含公司名、`600887.SH` 和当前报告期。
- 金额标签用亿元。

`style.css` 在宽度 `390px` 时主栏单列，不出现页面级横向滚动。

- [ ] **Step 4: 生成数据并打开页面**

Run: `python3 伊利/scripts/test_dashboard_data.py && python3 伊利/scripts/build_dashboard.py && python3 伊利/scripts/dashboard_server.py --port 8770`

Expected: 数据测试 `OK`。浏览器打开 `http://127.0.0.1:8770/` 后，完成这些动作：切换年度、单季、TTM；搜索一个不存在的词并看到空态；把折现率改成 `0.01`、永续增长改成 `0.02`，确认没有每股价值；切回报告期后，刚改过的假设还在；点开一条来源链接，返回的是本库 JSON 或 PDF。分别看桌面宽度和 `390` 宽。

- [ ] **Step 5: 不提交**

不执行 `git commit`。

---

### Task 7: 验收

**Files:**
- Create: `伊利/14_质量检查/验收_20261206.md`
- Modify: `伊利/00_导航与规则/操作日志.md`

- [ ] **Step 1: 跑全部测试**

Run:

```bash
python3 伊利/scripts/test_extract.py
python3 伊利/scripts/test_fetch.py
python3 伊利/scripts/test_valuation.py
python3 伊利/scripts/test_propositions.py
python3 伊利/scripts/test_render.py
python3 伊利/scripts/test_dashboard_data.py
```

Expected: 每个文件都打印 `OK`。

- [ ] **Step 2: 核对四个表面的同一个数**

从 `extract.json` 读最新已展示财年的收入、归母净利润、经营现金流。事实底账、历史财务、一页摘要和 `dashboard/data.json` 在四舍五入到亿元后与这三个元值一致。不一致就改渲染，不改原始快照。

- [ ] **Step 3: 写验收记录**

`14_质量检查/验收_20261206.md` 记录测试命令、最新财年三个数、行情日期或「未知」、被勾稽拒绝的报告期、浏览器里走过的路径。操作日志追加同一条。

页面上不出现未登记的股价、目标价、一致预期或第三方市场份额。

- [ ] **Step 4: 不提交**

不执行 `git commit`。
