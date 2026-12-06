#!/usr/bin/env python3
"""Three-scenario and reverse valuation. Assumptions are explicit and separate from reported cash."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "02_原始资料" / "sec" / "extract.json"
PRICE = ROOT / "02_原始资料" / "sec" / "price.json"
OUT = ROOT / "08_估值" / "valuation.json"


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def cagr(end: float | None, start: float | None, years: int) -> float | None:
    if end is None or start is None or end <= 0 or start <= 0 or years <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def value_equity(c0: float, growth: float, terminal_growth: float, discount: float, net_cash: float, shares: float) -> dict | None:
    if not discount > terminal_growth or c0 is None or c0 <= 0 or net_cash is None or not shares:
        return None
    cashflows = []
    explicit = 0.0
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


def solve_growth(c0: float, terminal_growth: float, discount: float, net_cash: float, shares: float, market_cap: float) -> float | None:
    low, high = -0.20, 0.25
    at_low = value_equity(c0, low, terminal_growth, discount, net_cash, shares)
    at_high = value_equity(c0, high, terminal_growth, discount, net_cash, shares)
    if at_low is None or at_high is None:
        return None
    if not at_low["equity_value"] <= market_cap <= at_high["equity_value"]:
        return None
    for _ in range(80):
        mid = (low + high) / 2
        value = value_equity(c0, mid, terminal_growth, discount, net_cash, shares)
        if value["equity_value"] < market_cap:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def scenario_inputs(cash_cagr: float | None) -> dict | None:
    if cash_cagr is None:
        return None
    return {
        "悲观": {"g": clamp(cash_cagr - 0.02, -0.05, 0.04), "g_term": 0.015, "r": 0.09},
        "基准": {"g": clamp(cash_cagr, 0.0, 0.08), "g_term": 0.025, "r": 0.08},
        "乐观": {"g": clamp(cash_cagr + 0.02, 0.02, 0.12), "g_term": 0.030, "r": 0.07},
    }


def yoy(series: dict[int, float | None], year: int) -> float | None:
    current, previous = series.get(year), series.get(year - 1)
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1


def thesis_status(annual: list[dict], products: list[dict]) -> dict:
    by_year = {row["fy"]: row for row in annual}
    product = {row["fy"]: row for row in products}
    latest = max(by_year)
    services = {year: row.get("services") for year, row in product.items()}
    revenue = {year: row.get("revenue") for year, row in by_year.items()}
    hardware = {}
    for year in revenue:
        if revenue[year] is None or services.get(year) is None:
            hardware[year] = None
        else:
            hardware[year] = revenue[year] - services[year]
    share = {}
    for year, total in revenue.items():
        if total and services.get(year) is not None:
            share[year] = services[year] / total
    service_yoy = yoy(services, latest)
    share_up = share.get(latest) is not None and share.get(latest - 5) is not None and share[latest] > share[latest - 5]
    two_year_decline = (
        share.get(latest) is not None and share.get(latest - 1) is not None and share.get(latest - 2) is not None
        and share[latest] < share[latest - 1] < share[latest - 2]
    )
    if service_yoy is not None and service_yoy < 0 or two_year_decline:
        first = "已证伪"
    elif share_up and service_yoy is not None and service_yoy > 0:
        first = "部分验证"
    else:
        first = "待验证"
    shares = {year: row.get("shares_end") for year, row in by_year.items()}
    buybacks = by_year[latest].get("buybacks")
    dividends = by_year[latest].get("dividends")
    shares_down = shares.get(latest) is not None and shares.get(latest - 5) is not None and shares[latest] < shares[latest - 5]
    shares_up = shares.get(latest) is not None and shares.get(latest - 5) is not None and shares[latest] > shares[latest - 5]
    if shares_up:
        second = "已证伪"
    elif shares_down and buybacks is not None and dividends is not None and buybacks > dividends:
        second = "部分验证"
    else:
        second = "待验证"
    hardware_cagr = cagr(hardware.get(latest), hardware.get(latest - 2), 2)
    services_cagr = cagr(services.get(latest), services.get(latest - 2), 2)
    yoy_rates = [yoy(hardware, latest - offset) for offset in (0, 1, 2)]
    if all(rate is not None and rate >= 0.08 for rate in yoy_rates):
        third = "已证伪"
    elif hardware_cagr is not None and services_cagr is not None and hardware_cagr < 0.05 and services_cagr > hardware_cagr:
        third = "部分验证"
    else:
        third = "待验证"
    negative_cash_buyback = [
        year for year, row in by_year.items()
        if row.get("simplified_cash") is not None and row["simplified_cash"] < 0 and (row.get("buybacks") or 0) > 0
    ]
    return {
        "as_of_fy": latest,
        "services_share": {str(year): share.get(year) for year in range(latest - 5, latest + 1)},
        "services_yoy": service_yoy,
        "hardware_cagr_3y": hardware_cagr,
        "services_cagr_3y": services_cagr,
        "hardware_yoy": {str(latest - offset): yoy(hardware, latest - offset) for offset in (0, 1, 2)},
        "shares_end": {str(latest): shares.get(latest), str(latest - 5): shares.get(latest - 5)},
        "buybacks_exceed_dividends": buybacks is not None and dividends is not None and buybacks > dividends,
        "negative_simplified_cash_with_buybacks": negative_cash_buyback,
        "propositions": {
            "服务与安装基数": first,
            "回购与每股增长": second,
            "硬件增长中枢": third,
        },
    }


def build_valuation(document: dict, price: dict | None) -> dict:
    annual = document["annual"]
    latest = annual[-1]
    earlier = next(row for row in annual if row["fy"] == latest["fy"] - 4)
    cash_cagr = cagr(latest.get("simplified_cash"), earlier.get("simplified_cash"), 4)
    inputs = scenario_inputs(cash_cagr)
    shares = latest.get("shares_end")
    net_cash = latest.get("net_cash")
    c0 = latest.get("simplified_cash")
    scenarios = {}
    if inputs and c0 and net_cash is not None and shares:
        for name, item in inputs.items():
            valued = value_equity(c0, item["g"], item["g_term"], item["r"], net_cash, shares)
            scenarios[name] = {**item, **(valued or {}), "valued": valued is not None}
    close = None if not price else price.get("close")
    market_cap = None if close is None or not shares else close * shares
    base = scenarios.get("基准")
    reverse = None
    if base and base.get("valued") and market_cap is not None:
        reverse = solve_growth(c0, base["g_term"], base["r"], net_cash, shares, market_cap)
    return {
        "method": "简化股东现金折现加净现金。简化股东现金 = 经营现金流 − 资本开支，不是自由现金流。",
        "fy": latest["fy"],
        "period_end": latest["period_end"],
        "c0": c0,
        "cash_cagr_5y": cash_cagr,
        "net_cash": net_cash,
        "shares": shares,
        "shares_basis": latest.get("shares_end_basis"),
        "shares_date": latest["period_end"],
        "price": price,
        "market_cap": market_cap,
        "scenarios": scenarios,
        "reverse_growth": reverse,
        "theses": thesis_status(annual, document["segments"]["product"]),
    }


def main() -> None:
    document = json.loads(EXTRACT.read_text())
    price = json.loads(PRICE.read_text()) if PRICE.exists() else None
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build_valuation(document, price), ensure_ascii=False, indent=2))
    print(OUT)


if __name__ == "__main__":
    main()
