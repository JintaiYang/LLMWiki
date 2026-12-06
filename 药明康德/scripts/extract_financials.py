#!/usr/bin/env python3
"""Build extract.json from saved Sina statements. Does not download data."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from display import clean_number, yoy

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare"
OUT = ROOT / "02_原始资料" / "extract.json"
AS_OF = date(2026, 12, 6)
FIRST_YEAR = 2016

ALIASES = {
    "revenue": ["营业收入"],
    "cost": ["营业成本"],
    "tax_surcharge": ["营业税金及附加"],
    "selling": ["销售费用"],
    "admin": ["管理费用"],
    "rd": ["研发费用"],
    "finance_expense": ["财务费用"],
    "operating_income": ["营业利润"],
    "pretax": ["利润总额"],
    "tax": ["所得税费用"],
    "net_income": ["净利润"],
    "parent_net_income": ["归属于母公司所有者的净利润"],
    "minority_income": ["少数股东损益"],
    "eps_basic": ["基本每股收益"],
    "eps_diluted": ["稀释每股收益"],
    "investment_income": ["投资收益"],
    "fair_value": ["公允价值变动收益"],
    "discontinued_net_income": ["终止经营净利润"],
    "asset_impairment": ["资产减值损失"],
    "credit_impairment": ["信用减值损失"],
    "cfo": ["经营活动产生的现金流量净额"],
    "capex": ["购建固定资产、无形资产和其他长期资产所支付的现金"],
    "distributions_including_interest": ["分配股利、利润或偿付利息所支付的现金"],
    "cash": ["货币资金"],
    "trading_financial_assets": ["交易性金融资产"],
    "short_debt": ["短期借款"],
    "debt_current": ["一年内到期的非流动负债"],
    "long_debt": ["长期借款"],
    "bonds": ["应付债券"],
    "assets": ["资产总计"],
    "liabilities": ["负债合计"],
    "equity": ["所有者权益(或股东权益)合计"],
    "parent_equity": ["归属于母公司股东权益合计"],
    "shares_end": ["实收资本(或股本)"],
    "inventory": ["存货"],
    "receivables": ["应收账款"],
    "contract_liabilities": ["合同负债"],
}
FLOWS = [
    "revenue", "cost", "gross_profit", "tax_surcharge", "selling", "admin", "rd", "finance_expense",
    "operating_income", "pretax", "tax", "net_income", "parent_net_income", "minority_income",
    "cfo", "capex", "simplified_cash", "distributions_including_interest",
    "investment_income", "fair_value", "discontinued_net_income", "asset_impairment", "credit_impairment",
]
STOCKS = [
    "cash", "trading_financial_assets", "short_debt", "debt_current", "long_debt", "bonds",
    "assets", "liabilities", "equity", "parent_equity", "shares_end", "inventory", "receivables",
    "contract_liabilities", "net_cash", "eps_basic", "eps_diluted",
]
NET_CASH_PARTS = ["cash", "trading_financial_assets", "short_debt", "debt_current", "long_debt", "bonds"]


def load(name: str) -> list[dict]:
    payload = json.loads((RAW / f"{name}.json").read_text())
    if "records" not in payload:
        raise SystemExit(f"{name} 没有记录")
    return payload["records"]


def pick(row: dict, names: list[str]):
    for name in names:
        if name in row and row[name] is not None:
            return clean_number(row[name])
    return None


def parse_day(value) -> date:
    text = str(int(value)) if isinstance(value, (int, float)) else str(value)
    text = text[:8]
    return datetime.strptime(text, "%Y%m%d").date()


def index_rows(rows: list[dict]) -> dict[date, dict]:
    found = {}
    for row in rows:
        found[parse_day(row["报告日"])] = row
    return found


def net_cash(values: dict):
    if any(values.get(key) is None for key in NET_CASH_PARTS):
        return None
    return (
        values["cash"] + values["trading_financial_assets"]
        - values["short_debt"] - values["debt_current"] - values["long_debt"] - values["bonds"]
    )


def simplified(values: dict):
    if values.get("cfo") is None or values.get("capex") is None:
        return None
    return values["cfo"] - abs(values["capex"])


def measure(income: dict | None, balance: dict | None, cashflow: dict | None) -> dict:
    values = {}
    for key, names in ALIASES.items():
        source = income if key in {
            "revenue", "cost", "tax_surcharge", "selling", "admin", "rd", "finance_expense",
            "operating_income", "pretax", "tax", "net_income", "parent_net_income", "minority_income",
            "eps_basic", "eps_diluted", "investment_income", "fair_value", "discontinued_net_income",
            "asset_impairment", "credit_impairment",
        } else balance if key in {
            "cash", "trading_financial_assets", "short_debt", "debt_current", "long_debt", "bonds",
            "assets", "liabilities", "equity", "parent_equity", "shares_end", "inventory", "receivables",
            "contract_liabilities",
        } else cashflow
        values[key] = pick(source or {}, names)
    if values["revenue"] is not None and values["cost"] is not None:
        values["gross_profit"] = values["revenue"] - values["cost"]
    else:
        values["gross_profit"] = None
    values["simplified_cash"] = simplified(values)
    values["net_cash"] = net_cash(values)
    values["balance_gap"] = None
    if None not in (values["assets"], values["liabilities"], values["equity"]):
        values["balance_gap"] = values["assets"] - values["liabilities"] - values["equity"]
    return values


def blank_flows() -> dict:
    return {key: None for key in FLOWS}


def quarter_rows(cumulative: dict[date, dict]) -> list[dict]:
    quarters = []
    year = FIRST_YEAR
    while date(year, 12, 31) <= AS_OF or date(year, 3, 31) <= AS_OF:
        ends = {
            "Q1": date(year, 3, 31),
            "Q2": date(year, 6, 30),
            "Q3": date(year, 9, 30),
            "Q4": date(year, 12, 31),
        }
        if ends["Q1"] > AS_OF:
            break
        previous = {"Q1": None, "Q2": ends["Q1"], "Q3": ends["Q2"], "Q4": ends["Q3"]}
        for fp, end in ends.items():
            if end > AS_OF or end not in cumulative:
                continue
            current = cumulative[end]
            row = {
                "fy": year,
                "fp": fp,
                "period_end": end.isoformat(),
                "derived": fp != "Q1",
                "evidence_level": "medium",
            }
            if fp == "Q1":
                row.update({key: current[key] for key in FLOWS})
            else:
                prior = cumulative.get(previous[fp])
                for key in FLOWS:
                    left, right = current.get(key), None if prior is None else prior.get(key)
                    row[key] = None if left is None or right is None else left - right
            for key in STOCKS + ["balance_gap"]:
                row[key] = current.get(key)
            quarters.append(row)
        year += 1
    return quarters


def build() -> dict:
    income = index_rows(load("sina_income"))
    balance = index_rows(load("sina_balance"))
    cashflow = index_rows(load("sina_cashflow"))
    days = sorted(set(income) | set(balance) | set(cashflow))
    cumulative = {}
    for day in days:
        if day > AS_OF or day.year < FIRST_YEAR:
            continue
        if (day.month, day.day) not in {(3, 31), (6, 30), (9, 30), (12, 31)}:
            continue
        values = measure(income.get(day), balance.get(day), cashflow.get(day))
        if day == date(2025, 12, 31) and values["bonds"] is None:
            values["bonds"] = 0
            values["net_cash"] = net_cash(values)
            values["bonds_note"] = "2025年报应付债券科目不适用，短期应付债券期末余额为零"
        cumulative[day] = values
    annual = []
    for day in sorted(cumulative):
        if (day.month, day.day) != (12, 31):
            continue
        row = {"fy": day.year, "fp": "FY", "period_end": day.isoformat(), "derived": False, "evidence_level": "medium"}
        row.update(cumulative[day])
        prior = cumulative.get(date(day.year - 1, 12, 31))
        row["revenue_yoy"] = yoy(row["revenue"], None if prior is None else prior["revenue"])
        row["parent_net_income_yoy"] = yoy(row["parent_net_income"], None if prior is None else prior["parent_net_income"])
        row["gross_margin"] = None if not row["revenue"] else row["gross_profit"] / row["revenue"]
        annual.append(row)
    stored_cumulative = []
    for day in sorted(cumulative):
        fp = {3: "Q1", 6: "H1", 9: "Q3", 12: "FY"}[day.month]
        row = {"fy": day.year, "fp": fp, "period_end": day.isoformat(), "derived": False, "evidence_level": "medium"}
        row.update(cumulative[day])
        stored_cumulative.append(row)
    flags = []
    for row in annual:
        if row["balance_gap"] is not None and abs(row["balance_gap"]) > 5_000_000:
            flags.append({"period_end": row["period_end"], "check": "balance_identity", "gap": row["balance_gap"]})
    return {
        "company": "药明康德",
        "tickers": ["603259.SH", "2359.HK"],
        "as_of": AS_OF.isoformat(),
        "unit": "CNY",
        "evidence_level": "medium",
        "sources": [
            "02_原始资料/AKShare/sina_income.json",
            "02_原始资料/AKShare/sina_balance.json",
            "02_原始资料/AKShare/sina_cashflow.json",
        ],
        "annual": annual,
        "cumulative": stored_cumulative,
        "quarters": quarter_rows(cumulative),
        "flags": flags,
    }


def main() -> None:
    document = build()
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    latest = document["annual"][-1]
    print(
        f"annual {document['annual'][0]['fy']}-{latest['fy']} "
        f"revenue {latest['revenue']} parent {latest['parent_net_income']} flags {len(document['flags'])}"
    )


if __name__ == "__main__":
    main()
