#!/usr/bin/env python3
"""把已入库的东财快照和已核对的定期报告编成研究台数据。不访问网络。"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
OUT = ROOT / "dashboard" / "data.json"

# 年报、三季报原文中的元。东财快照漏了交易性金融资产。
STATEMENT = {
    "2024-12-31": {
        "trading_fa": 1_705_986_636.59,
        "long_loan": 0.0,
        "bonds": 0.0,
        "capex": 1_945_732_817.30,
        "cfo": -619_024_253.25,
    },
    "2025-12-31": {
        "trading_fa": 4_926_542_409.75,
        "long_loan": 0.0,
        "bonds": 0.0,
        "capex": 2_093_181_965.21,
        "cfo": 2_679_018_849.49,
        "rd_total": 2_621_356_983.46,
        "rd_capitalized": 779_413_689.11,
        "other_noncurrent": 556_180_212.23,
    },
    "2026-09-30": {
        "trading_fa": 2_972_105_909.33,
        "cash": 3_137_511_170.68,
        "receivables": 5_966_176_078.10,
        "inventory": 8_192_795_847.76,
        "short_loan": 1_727_905_065.77,
        "long_loan": 1_370_551_449.34,
        "bonds": 0.0,
        "current_portion": 54_950_411.58,
        "contract_liab": 3_193_216_263.04,
        "assets": 36_845_107_051.50,
        "liabilities": 14_780_995_862.16,
        "parent_equity": 22_081_093_552.70,
        "revenue": 10_580_226_535.06,
        "parent_np": 1_035_104_640.71,
        "cfo": -316_255_050.94,
        "rd_total": 2_230_414_975.35,
        "other_noncurrent": 4_312_777_103.13,
    },
}

SHARES = 824_157_988
PRICE_DATE = "2026-12-04"
PRICE = 115.44


def valid(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def num(text):
    if text in (None, ""):
        return None
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def yi(value):
    return None if value is None else value / 1e8


def pct(numerator, denominator):
    if valid(numerator) and valid(denominator) and denominator > 0:
        return numerator / denominator * 100
    return None


def read_csv(name):
    with (RAW / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def day_of(row):
    return row["REPORT_DATE"][:10]


def pick(row, *names):
    for name in names:
        value = num(row.get(name))
        if value is not None:
            return value
    return None


def fp_of(day):
    month = day[5:10]
    return {"03-31": "Q1", "06-30": "H1", "09-30": "Q3", "12-31": "FY"}.get(month)


def index_by_day(rows):
    return {day_of(row): row for row in rows}


def apply_statement(period, field, fallback):
    override = STATEMENT.get(period, {}).get(field)
    return fallback if override is None else override


def build_cumulative(income, balance, cashflow):
    balance_by = index_by_day(balance)
    cash_by = index_by_day(cashflow)
    rows = []
    for row in income:
        day = day_of(row)
        fp = fp_of(day)
        if fp is None or day < "2018-01-01":
            continue
        bal = balance_by.get(day, {})
        cash = cash_by.get(day, {})
        revenue = apply_statement(day, "revenue", pick(row, "OPERATE_INCOME"))
        cost = pick(row, "OPERATE_COST")
        cfo = apply_statement(day, "cfo", pick(cash, "NETCASH_OPERATE"))
        capex = apply_statement(day, "capex", pick(cash, "CONSTRUCT_LONG_ASSET"))
        item = {
            "id": day.replace("-", ""),
            "period_end": day,
            "fy": int(day[:4]),
            "fp": fp,
            "revenue": yi(revenue),
            "cost": yi(cost),
            "gross_profit": yi(revenue - cost) if valid(revenue) and valid(cost) else None,
            "gross_margin": pct(revenue - cost, revenue) if valid(revenue) and valid(cost) else None,
            "selling": yi(pick(row, "SALE_EXPENSE")),
            "admin": yi(pick(row, "MANAGE_EXPENSE")),
            "rd": yi(pick(row, "RESEARCH_EXPENSE")),
            "rd_total": yi(STATEMENT.get(day, {}).get("rd_total")),
            "finance": yi(pick(row, "FINANCE_EXPENSE")),
            "operating_profit": yi(pick(row, "OPERATE_PROFIT")),
            "parent_np": yi(apply_statement(day, "parent_np", pick(row, "PARENT_NETPROFIT"))),
            "deduct_np": yi(pick(row, "DEDUCT_PARENT_NETPROFIT")),
            "consolidated_np": yi(pick(row, "NETPROFIT")),
            "cfo": yi(cfo),
            "cfi": yi(pick(cash, "NETCASH_INVEST")),
            "cff": yi(pick(cash, "NETCASH_FINANCE")),
            "capex": yi(capex),
            "owner_cash": yi(cfo - capex) if valid(cfo) and valid(capex) else None,
            "sales_cash": yi(pick(cash, "SALES_SERVICES")),
            "cash": yi(apply_statement(day, "cash", pick(bal, "MONETARYFUNDS"))),
            "trading_fa": yi(apply_statement(day, "trading_fa", pick(bal, "TRADE_FINASSET"))),
            "short_loan": yi(apply_statement(day, "short_loan", pick(bal, "SHORT_LOAN"))),
            "long_loan": yi(apply_statement(day, "long_loan", pick(bal, "LONG_LOAN"))),
            "bonds": yi(apply_statement(day, "bonds", pick(bal, "BOND_PAYABLE"))),
            "current_portion": yi(apply_statement(day, "current_portion", pick(bal, "NONCURRENT_LIAB_1YEAR"))),
            "inventory": yi(apply_statement(day, "inventory", pick(bal, "INVENTORY"))),
            "receivables": yi(apply_statement(day, "receivables", pick(bal, "ACCOUNTS_RECE"))),
            "contract_liab": yi(apply_statement(day, "contract_liab", pick(bal, "CONTRACT_LIAB"))),
            "assets": yi(apply_statement(day, "assets", pick(bal, "TOTAL_ASSETS"))),
            "liabilities": yi(apply_statement(day, "liabilities", pick(bal, "TOTAL_LIABILITIES"))),
            "parent_equity": yi(apply_statement(day, "parent_equity", pick(bal, "TOTAL_PARENT_EQUITY"))),
            "total_equity": yi(pick(bal, "TOTAL_EQUITY")),
            "other_noncurrent": yi(STATEMENT.get(day, {}).get("other_noncurrent")),
            "basic_eps": pick(row, "BASIC_EPS"),
        }
        item["selling_ratio"] = pct(item["selling"], item["revenue"])
        item["rd_ratio"] = pct(item["rd"], item["revenue"])
        item["rd_total_ratio"] = pct(item["rd_total"], item["revenue"])
        item["parent_margin"] = pct(item["parent_np"], item["revenue"])
        item["debt_ratio"] = pct(item["liabilities"], item["assets"])
        item["cfo_to_np"] = (
            item["cfo"] / item["consolidated_np"]
            if valid(item["cfo"]) and valid(item["consolidated_np"]) and item["consolidated_np"] > 0
            else None
        )
        item["sales_cash_ratio"] = pct(item["sales_cash"], item["revenue"])
        net_parts = [item["cash"], item["trading_fa"], item["short_loan"], item["current_portion"], item["long_loan"], item["bonds"]]
        if all(part is not None for part in net_parts):
            item["net_cash"] = item["cash"] + item["trading_fa"] - item["short_loan"] - item["current_portion"] - item["long_loan"] - item["bonds"]
        else:
            item["net_cash"] = None
        if fp == "FY" and valid(item["receivables"]) and valid(item["revenue"]) and item["revenue"] > 0:
            item["receivable_days"] = item["receivables"] / item["revenue"] * (366 if item["fy"] % 4 == 0 else 365)
        else:
            item["receivable_days"] = None
        if fp == "FY" and valid(item["inventory"]) and valid(item["cost"]) and item["cost"] > 0:
            item["inventory_days"] = item["inventory"] / item["cost"] * (366 if item["fy"] % 4 == 0 else 365)
        else:
            item["inventory_days"] = None
        rows.append(item)
    rows.sort(key=lambda item: item["period_end"])
    return rows


def subtract(current, prior, keys):
    if prior is None:
        return None
    out = {
        "id": f"{current['fy']}Q{ {'Q1':1,'H1':2,'Q3':3,'FY':4}[current['fp']] }",
        "period_end": current["period_end"],
        "fy": current["fy"],
        "fp": { "Q1": "Q1", "H1": "Q2", "Q3": "Q3", "FY": "Q4" }[current["fp"]],
        "single": True,
    }
    for key in keys:
        left, right = current.get(key), prior.get(key)
        out[key] = left - right if valid(left) and valid(right) else None
    revenue, cost = out.get("revenue"), out.get("cost")
    out["gross_profit"] = revenue - cost if valid(revenue) and valid(cost) else None
    out["gross_margin"] = pct(out["gross_profit"], revenue)
    out["parent_margin"] = pct(out.get("parent_np"), revenue)
    out["rd_ratio"] = pct(out.get("rd"), revenue)
    out["selling_ratio"] = pct(out.get("selling"), revenue)
    for key in ("cash", "trading_fa", "inventory", "receivables", "contract_liab", "assets", "liabilities", "parent_equity", "net_cash", "short_loan", "long_loan", "debt_ratio", "other_noncurrent"):
        out[key] = current.get(key)
    return out


FLOW_KEYS = ["revenue", "cost", "selling", "admin", "rd", "finance", "operating_profit", "parent_np", "deduct_np", "consolidated_np", "cfo", "cfi", "cff", "capex", "owner_cash", "sales_cash"]


def build_quarters(cumulative):
    by = {(row["fy"], row["fp"]): row for row in cumulative}
    order = ["Q1", "H1", "Q3", "FY"]
    previous = {"H1": "Q1", "Q3": "H1", "FY": "Q3"}
    quarters = []
    for row in cumulative:
        if row["fp"] == "Q1":
            item = dict(row)
            item["id"] = f"{row['fy']}Q1"
            item["fp"] = "Q1"
            item["single"] = True
            quarters.append(item)
            continue
        prior = by.get((row["fy"], previous[row["fp"]]))
        if prior is None:
            continue
        quarters.append(subtract(row, prior, FLOW_KEYS))
    quarters.sort(key=lambda item: (item["fy"], item["fp"]))
    return quarters


def clamp(value, low, high):
    return max(low, min(high, value))


def cagr(start, end, years):
    if not (valid(start) and valid(end) and start > 0 and end > 0 and years > 0):
        return None
    return (end / start) ** (1 / years) - 1


def dcf(c0, growth, terminal_growth, discount, net_cash, years=10):
    if not all(valid(x) for x in (c0, growth, terminal_growth, discount, net_cash)):
        return None
    if discount <= terminal_growth or c0 <= 0:
        return None
    present = 0.0
    cash = None
    for year in range(1, years + 1):
        cash = c0 * (1 + growth) ** year
        present += cash / (1 + discount) ** year
    terminal = cash * (1 + terminal_growth) / (discount - terminal_growth)
    return present + terminal / (1 + discount) ** years + net_cash


def solve_growth(c0, terminal_growth, discount, net_cash, target, low=-0.20, high=0.25):
    if dcf(c0, low, terminal_growth, discount, net_cash) is None:
        return None
    lo_value = dcf(c0, low, terminal_growth, discount, net_cash)
    hi_value = dcf(c0, high, terminal_growth, discount, net_cash)
    if lo_value > target or hi_value < target:
        return None
    for _ in range(80):
        mid = (low + high) / 2
        if dcf(c0, mid, terminal_growth, discount, net_cash) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def build_valuation(annual):
    fy = [row for row in annual if row["fp"] == "FY"]
    latest = next(row for row in reversed(fy) if row["fy"] == 2025)
    start = next(row for row in fy if row["fy"] == 2021)
    growth = cagr(start["owner_cash"], latest["owner_cash"], 4)
    presets = None
    if growth is not None:
        presets = {
            "bear": {"g": clamp(growth - 0.02, -0.05, 0.04), "g_term": 0.015, "r": 0.09},
            "base": {"g": clamp(growth, 0, 0.08), "g_term": 0.025, "r": 0.08},
            "bull": {"g": clamp(growth + 0.02, 0.02, 0.12), "g_term": 0.030, "r": 0.07},
        }
    c0 = latest["owner_cash"] * 1e8
    net_cash = latest["net_cash"] * 1e8
    market_cap = PRICE * SHARES
    scenarios = {}
    if presets:
        for name, preset in presets.items():
            equity = dcf(c0, preset["g"], preset["g_term"], preset["r"], net_cash)
            scenarios[name] = {
                **preset,
                "equity_yi": None if equity is None else equity / 1e8,
                "per_share": None if equity is None else equity / SHARES,
            }
    base = presets["base"] if presets else None
    implied = None
    curve = []
    if base:
        implied = solve_growth(c0, base["g_term"], base["r"], net_cash, market_cap)
        for step in range(-4, 26):
            growth_point = step / 100
            equity = dcf(c0, growth_point, base["g_term"], base["r"], net_cash)
            curve.append({"g": growth_point, "equity_yi": None if equity is None else equity / 1e8, "per_share": None if equity is None else equity / SHARES})
    return {
        "c0_yuan": c0,
        "net_cash_yuan": net_cash,
        "shares": SHARES,
        "market_cap_yuan": market_cap,
        "cagr": growth,
        "cagr_span": "2021–2025",
        "presets": presets,
        "scenarios": scenarios,
        "implied_g": implied,
        "implied_status": "有解" if implied is not None else "区间内无解",
        "curve": curve,
        "price": PRICE,
        "price_date": PRICE_DATE,
    }


def segments():
    # 收入为亿元。2024–2025 设备分线来自 2025 年报第 97 页；更早的分线只到 2021，且名称不同，单独存放。
    product = [
        {"period": "2019", "equipment": 26.10, "service": 1.65, "software": 1.60, "other": 0.45, "equipment_gm": 43.2, "service_gm": 31.7},
        {"period": "2020", "equipment": 52.51, "service": 2.84, "software": 1.62, "other": 0.65, "equipment_gm": 49.0, "service_gm": 51.4},
        {"period": "2021", "equipment": 66.24, "service": 4.39, "software": 0.84, "other": 1.06, "equipment_gm": 49.9, "service_gm": 48.2},
        {"period": "2022", "equipment": 81.97, "service": 7.49, "software": 0.78, "other": 2.14, "equipment_gm": 48.5, "service_gm": 55.8},
        {"period": "2023", "equipment": 99.27, "service": 10.69, "software": 1.74, "other": 2.40, "equipment_gm": 47.8, "service_gm": 61.7},
        {"period": "2024", "equipment": 84.45, "service": 13.56, "software": 0.83, "other": 4.16, "equipment_gm": 47.05, "service_gm": 63.43},
        {"period": "2025", "equipment": 113.8984653958, "service": 17.0798319616, "software": 0.5450148518, "other": 6.48, "equipment_gm": 46.56, "service_gm": 61.86},
        {"period": "2026H1", "equipment": 58.51, "service": 9.80, "software": 0.13, "other": 2.08, "equipment_gm": None, "service_gm": None},
    ]
    region = [
        {"period": "2019", "domestic": 28.36, "overseas": 0.99, "domestic_gm": None, "overseas_gm": None},
        {"period": "2020", "domestic": 54.56, "overseas": 2.40, "domestic_gm": None, "overseas_gm": None},
        {"period": "2021", "domestic": 66.36, "overseas": 5.11, "domestic_gm": None, "overseas_gm": None},
        {"period": "2022", "domestic": 79.46, "overseas": 10.78, "domestic_gm": 50.2, "overseas_gm": 39.4},
        {"period": "2023", "domestic": 95.12, "overseas": 16.59, "domestic_gm": 50.1, "overseas_gm": 42.6},
        {"period": "2024", "domestic": 76.64, "overseas": 22.20, "domestic_gm": 50.1, "overseas_gm": 47.0},
        {"period": "2025", "domestic": 97.5981104099, "overseas": 33.9252017993, "domestic_gm": 49.30, "overseas_gm": 46.64},
        {"period": "2026H1", "domestic": 52.87, "overseas": 17.65, "domestic_gm": None, "overseas_gm": None},
    ]
    modality = [
        {"year": 2024, "CT": 30.481627, "MR": 31.922751, "MI": 12.990962, "XR": 5.868893, "RT": 3.185179},
        {"year": 2025, "CT": 35.453090, "MR": 45.476860, "MI": 19.078687, "XR": 7.980733, "RT": 5.909095},
    ]
    early_modality = [
        {"year": 2019, "CT": 10.17, "MR": 9.10, "MI": 3.10, "XR": 3.63, "RT": 0.09},
        {"year": 2020, "CT": 25.72, "MR": 12.32, "MI": 5.76, "XR": 8.24, "RT": 0.47},
        {"year": 2021, "CT": 34.21, "MR": 15.29, "MI": 10.40, "XR": 4.94, "RT": 1.40},
    ]
    channel = {
        "year": 2025,
        "direct": 47.4659301340,
        "dealer": 84.0573820752,
        "direct_gm": 50.81,
        "dealer_gm": 47.38,
        "dealer_share_of_main": 63.91,
        "top5_share": 8.75,
    }
    volume = [
        {"name": "CT", "produced": 1364, "sold": 1501, "stock": 141, "sold_yoy": 7.37},
        {"name": "MR", "produced": 722, "sold": 664, "stock": 149, "sold_yoy": 13.50},
        {"name": "XR", "produced": 1124, "sold": 1170, "stock": 153, "sold_yoy": 13.15},
        {"name": "MI", "produced": 177, "sold": 175, "stock": 65, "sold_yoy": 31.58},
        {"name": "RT", "produced": 59, "sold": 51, "stock": 10, "sold_yoy": 50.00},
    ]
    return {
        "product": product,
        "region": region,
        "modality": modality,
        "early_modality": early_modality,
        "channel": channel,
        "volume": volume,
    }


def dividends():
    return [
        {"announce": "2023-06-27", "kind": "2022 年度", "per_10": 2.01, "register": "2023-06-30"},
        {"announce": "2024-07-12", "kind": "2023 年度", "per_10": 2.50, "register": "2024-07-17"},
        {"announce": "2024-09-27", "kind": "2024 中期", "per_10": 1.20, "register": "2024-10-09"},
        {"announce": "2025-07-19", "kind": "2024 年度", "per_10": 0.80, "register": "2025-07-24"},
        {"announce": "2025-10-10", "kind": "2025 中期", "per_10": 1.30, "register": "2025-10-16"},
        {"announce": "2026-07-14", "kind": "2025 年度预案", "per_10": 1.80, "register": "2026-07-17", "cash_yuan": 147_604_296.96, "note": "以 2026-03-31 总股本扣减回购专户 4,134,116 股为基数"},
        {"announce": "2026-09-03", "kind": "2026 中期", "per_10": 1.30, "register": "2026-09-08"},
    ]


def price_series():
    rows = read_csv("price.csv")
    series = [{"date": row["日期"], "close": float(row["收盘"])} for row in rows if row["日期"] >= "2025-01-01"]
    return series


def metric_groups():
    return [
        {"id": "profit", "label": "成长与利润", "items": [
            {"key": "revenue", "label": "营业收入", "unit": "亿元", "formula": "利润表营业收入"},
            {"key": "parent_np", "label": "归母净利润", "unit": "亿元", "formula": "归属于母公司股东的净利润"},
            {"key": "deduct_np", "label": "扣非归母净利", "unit": "亿元", "formula": "利润表扣非归母净利润"},
            {"key": "gross_margin", "label": "毛利率", "unit": "%", "formula": "(营业收入 − 营业成本) / 营业收入"},
            {"key": "parent_margin", "label": "归母净利率", "unit": "%", "formula": "归母净利润 / 营业收入"},
            {"key": "operating_profit", "label": "营业利润", "unit": "亿元", "formula": "利润表营业利润"},
        ]},
        {"id": "spend", "label": "投入", "items": [
            {"key": "rd", "label": "费用化研发", "unit": "亿元", "formula": "利润表研发费用，不含资本化"},
            {"key": "rd_ratio", "label": "费用化研发率", "unit": "%", "formula": "费用化研发 / 营业收入。年报研发投入比率含资本化，见行业读法"},
            {"key": "selling", "label": "销售费用", "unit": "亿元", "formula": "利润表销售费用"},
            {"key": "selling_ratio", "label": "销售费用率", "unit": "%", "formula": "销售费用 / 营业收入"},
            {"key": "admin", "label": "管理费用", "unit": "亿元", "formula": "利润表管理费用"},
            {"key": "capex", "label": "资本开支", "unit": "亿元", "formula": "购建固定资产、无形资产和其他长期资产支付的现金"},
        ]},
        {"id": "cash", "label": "现金", "items": [
            {"key": "cfo", "label": "经营现金流", "unit": "亿元", "formula": "经营活动现金流量净额，不是自由现金流"},
            {"key": "owner_cash", "label": "资本开支后现金", "unit": "亿元", "formula": "经营现金流 − 资本开支"},
            {"key": "cfo_to_np", "label": "净现比", "unit": "倍", "formula": "经营现金流 / 合并净利润。净利润非正不计算"},
            {"key": "sales_cash_ratio", "label": "销售收现比", "unit": "%", "formula": "销售商品、提供劳务收到的现金 / 营业收入"},
            {"key": "cash", "label": "货币资金", "unit": "亿元", "formula": "期末货币资金，不含交易性金融资产"},
            {"key": "net_cash", "label": "净现金", "unit": "亿元", "formula": "货币资金 + 交易性金融资产 − 短期借款 − 一年内到期非流动负债 − 长期借款 − 应付债券。交易性金融资产只在已核对的报告期有数"},
        ]},
        {"id": "working", "label": "医院回款与备货", "items": [
            {"key": "receivables", "label": "应收账款", "unit": "亿元", "formula": "期末应收账款，不含应收票据"},
            {"key": "receivable_days", "label": "应收占收入天数", "unit": "天", "formula": "只在完整财年计算：期末应收账款 / 营业收入 × 当年天数。不是平均余额周转天数"},
            {"key": "inventory", "label": "存货", "unit": "亿元", "formula": "期末存货"},
            {"key": "inventory_days", "label": "存货占成本天数", "unit": "天", "formula": "只在完整财年计算：期末存货 / 营业成本 × 当年天数"},
            {"key": "contract_liab", "label": "合同负债", "unit": "亿元", "formula": "期末合同负债，含预收设备款"},
            {"key": "debt_ratio", "label": "资产负债率", "unit": "%", "formula": "总负债 / 总资产"},
        ]},
    ]


def build():
    income = read_csv("income.csv")
    balance = read_csv("balance.csv")
    cashflow = read_csv("cashflow.csv")
    cumulative = build_cumulative(income, balance, cashflow)
    annual = [row for row in cumulative if row["fp"] == "FY"]
    valuation = build_valuation(annual)
    latest = next(row for row in reversed(annual) if row["fy"] == 2025)
    q3 = next(row for row in cumulative if row["period_end"] == "2026-09-30")
    q3_prior = next(row for row in cumulative if row["period_end"] == "2025-09-30")
    ttm_np = latest["parent_np"] + q3["parent_np"] - q3_prior["parent_np"]
    market_yi = valuation["market_cap_yuan"] / 1e8
    payload = {
        "as_of": "2026-12-06",
        "company": "上海联影医疗科技股份有限公司",
        "short": "联影医疗",
        "ticker": "688271.SH",
        "price": {"date": PRICE_DATE, "close": PRICE},
        "shares": SHARES,
        "treasury": {"as_of": "2026-03-31", "shares": 4_134_116},
        "market_cap_yi": market_yi,
        "ttm_parent_np": ttm_np,
        "pe_fy2025": market_yi / latest["parent_np"],
        "pe_ttm": market_yi / ttm_np,
        "pb": valuation["market_cap_yuan"] / (q3["parent_equity"] * 1e8),
        "cumulative": cumulative,
        "quarters": build_quarters(cumulative),
        "segments": segments(),
        "dividends": dividends(),
        "prices": price_series(),
        "valuation": valuation,
        "calibers": {
            "overseas_narrative_yi": 34.31,
            "overseas_narrative_share": 24.86,
            "overseas_narrative_yoy": 51.39,
            "overseas_main_yi": 33.9252017993,
            "overseas_main_share_of_main": 25.79,
            "overseas_main_yoy": 52.81,
            "service_share": 12.38,
            "equipment_share": 82.53,
            "installed_base": "超过 39,000 台/套",
            "rd_ratio_2025": 18.99,
            "rd_capitalized_ratio_2025": 29.73,
            "roe_2025": 9.00,
        },
        "metrics": metric_groups(),
        "sources": [
            {"id": "S2025AR", "title": "2025 年年度报告", "path": "02_原始资料/定期报告/联影医疗2025年年度报告.pdf", "level": "high"},
            {"id": "S2025SUM", "title": "2025 年年度报告摘要", "path": "02_原始资料/定期报告/联影医疗2025年年度报告摘要.pdf", "level": "high"},
            {"id": "S2026Q3", "title": "2026 年第三季度报告", "path": "02_原始资料/定期报告/联影医疗2026年第三季度报告.pdf", "level": "high"},
            {"id": "SEM", "title": "东财三表与主营构成快照 2026-12-06", "path": "02_原始资料/AKShare/20261206/income.csv", "level": "medium"},
            {"id": "SPRICE", "title": "东财不复权日线", "path": "02_原始资料/AKShare/20261206/price.csv", "level": "medium"},
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {OUT}")
    print("cagr", valuation["cagr"])
    print("scenarios", json.dumps(valuation["scenarios"], ensure_ascii=False))
    print("implied", valuation["implied_g"])
    print("net cash 2025", latest["net_cash"], "owner", latest["owner_cash"])
    print("ttm", ttm_np, "pe", payload["pe_fy2025"], payload["pe_ttm"], "pb", payload["pb"])
    return payload


if __name__ == "__main__":
    build()
