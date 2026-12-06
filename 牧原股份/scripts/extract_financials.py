#!/usr/bin/env python3
"""从已落盘的新浪三表抽取牧原股份财务事实。不访问网络。"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "akshare"
OUT = ROOT / "02_原始资料" / "extract.json"

FLOW_ALIASES = {
    "revenue": ["营业收入", "营业总收入"],
    "cost": ["营业成本"],
    "tax_surcharge": ["税金及附加", "营业税金及附加"],
    "selling": ["销售费用"],
    "admin": ["管理费用"],
    "rd": ["研发费用"],
    "finance": ["财务费用"],
    "operating_income": ["营业利润"],
    "pretax": ["利润总额"],
    "tax": ["所得税费用"],
    "net_income": ["净利润"],
    "net_income_parent": ["归属于母公司所有者的净利润", "归属于母公司股东的净利润"],
    "minority_pnl": ["少数股东损益"],
    "cfo": ["经营活动产生的现金流量净额"],
    "capex": [
        "购建固定资产、无形资产和其他长期资产支付的现金",
        "购建固定资产、无形资产和其他长期资产所支付的现金",
    ],
    "eps_basic": ["基本每股收益"],
}
STOCK_ALIASES = {
    "cash": ["货币资金"],
    "trading_securities": ["交易性金融资产"],
    "receivables": ["应收账款"],
    "inventory": ["存货"],
    "consumable_bio": ["消耗性生物资产"],
    "productive_bio": ["生产性生物资产"],
    "fixed_assets": ["固定资产及清理合计", "固定资产净额", "固定资产合计"],
    "cip": ["在建工程合计", "在建工程"],
    "assets": ["资产总计", "资产合计"],
    "short_debt": ["短期借款"],
    "bonds": ["应付债券"],
    "long_debt": ["长期借款"],
    "current_portion": ["一年内到期的非流动负债"],
    "lease": ["租赁负债"],
    "liabilities": ["负债合计"],
    "equity": ["所有者权益(或股东权益)合计", "所有者权益合计", "股东权益合计"],
    "equity_parent": ["归属于母公司股东权益合计", "归属于母公司所有者权益合计"],
    "minority_equity": ["少数股东权益"],
    "shares": ["实收资本(或股本)", "实收资本（或股本）"],
}
BLANK_AS_ZERO = {"bonds", "long_debt", "trading_securities", "lease", "rd", "consumable_bio", "productive_bio"}
FLOW_KEYS = list(FLOW_ALIASES)
STOCK_KEYS = list(STOCK_ALIASES)


def load(name: str) -> dict:
    return json.loads((RAW / name).read_text())


def as_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = float(value.replace(",", ""))
        except ValueError:
            return None
    if isinstance(value, float) and value != value:
        return None
    return float(value)


def first_number(row: dict | None, names: list[str], blank_zero: bool = False):
    if row is None:
        return None, None
    for name in names:
        if name in row and row.get(name) not in (None, ""):
            number = as_number(row.get(name))
            if number is None:
                continue
            return number, name
    if blank_zero and row is not None and any(name in row for name in names):
        return 0.0, names[0]
    if blank_zero and row is not None and not any(name in row for name in names):
        return 0.0, None
    return None, None


def period_end(value: str) -> str:
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text[:10]


def fiscal_point(end: str) -> str | None:
    return {"03-31": "Q1", "06-30": "H1", "09-30": "Q3", "12-31": "FY"}.get(end[5:])


def subtract(current, previous):
    if current is None or previous is None:
        return None
    return current - previous


def scale_from_revenue(annual_revenue: list[float]) -> tuple[float, str]:
    sample = [value for value in annual_revenue if value and value > 0]
    if not sample:
        return 1.0, "未知"
    median = statistics.median(sample)
    if median >= 1e8:
        return 1.0, "元"
    if median >= 1e4:
        return 10000.0, "万元"
    return 1.0, "未知"


def money(value, scale: float, digits_eps: bool = False):
    if value is None:
        return None
    if digits_eps:
        return round(value, 4)
    return int(round(value * scale))


def build_statements() -> tuple[list[dict], list[str], dict]:
    income = {period_end(row["报告日"]): row for row in load("sina_income.json")["records"]}
    balance = {period_end(row["报告日"]): row for row in load("sina_balance.json")["records"]}
    cashflow = {period_end(row["报告日"]): row for row in load("sina_cashflow.json")["records"]}
    notes = []
    draft = []
    used = {}
    for end in sorted(set(income) | set(balance) | set(cashflow)):
        point = fiscal_point(end)
        if point is None:
            notes.append(f"{end} 不是标准季末，未纳入。")
            continue
        item = {"period_end": end, "fy": int(end[:4]), "fp": point}
        present = {"income": income.get(end), "balance": balance.get(end), "cashflow": cashflow.get(end)}
        for key, names in FLOW_ALIASES.items():
            table = "cashflow" if key in {"cfo", "capex"} else "income"
            value, column = first_number(present[table], names, blank_zero=key in BLANK_AS_ZERO)
            item[key] = value
            if column:
                used[key] = column
        for key, names in STOCK_ALIASES.items():
            value, column = first_number(present["balance"], names, blank_zero=key in BLANK_AS_ZERO)
            item[key] = value
            if column:
                used[key] = column
        draft.append(item)
    annual_revenue = [row["revenue"] for row in draft if row["fp"] == "FY"]
    scale, unit = scale_from_revenue(annual_revenue)
    notes.append(f"金额单位按年度营业收入中位数识别为{unit}，换算系数 {scale:g}，展示和 JSON 使用人民币元。")
    rows = []
    for item in draft:
        scaled = {
            "period_end": item["period_end"],
            "fy": item["fy"],
            "fp": item["fp"],
            "source": "02_原始资料/akshare/sina_income.json",
        }
        for key in FLOW_KEYS:
            scaled[key] = money(item[key], 1 if key == "eps_basic" else scale, digits_eps=key == "eps_basic")
        for key in STOCK_KEYS:
            scaled[key] = money(item[key], scale)
        if scaled.get("revenue") is not None and scaled.get("cost") is not None:
            scaled["gross_profit"] = scaled["revenue"] - scaled["cost"]
        else:
            scaled["gross_profit"] = None
        if scaled.get("cfo") is not None and scaled.get("capex") is not None:
            scaled["simplified_cash"] = scaled["cfo"] - abs(scaled["capex"])
            scaled["capex"] = abs(scaled["capex"])
        else:
            scaled["simplified_cash"] = None
        debt_parts = [scaled.get(name) for name in ("short_debt", "bonds", "long_debt", "current_portion")]
        if any(part is None for part in debt_parts):
            scaled["interest_debt"] = None
        else:
            scaled["interest_debt"] = sum(debt_parts)
        cash_parts = [scaled.get("cash"), scaled.get("trading_securities")]
        if scaled.get("interest_debt") is None or any(part is None for part in cash_parts):
            scaled["net_debt"] = None
        else:
            scaled["net_debt"] = scaled["interest_debt"] - cash_parts[0] - cash_parts[1]
        assets = scaled.get("assets")
        liabilities = scaled.get("liabilities")
        equity = scaled.get("equity")
        if None not in (assets, liabilities, equity):
            scaled["tie_out"] = assets - liabilities - equity
        else:
            scaled["tie_out"] = None
        rows.append(scaled)
    notes.append("有息负债近似 = 短期借款 + 长期借款 + 应付债券 + 一年内到期的非流动负债。一年内到期科目可能含非借款项目。")
    notes.append("简化剩余现金 = 经营现金流 − 资本开支绝对值。它不是自由现金流。")
    notes.append("列名：" + "；".join(f"{key}={column}" for key, column in used.items()))
    return rows, notes, {"scale": scale, "unit_detected": unit, "columns": used}


def derive_quarters(cumulative: list[dict]) -> list[dict]:
    by_end = {row["period_end"]: row for row in cumulative}
    quarters = []
    flow = [key for key in FLOW_KEYS if key != "eps_basic"] + ["gross_profit", "simplified_cash"]
    for year in sorted({row["fy"] for row in cumulative}):
        anchors = {
            "Q1": by_end.get(f"{year}-03-31"),
            "H1": by_end.get(f"{year}-06-30"),
            "Q3": by_end.get(f"{year}-09-30"),
            "FY": by_end.get(f"{year}-12-31"),
        }
        specs = [("Q1", anchors["Q1"], None, False), ("Q2", anchors["H1"], anchors["Q1"], True), ("Q3", anchors["Q3"], anchors["H1"], True), ("Q4", anchors["FY"], anchors["Q3"], True)]
        for label, current, previous, derived in specs:
            if current is None:
                continue
            row = {"period_end": current["period_end"], "fy": year, "fp": label, "derived": derived, "source": current["source"]}
            if derived and previous is None:
                for key in flow:
                    row[key] = None
            else:
                for key in flow:
                    row[key] = current.get(key) if not derived else subtract(current.get(key), None if previous is None else previous.get(key))
            if row.get("revenue") is not None and row.get("cost") is not None:
                row["gross_profit"] = row["revenue"] - row["cost"]
            for key in STOCK_KEYS + ["interest_debt", "net_debt", "tie_out", "eps_basic"]:
                row[key] = current.get(key)
            quarters.append(row)
    return quarters


def peer_annual(name: str, company: str, ticker: str) -> list[dict]:
    path = RAW / name
    if not path.exists():
        return []
    payload = json.loads(path.read_text())
    rows = []
    for row in payload.get("records") or []:
        end = period_end(row.get("报告日", ""))
        if fiscal_point(end) != "FY":
            continue
        revenue, _ = first_number(row, FLOW_ALIASES["revenue"])
        profit, _ = first_number(row, FLOW_ALIASES["net_income_parent"])
        rows.append({"company": company, "ticker": ticker, "period_end": end, "revenue": revenue, "net_income_parent": profit})
    return rows


def price_quote() -> dict:
    path = RAW / "price.json"
    if not path.exists():
        return {"date": None, "close": None}
    payload = json.loads(path.read_text())
    if payload.get("error"):
        return {"date": None, "close": None, "error": payload["error"]}
    rows = []
    for row in payload.get("records") or []:
        day = str(row.get("日期") or "")[:10]
        close = as_number(row.get("收盘"))
        if day and close is not None and day <= "2026-12-04":
            rows.append((day, close))
    if not rows:
        return {"date": None, "close": None}
    day, close = rows[-1]
    return {"date": day, "close": close, "adjust": "不复权", "source": "02_原始资料/akshare/price.json"}


def main() -> None:
    cumulative, notes, meta = build_statements()
    quarters = derive_quarters(cumulative)
    annual = [row for row in cumulative if row["fp"] == "FY"]
    peers = peer_annual("peer_wens_income.json", "温氏股份", "300498.SZ") + peer_annual("peer_newhope_income.json", "新希望", "000876.SZ")
    if peers:
        scale, unit = scale_from_revenue([row["revenue"] for row in peers if row.get("revenue")])
        for row in peers:
            if row.get("revenue") is not None:
                row["revenue"] = int(round(row["revenue"] * scale))
            if row.get("net_income_parent") is not None:
                row["net_income_parent"] = int(round(row["net_income_parent"] * scale))
        notes.append(f"可比公司利润表使用同一新浪接口，单位识别为{unit}。只保留年度营业收入和归母净利润。")
    failed = [row["period_end"] for row in cumulative if row.get("tie_out") is not None and abs(row["tie_out"]) > max(10000, (row.get("assets") or 0) * 0.0001)]
    if failed:
        notes.append("勾稽差超过阈值的报告期：" + "、".join(failed))
    else:
        notes.append("已纳入报告期的资产负债表勾稽差均在阈值内。阈值是 max(1万元, 总资产×0.01%)。")
    document = {
        "company": "牧原食品集团股份有限公司",
        "ticker": "002714.SZ",
        "as_of": "2026-12-06",
        "unit": "CNY",
        "scale": meta,
        "price": price_quote(),
        "annual": annual,
        "cumulative": cumulative,
        "quarters": quarters,
        "peers": peers,
        "notes": notes,
    }
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"annual {len(annual)} cumulative {len(cumulative)} quarters {len(quarters)} peers {len(peers)}")
    if annual:
        last = annual[-1]
        print(f"last FY {last['period_end']} revenue {last.get('revenue')} parent {last.get('net_income_parent')}")
    latest = [row for row in cumulative if row["period_end"] <= "2026-12-06"]
    if latest:
        row = latest[-1]
        print(f"latest {row['period_end']} revenue {row.get('revenue')} parent {row.get('net_income_parent')} equity {row.get('equity')} net_debt {row.get('net_debt')}")


if __name__ == "__main__":
    main()
