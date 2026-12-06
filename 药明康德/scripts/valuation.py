#!/usr/bin/env python3
"""Three scenarios, two reverse valuations, and the three proposition states."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "02_原始资料" / "extract.json"
PRICE = ROOT / "02_原始资料" / "price.json"
OPERATING = ROOT / "02_原始资料" / "operating.json"
OUT = ROOT / "08_估值" / "valuation.json"


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def cagr(end, start, years: int):
    if end is None or start is None or end <= 0 or start <= 0 or years <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def yoy(current, previous):
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1


def value_equity(c0, growth, terminal_growth, discount, net_cash, shares):
    if c0 is None or net_cash is None or not shares or c0 <= 0 or not discount > terminal_growth:
        return None
    explicit = 0.0
    cashflows = []
    for year in range(1, 11):
        cash = c0 * (1 + growth) ** year
        cashflows.append(cash)
        explicit += cash / (1 + discount) ** year
    terminal = cashflows[-1] * (1 + terminal_growth) / (discount - terminal_growth)
    terminal_pv = terminal / (1 + discount) ** 10
    equity = explicit + terminal_pv + net_cash
    return {
        "explicit_pv": explicit,
        "terminal_value": terminal,
        "terminal_pv": terminal_pv,
        "equity_value": equity,
        "per_share": equity / shares,
        "terminal_weight": terminal_pv / equity if equity else None,
    }


def solve_growth(c0, terminal_growth, discount, net_cash, shares, market_cap):
    low, high = -0.20, 0.25
    at_low = value_equity(c0, low, terminal_growth, discount, net_cash, shares)
    at_high = value_equity(c0, high, terminal_growth, discount, net_cash, shares)
    if at_low is None or at_high is None:
        return None
    if market_cap < at_low["equity_value"] or market_cap > at_high["equity_value"]:
        return None
    for _ in range(80):
        mid = (low + high) / 2
        value = value_equity(c0, mid, terminal_growth, discount, net_cash, shares)
        if value["equity_value"] < market_cap:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def scenario_inputs(cash_cagr):
    if cash_cagr is None:
        return None
    return {
        "悲观": {"g": clamp(cash_cagr - 0.02, -0.05, 0.04), "g_term": 0.015, "r": 0.09},
        "基准": {"g": clamp(cash_cagr, 0.0, 0.08), "g_term": 0.025, "r": 0.08},
        "乐观": {"g": clamp(cash_cagr + 0.02, 0.02, 0.12), "g_term": 0.030, "r": 0.07},
    }


def by_year(rows: list[dict]) -> dict[int, dict]:
    return {row["fy"]: row for row in rows}


def us_status(operating: dict) -> dict:
    geo = operating["geography_continuing_2025"]
    share = geo["us"]["revenue"] / geo["continuing_revenue"]
    growth = geo["us"]["yoy"]
    threshold = 0.40
    if growth < 0:
        status = "已证伪"
    elif growth > 0 and share >= threshold:
        status = "部分验证"
    else:
        status = "待验证"
    return {
        "status": status,
        "year": 2025,
        "us_revenue": geo["us"]["revenue"],
        "us_yoy": growth,
        "us_share_of_continuing": share,
        "threshold_share": threshold,
        "threshold_note": "40% 是研究阈值，标为假设",
        "five_year_share": None,
        "reason": "已保存报告只给出 2025 年美国客户收入和同比，没有五年占比序列",
    }


def order_status(operating: dict) -> dict:
    annual = next(row for row in operating["backlog"] if row["period_end"] == "2025-12-31")
    continuing_yoy = 0.2140
    if annual["yoy"] < 0 and continuing_yoy < 0:
        status = "已证伪"
    elif annual["yoy"] > 0 and continuing_yoy > 0:
        status = "部分验证"
    else:
        status = "待验证"
    return {
        "status": status,
        "backlog_2025": annual["amount"],
        "backlog_yoy": annual["yoy"],
        "continuing_revenue_yoy": continuing_yoy,
        "later": [row for row in operating["backlog"] if row["period_end"] != "2025-12-31"],
    }


def payout_status(annual: list[dict]) -> dict:
    found = by_year(annual)
    latest = max(found)
    negative_two = (
        found.get(latest) and found.get(latest - 1)
        and found[latest]["simplified_cash"] is not None and found[latest - 1]["simplified_cash"] is not None
        and found[latest]["simplified_cash"] < 0 and found[latest - 1]["simplified_cash"] < 0
    )
    return {
        "status": "已证伪" if negative_two else "待验证",
        "cash_dividend_total": None,
        "reason": "分红明细只有每10股派息，没有登记日股本，现金分红总额未计算",
        "simplified_cash": {
            str(latest - offset): found[latest - offset]["simplified_cash"]
            for offset in (0, 1, 2) if latest - offset in found
        },
        "threshold_pass": 0.40,
        "threshold_fail": 0.20,
    }


def load_dividends() -> list[dict]:
    payload = json.loads((ROOT / "02_原始资料" / "AKShare" / "dividends.json").read_text())
    rows = []
    for row in payload["records"]:
        if row.get("进度") != "实施":
            continue
        rows.append({
            "announce_date": str(row["公告日期"])[:10],
            "ex_date": None if row.get("除权除息日") is None else str(row["除权除息日"])[:10],
            "register_date": None if row.get("股权登记日") is None else str(row["股权登记日"])[:10],
            "cash_per_10_shares": row.get("派息"),
            "unit": "人民币元/10股",
            "source": "02_原始资料/AKShare/dividends.json",
        })
    return rows


def main() -> None:
    document = json.loads(EXTRACT.read_text())
    operating = json.loads(OPERATING.read_text())
    price = json.loads(PRICE.read_text()) if PRICE.exists() else {}
    annual = document["annual"]
    latest = annual[-1]
    earlier = next(row for row in annual if row["fy"] == latest["fy"] - 4)
    cash_cagr = cagr(latest.get("simplified_cash"), earlier.get("simplified_cash"), 4)
    inputs = scenario_inputs(cash_cagr)
    shares = latest.get("shares_end")
    net_cash = latest.get("net_cash")
    c0 = latest.get("simplified_cash")
    scenarios = {}
    if inputs:
        for name, item in inputs.items():
            valued = value_equity(c0, item["g"], item["g_term"], item["r"], net_cash, shares)
            scenarios[name] = {**item, "result": valued}
    a_price = (price.get("a") or {}).get("close")
    h_price = (price.get("h") or {}).get("close")
    fx = (price.get("fx") or {}).get("hkd_cny")
    base_inputs = None if not inputs else inputs["基准"]
    reverses = {"a": None, "h": None}
    if base_inputs and a_price and shares:
        reverses["a"] = solve_growth(c0, base_inputs["g_term"], base_inputs["r"], net_cash, shares, a_price * shares)
    if base_inputs and h_price and fx and shares:
        reverses["h"] = solve_growth(
            c0, base_inputs["g_term"], base_inputs["r"], net_cash, shares, h_price * fx * shares,
        )
    output = {
        "company": "药明康德",
        "tickers": ["603259.SH", "2359.HK"],
        "fy": latest["fy"],
        "period_end": latest["period_end"],
        "c0": c0,
        "cash_cagr_5y": cash_cagr,
        "net_cash": net_cash,
        "shares_end": shares,
        "shares_date": latest["period_end"],
        "scenarios": scenarios,
        "reverse_growth": reverses,
        "price": price,
        "dividends_per_10": load_dividends(),
        "propositions": {
            "美国客户收入": us_status(operating),
            "订单与产能转化": order_status(operating),
            "现金回报": payout_status(annual),
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2))
    print(json.dumps({
        "fy": latest["fy"],
        "c0": c0,
        "net_cash": net_cash,
        "cagr": cash_cagr,
        "per_share": {name: None if item["result"] is None else item["result"]["per_share"] for name, item in scenarios.items()},
        "reverse": reverses,
        "status": {name: item["status"] for name, item in output["propositions"].items()},
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
