#!/usr/bin/env python3
"""把已入库的东财三表快照编成研究台财务数据。不访问网络。"""
from __future__ import annotations

import csv
import json
import math
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
OUT = ROOT / "dashboard" / "financial.json"

# 2025 年年报与 2026 年三季报已核对的元。
CHECKS = {
    "2025-12-31": {
        "revenue": 803_964_958_000,
        "cost": 661_305_161_000,
        "net_profit": 32_619_022_000,
        "consolidated_net_profit": 33_760_758_000,
        "cfo": 59_135_544_000,
        "capex": 156_807_853_000,
        "total_assets": 883_729_883_000,
        "total_liabilities": 625_190_698_000,
        "parent_equity": 246_274_606_000,
        "cash": 75_424_747_000,
        "basic_eps": 3.58,
    },
    "2026-09-30": {
        "revenue": 566_303_672_000,
        "net_profit": 22_344_978_000,
        "cfo": 54_469_572_000,
    },
}

INCOME = {
    "revenue": ("OPERATE_INCOME",),
    "total_operate_income": ("TOTAL_OPERATE_INCOME",),
    "cost": ("OPERATE_COST",),
    "tax_add": ("OPERATE_TAX_ADD",),
    "sales_expense": ("SALE_EXPENSE",),
    "management_expense": ("MANAGE_EXPENSE",),
    "research_expense": ("RESEARCH_EXPENSE", "ME_RESEARCH_EXPENSE"),
    "finance_expense": ("FINANCE_EXPENSE",),
    "operating_profit": ("OPERATE_PROFIT",),
    "total_profit": ("TOTAL_PROFIT",),
    "income_tax": ("INCOME_TAX",),
    "consolidated_net_profit": ("NETPROFIT",),
    "net_profit": ("PARENT_NETPROFIT",),
    "deduct_profit": ("DEDUCT_PARENT_NETPROFIT",),
    "basic_eps": ("BASIC_EPS",),
}
BALANCE = {
    "cash": ("MONETARYFUNDS",),
    "inventory": ("INVENTORY",),
    "receivables": ("ACCOUNTS_RECE",),
    "other_receivables": ("TOTAL_OTHER_RECE",),
    "payables": ("ACCOUNTS_PAYABLE",),
    "contract_liabilities": ("CONTRACT_LIAB",),
    "total_assets": ("TOTAL_ASSETS",),
    "total_liabilities": ("TOTAL_LIABILITIES",),
    "parent_equity": ("TOTAL_PARENT_EQUITY",),
    "total_equity": ("TOTAL_EQUITY",),
    "current_assets": ("TOTAL_CURRENT_ASSETS",),
    "current_liabilities": ("TOTAL_CURRENT_LIAB",),
    "short_debt": ("SHORT_LOAN",),
    "long_debt": ("LONG_LOAN",),
    "bonds": ("BOND_PAYABLE",),
    "fixed_assets": ("FIXED_ASSET",),
    "construction_in_progress": ("CIP",),
}
CASH = {
    "cfo": ("NETCASH_OPERATE",),
    "cfi": ("NETCASH_INVEST",),
    "cff": ("NETCASH_FINANCE",),
    "sales_cash": ("SALES_SERVICES",),
    "capex_raw": ("CONSTRUCT_LONG_ASSET",),
    "cash_net_increase": ("CCE_ADD",),
    "cash_equivalents": ("END_CCE",),
}
FLOW_KEYS = set(INCOME) | set(CASH) | {"capex", "owner_fcf", "impair"}
STOCK_KEYS = set(BALANCE)
ANNUAL_ONLY = {
    "roa", "roe", "consolidated_roe", "equity_multiplier", "asset_turnover",
    "receivables_turnover", "receivables_days", "inventory_turnover", "inventory_days",
    "fixed_asset_turnover", "revenue_cagr_3y", "profit_cagr_3y", "cashflow_profit_3y",
}

GROUPS = [
    ("profit", "盈利成长", [
        ("revenue", "营业收入", "亿元", "利润表营业收入"),
        ("consolidated_net_profit", "合并净利润", "亿元", "含少数股东损益"),
        ("net_profit", "归母净利润", "亿元", "归属于母公司股东的净利润"),
        ("deduct_profit", "扣非归母净利", "亿元", "利润表披露的扣非归母净利润"),
        ("gross_margin", "毛利率", "%", "(营业收入 − 营业成本) / 营业收入"),
        ("operating_margin", "营业利润率", "%", "营业利润 / 营业收入"),
        ("consolidated_net_margin", "合并净利率", "%", "合并净利润 / 营业收入"),
        ("net_margin", "归母净利率", "%", "归母净利润 / 营业收入"),
        ("nonrecurring_ratio", "正向非经常收益依赖", "%", "max(0, 归母净利 − 扣非) / |归母净利|"),
        ("revenue_cagr_3y", "营收三年 CAGR", "%", "两端为正、间隔三年的完整年报"),
        ("profit_cagr_3y", "归母净利三年 CAGR", "%", "两端为正才计算"),
        ("basic_eps", "基本每股收益", "元/股", "报表披露值。2025 年 7 月送转后，比较期已重述"),
    ]),
    ("returns", "回报周转", [
        ("roe", "归母 ROE", "%", "归母净利润 / 期初期末平均归母权益。不是年报加权平均 ROE；2025 年年报加权值为 15.31%"),
        ("consolidated_roe", "合并 ROE", "%", "合并净利润 / 平均全部权益"),
        ("roa", "总资产收益率", "%", "合并净利润 / 平均总资产"),
        ("equity_multiplier", "权益乘数", "倍", "平均总资产 / 平均全部权益"),
        ("asset_turnover", "总资产周转率", "次", "营业收入 / 平均总资产"),
        ("receivables_turnover", "应收账款周转率", "次", "营业收入 / 平均应收账款"),
        ("receivables_days", "应收账款周转天数", "天", "当年天数 / 周转率"),
        ("inventory_turnover", "存货周转率", "次", "营业成本 / 平均存货"),
        ("inventory_days", "存货周转天数", "天", "当年天数 / 周转率"),
        ("fixed_asset_turnover", "固定资产周转率", "次", "营业收入 / 平均固定资产净额"),
    ]),
    ("expenses", "费用投入", [
        ("sales_expense", "销售费用", "亿元", "利润表销售费用"),
        ("management_expense", "管理费用", "亿元", "利润表管理费用"),
        ("research_expense", "研发费用", "亿元", "费用化研发，不含资本化"),
        ("finance_expense", "财务费用", "亿元", "负数表示净收益"),
        ("sales_expense_ratio", "销售费用率", "%", "销售费用 / 营业收入"),
        ("management_expense_ratio", "管理费用率", "%", "管理费用 / 营业收入"),
        ("research_expense_ratio", "研发费用率", "%", "费用化研发 / 营业收入"),
        ("finance_expense_ratio", "财务费用率", "%", "财务费用 / 营业收入，可为负"),
        ("capex", "资本开支", "亿元", "购建固定资产、无形资产和其他长期资产支付的现金"),
        ("capex_intensity", "资本开支强度", "%", "资本开支 / 营业收入"),
        ("capex_to_cfo", "资本开支 / 经营现金流", "%", "经营现金流非正时不计算"),
        ("fixed_construction_ratio", "固定资产与在建占比", "%", "(固定资产净额 + 在建工程) / 总资产"),
    ]),
    ("cash", "现金质量", [
        ("cfo", "经营现金流", "亿元", "经营活动现金流量净额，不是自由现金流"),
        ("cfi", "投资现金流", "亿元", "保留负号"),
        ("cff", "筹资现金流", "亿元", "含分红、借款和配售"),
        ("cash_net_increase", "现金净增加额", "亿元", "现金流量表净增加额"),
        ("cash_equivalents", "期末现金等价物", "亿元", "现金流量表期末余额，不等于货币资金"),
        ("sales_cash_ratio", "销售收现比", "%", "销售商品收到的现金 / 营业收入"),
        ("cfo_to_revenue", "经营现金流 / 营收", "%", "经营现金流 / 营业收入"),
        ("cashflow_profit", "净现比", "倍", "经营现金流 / 合并净利润；净利润非正不计算"),
        ("cashflow_profit_3y", "三年累计净现比", "倍", "连续三年经营现金流合计 / 同期合并净利润合计"),
        ("owner_fcf", "资本开支后现金", "亿元", "经营现金流 − 资本开支。不是可分红金额"),
        ("free_cashflow_margin", "资本开支后现金 / 营收", "%", "(经营现金流 − 资本开支) / 营业收入"),
    ]),
    ("balance", "安全结构", [
        ("total_assets", "总资产", "亿元", "期末合并总资产"),
        ("total_liabilities", "总负债", "亿元", "含无息负债"),
        ("parent_equity", "归母权益", "亿元", "期末归母权益"),
        ("total_equity", "全部权益", "亿元", "含少数股东权益"),
        ("debt_to_asset", "资产负债率", "%", "总负债 / 总资产"),
        ("current_ratio", "流动比率", "倍", "流动资产 / 流动负债"),
        ("quick_ratio_multiple", "速动比率", "倍", "(流动资产 − 存货) / 流动负债"),
        ("cash", "货币资金", "亿元", "未扣除受限资金"),
        ("cash_to_current_liab", "货币资金 / 流动负债", "%", "不是现金短债覆盖"),
        ("cfo_to_current_liab", "经营现金流 / 流动负债", "%", "本期经营现金流 / 期末流动负债"),
    ]),
    ("channel", "营运项目", [
        ("inventory", "存货", "亿元", "合并存货"),
        ("receivables", "应收账款", "亿元", "不含应收票据"),
        ("other_receivables", "其他应收款", "亿元", "其他应收款合计"),
        ("payables", "应付账款", "亿元", "不含应付票据"),
        ("contract_liabilities", "合同负债", "亿元", "期末合同负债"),
        ("short_debt", "短期借款", "亿元", "不含一年内到期的非流动负债"),
        ("long_debt", "长期借款", "亿元", "长期借款"),
        ("bonds", "应付债券", "亿元", "应付债券"),
        ("inventory_to_revenue", "存货 / 营收", "%", "期末存货 / 本期营业收入"),
        ("receivables_to_revenue", "应收账款 / 营收", "%", "期末应收账款 / 本期营业收入"),
        ("contract_to_revenue", "合同负债 / 营收", "%", "期末合同负债 / 本期营业收入"),
    ]),
]


def valid(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def quotient(numerator, denominator, scale=1.0):
    if valid(numerator) and valid(denominator) and denominator > 0:
        return numerator / denominator * scale
    return None


def read_csv(name):
    with (RAW / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def day_of(row):
    return row["REPORT_DATE"][:10]


def pick(row, names):
    for name in names:
        text = row.get(name)
        if text not in (None, ""):
            try:
                value = float(text)
            except ValueError:
                continue
            if math.isfinite(value):
                return value
    return None


def blank():
    keys = set(INCOME) | set(BALANCE) | set(CASH) | {"capex", "owner_fcf", "impair"}
    return {key: None for key in keys}


def base_record(income, balance, cash):
    row = blank()
    for key, names in INCOME.items():
        row[key] = pick(income, names) if income else None
    for key, names in BALANCE.items():
        row[key] = pick(balance, names) if balance else None
    for key, names in CASH.items():
        row[key] = pick(cash, names) if cash else None
    if valid(row["capex_raw"]):
        row["capex"] = abs(row["capex_raw"])
    if valid(row["cfo"]) and valid(row["capex"]):
        row["owner_fcf"] = row["cfo"] - row["capex"]
    asset = pick(income, ("ASSET_IMPAIRMENT_INCOME",)) if income else None
    credit = pick(income, ("CREDIT_IMPAIRMENT_INCOME",)) if income else None
    if valid(asset) or valid(credit):
        row["impair"] = max(-(asset or 0), 0) + max(-(credit or 0), 0)
    return row


def subtract(later, earlier):
    row = dict(later)
    for key in FLOW_KEYS:
        left, right = later.get(key), earlier.get(key)
        row[key] = left - right if valid(left) and valid(right) else None
    return row


def add_ratios(row, previous, annual_by_day, day, full_year):
    revenue = row.get("revenue")
    for key, field in (
        ("gross_margin", None),
        ("operating_margin", "operating_profit"),
        ("consolidated_net_margin", "consolidated_net_profit"),
        ("net_margin", "net_profit"),
        ("sales_expense_ratio", "sales_expense"),
        ("management_expense_ratio", "management_expense"),
        ("research_expense_ratio", "research_expense"),
        ("finance_expense_ratio", "finance_expense"),
        ("capex_intensity", "capex"),
        ("inventory_to_revenue", "inventory"),
        ("receivables_to_revenue", "receivables"),
        ("contract_to_revenue", "contract_liabilities"),
        ("cfo_to_revenue", "cfo"),
        ("sales_cash_ratio", "sales_cash"),
        ("free_cashflow_margin", "owner_fcf"),
        ("cash_to_current_liab", "cash"),
        ("cfo_to_current_liab", "cfo"),
    ):
        if key == "gross_margin":
            row[key] = quotient((revenue - row["cost"]) if valid(revenue) and valid(row.get("cost")) else None, revenue, 100)
        elif key in {"cash_to_current_liab", "cfo_to_current_liab"}:
            row[key] = quotient(row.get("cash" if key.startswith("cash") else "cfo"), row.get("current_liabilities"), 100)
        else:
            row[key] = quotient(row.get(field), revenue, 100)
    parent, deduct = row.get("net_profit"), row.get("deduct_profit")
    row["nonrecurring_ratio"] = max(0.0, (parent - deduct) / abs(parent) * 100) if valid(parent) and parent != 0 and valid(deduct) else None
    row["cashflow_profit"] = quotient(row.get("cfo"), row.get("consolidated_net_profit"), 1)
    row["capex_to_cfo"] = quotient(row.get("capex"), row.get("cfo"), 100)
    row["debt_to_asset"] = quotient(row.get("total_liabilities"), row.get("total_assets"), 100)
    row["current_ratio"] = quotient(row.get("current_assets"), row.get("current_liabilities"), 1)
    quick = row["current_assets"] - row["inventory"] if valid(row.get("current_assets")) and valid(row.get("inventory")) else None
    row["quick_ratio_multiple"] = quotient(quick, row.get("current_liabilities"), 1)
    fixed = row["fixed_assets"] + row["construction_in_progress"] if valid(row.get("fixed_assets")) and valid(row.get("construction_in_progress")) else None
    row["fixed_construction_ratio"] = quotient(fixed, row.get("total_assets"), 100)
    for key in ANNUAL_ONLY:
        row[key] = None
    if not full_year:
        return

    def average(field):
        current, prior = row.get(field), (previous or {}).get(field)
        if valid(current) and valid(prior):
            return (current + prior) / 2
        return None

    assets, equity, parent_equity = average("total_assets"), average("total_equity"), average("parent_equity")
    row["roe"] = quotient(row.get("net_profit"), parent_equity, 100) if valid(parent_equity) and parent_equity > 0 else None
    row["consolidated_roe"] = quotient(row.get("consolidated_net_profit"), equity, 100) if valid(equity) and equity > 0 else None
    row["roa"] = quotient(row.get("consolidated_net_profit"), assets, 100)
    row["equity_multiplier"] = quotient(assets, equity, 1) if valid(equity) and equity > 0 else None
    row["asset_turnover"] = quotient(revenue, assets, 1)
    row["receivables_turnover"] = quotient(revenue, average("receivables"), 1)
    row["inventory_turnover"] = quotient(row.get("cost"), average("inventory"), 1)
    row["fixed_asset_turnover"] = quotient(revenue, average("fixed_assets"), 1)
    days = 366 if date(int(day[:4]), 12, 31).year % 4 == 0 and (int(day[:4]) % 100 != 0 or int(day[:4]) % 400 == 0) else 365
    row["receivables_days"] = quotient(days, row.get("receivables_turnover"), 1)
    row["inventory_days"] = quotient(days, row.get("inventory_turnover"), 1)
    year = int(day[:4])
    for key, field in (("revenue_cagr_3y", "revenue"), ("profit_cagr_3y", "net_profit")):
        start = (annual_by_day.get(f"{year - 3}-12-31") or {}).get(field)
        end = row.get(field)
        row[key] = ((end / start) ** (1 / 3) - 1) * 100 if valid(start) and valid(end) and start > 0 and end > 0 else None
    window = [annual_by_day.get(f"{year - offset}-12-31") or {} for offset in (2, 1, 0)]
    window[-1] = row
    cfos = [item.get("cfo") for item in window]
    profits = [item.get("consolidated_net_profit") for item in window]
    if all(valid(value) for value in cfos + profits) and sum(profits) > 0:
        row["cashflow_profit_3y"] = sum(cfos) / sum(profits)
    else:
        row["cashflow_profit_3y"] = None


def identity_ok(row):
    assets, liabilities, equity = row.get("total_assets"), row.get("total_liabilities"), row.get("total_equity")
    if not all(valid(value) for value in (assets, liabilities, equity)):
        return True
    gap = abs(assets - liabilities - equity)
    return gap <= max(10_000, abs(assets) * 0.0001)


def yi(value):
    if not valid(value):
        return None
    return round(value / 1e8 + 1e-10, 2)


def build():
    income_rows = {day_of(row): row for row in read_csv("income.csv") if day_of(row)[5:] in {"03-31", "06-30", "09-30", "12-31"}}
    balance_rows = {day_of(row): row for row in read_csv("balance.csv") if day_of(row)[5:] in {"03-31", "06-30", "09-30", "12-31"}}
    cash_rows = {day_of(row): row for row in read_csv("cashflow.csv") if day_of(row)[5:] in {"03-31", "06-30", "09-30", "12-31"}}
    days = sorted(set(income_rows) | set(balance_rows) | set(cash_rows))
    reported = {}
    rejected = []
    for day in days:
        row = base_record(income_rows.get(day), balance_rows.get(day), cash_rows.get(day))
        if not identity_ok(row):
            rejected.append(day)
            continue
        row["report_date"] = day
        reported[day] = row
    annual_days = [day for day in reported if day.endswith("12-31")]
    annual_seed = {day: dict(reported[day]) for day in annual_days}
    for day, row in reported.items():
        previous = annual_seed.get(f"{int(day[:4]) - 1}-12-31") if day.endswith("12-31") else None
        add_ratios(row, previous, annual_seed, day, day.endswith("12-31"))
    quarters = {}
    for day, row in reported.items():
        month_day = day[5:]
        if month_day == "03-31":
            quarter = dict(row)
            add_ratios(quarter, None, annual_seed, day, False)
            quarters[day] = quarter
            continue
        order = {"06-30": "03-31", "09-30": "06-30", "12-31": "09-30"}
        earlier = reported.get(f"{day[:4]}-{order[month_day]}")
        if not earlier:
            quarters[day] = None
            continue
        quarter = subtract(row, earlier)
        quarter["report_date"] = day
        for key in STOCK_KEYS:
            quarter[key] = row.get(key)
        add_ratios(quarter, None, annual_seed, day, False)
        quarters[day] = quarter

    for day, expected in CHECKS.items():
        actual = reported[day]
        for key, value in expected.items():
            got = actual.get(key)
            if got is None or abs(got - value) > 1:
                raise SystemExit(f"{day} {key} 与已核对披露不一致：{got} != {value}")

    sankey = {}
    for day in annual_days:
        row = reported[day]
        if not all(valid(row.get(key)) for key in ("revenue", "total_operate_income", "operating_profit", "total_profit", "net_profit")):
            continue
        sankey[day[:4]] = {
            "revenue": yi(row["revenue"]),
            "total": yi(row["total_operate_income"]),
            "interest": 0,
            "cogs": yi(row["cost"]),
            "tax_add": yi(row["tax_add"]),
            "sale": yi(row["sales_expense"]),
            "manage": yi(row["management_expense"]),
            "research": yi(row["research_expense"]),
            "finance": yi(row["finance_expense"]),
            "impair_asset": yi(row["impair"]),
            "impair_credit": 0,
            "operate_profit": yi(row["operating_profit"]),
            "total_profit": yi(row["total_profit"]),
            "parent": yi(row["net_profit"]),
        }
    catalog = {
        "groups": [{"id": key, "label": label, "metrics": [item[0] for item in metrics]} for key, label, metrics in GROUPS],
        "metrics": {key: {"key": key, "label": label, "unit": unit, "formula": formula, "group": group}
                    for group, _, metrics in GROUPS for key, label, unit, formula in metrics},
        "source_note": "东财按报告期三表，经 AKShare 于 2026-12-06 入库。2025 年年报与 2026 年三季报的关键行已与巨潮原文核对。季报损益和现金流是年初至报告期末累计。单季由同一快照差分。缺失不是 0。",
    }
    payload = {
        "company": "比亚迪股份有限公司",
        "ticker": "002594.SZ",
        "as_of": "2026-12-06",
        "periods": [
            {"report_date": day, "reported": reported[day], "quarter": quarters.get(day)}
            for day in sorted(reported)
        ],
        "rejected": rejected,
        "catalog": catalog,
        "sankey": {"years": sankey},
        "pending": [
            {"label": "年末 PE / PB / 股息率", "reason": "没有有日期的收盘价和已实施分红明细"},
            {"label": "加权平均 ROE", "reason": "东财三表没有加权平均净资产收益率。页面 ROE 用平均权益，2025 年年报加权值另见年报 15.31%"},
            {"label": "有息负债率", "reason": "一年内到期非流动负债混有租赁，未并进短债"},
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"periods {len(payload['periods'])} annual {len(annual_days)} sankey {len(sankey)} rejected {len(rejected)}")


if __name__ == "__main__":
    build()
