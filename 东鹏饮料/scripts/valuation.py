#!/usr/bin/env python3
"""三情景与反向估值。增长率和折现率是假设，和已实现现金分开。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "02_原始资料" / "extract.json"
PRICE = ROOT / "02_原始资料" / "akshare" / "price.json"
OUT = ROOT / "08_估值" / "valuation.json"


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def cagr(end: float | None, start: float | None, years: int) -> float | None:
    if end is None or start is None or end <= 0 or start <= 0 or years <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def value_equity(c0: float, growth: float, terminal_growth: float, discount: float, net_cash: float, shares: float) -> dict | None:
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
        "悲观": {"g": clamp(cash_cagr - 0.05, 0.0, 0.08), "g_term": 0.020, "r": 0.10},
        "基准": {"g": clamp(cash_cagr, 0.02, 0.15), "g_term": 0.030, "r": 0.09},
        "乐观": {"g": clamp(cash_cagr + 0.03, 0.05, 0.22), "g_term": 0.035, "r": 0.08},
    }


def yoy(series: dict, year: int):
    current, previous = series.get(year), series.get(year - 1)
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1


def share_of(part, whole):
    if part is None or not whole:
        return None
    return part / whole


def earlier_year(years: list[int], latest: int, lookback: int) -> int | None:
    target = latest - lookback
    if target in years:
        return target
    older = [year for year in years if year < latest]
    return min(older) if older else None


ENERGY_NAMES = {"能量饮料", "东鹏特饮"}


def annual_product_rows(products: list[dict]) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for row in products:
        if not str(row.get("period_end", "")).endswith("12-31"):
            continue
        if str(row.get("name", "")).startswith("其中"):
            continue
        grouped.setdefault(int(row["fy"]), []).append(row)
    return grouped


def pick_energy(rows: list[dict]) -> dict | None:
    chosen = [row for row in rows if row.get("name") in ENERGY_NAMES]
    if not chosen:
        return None
    return max(chosen, key=lambda row: row.get("revenue") or 0)


def product_status(annual: list[dict], products: list[dict]) -> dict:
    by_year = {int(row["fy"]): row for row in annual}
    latest = max(by_year)
    grouped = annual_product_rows(products)
    current_energy = pick_energy(grouped.get(latest, []))
    result = {"as_of_fy": latest, "energy_name": None if current_energy is None else current_energy["name"], "propositions": {}}
    if current_energy is None:
        result["propositions"] = {"大单品与价格带": "待验证", "全国化与渠道": "待验证", "第二曲线与现金": "待验证"}
        result["note"] = "最新完整财年没有「能量饮料」或「东鹏特饮」这一产品行。"
        return result
    name = current_energy["name"]
    energy = {}
    energy_rows = {}
    for year, rows in grouped.items():
        chosen = pick_energy(rows)
        energy[year] = None if chosen is None else chosen.get("revenue")
        if chosen is not None:
            energy_rows[year] = chosen
    second_name = None
    others = [row for row in grouped.get(latest, []) if row["name"] not in ENERGY_NAMES | {"非能量饮料"} and row.get("revenue") is not None]
    if others:
        second_name = max(others, key=lambda row: row["revenue"])["name"]
    second = {}
    for year, rows in grouped.items():
        match = next((row for row in rows if row["name"] == second_name), None)
        second[year] = None if match is None else match.get("revenue")
    revenue = {year: row.get("revenue") for year, row in by_year.items()}
    margin = {}
    for year, row in by_year.items():
        if row.get("revenue") and row.get("gross_profit") is not None:
            margin[year] = row["gross_profit"] / row["revenue"]
    energy_share = {year: share_of(energy.get(year), revenue.get(year)) for year in by_year}
    energy_yoy = yoy(energy, latest)
    two_share_below = all(energy_share.get(latest - offset) is not None and energy_share[latest - offset] < 0.5 for offset in (0, 1))
    two_revenue_down = yoy(energy, latest) is not None and yoy(energy, latest) < 0 and yoy(energy, latest - 1) is not None and yoy(energy, latest - 1) < 0
    if two_share_below or two_revenue_down:
        first = "已证伪"
    elif energy_share.get(latest) is not None and energy_share[latest] >= 0.5 and energy_yoy is not None and energy_yoy > 0:
        first = "部分验证"
    else:
        first = "待验证"
    regions = {}
    result["energy_share"] = {str(year): energy_share.get(year) for year in sorted(by_year)}
    result["energy_yoy"] = energy_yoy
    result["classification_note"] = "2023年及以前的主产品行叫东鹏特饮，2024年起叫能量饮料。其中开头的规格行是细分，不重复计入。"
    unit_prices = {}
    for year, row in energy_rows.items():
        if row.get("volume_kl") and row.get("revenue"):
            unit_prices[str(year)] = row["revenue"] / row["volume_kl"]
    result["unit_revenue_per_kl"] = unit_prices
    if unit_prices.get(str(latest)) is not None and unit_prices.get(str(latest - 1)) is not None and unit_prices[str(latest)] < unit_prices[str(latest - 1)]:
        result["ton_price_note"] = "年报销量单位是千升。能量饮料元/千升同比下降，记为反对证据，不单独证伪。"
    elif unit_prices:
        result["ton_price_note"] = "年报销量单位是千升。能量饮料元/千升没有下降。"
    else:
        result["ton_price_note"] = "已解析年报里没有同时给出销量和收入的能量饮料行。"
    result["propositions"]["大单品与价格带"] = first
    result["second_name"] = second_name
    named_years = [year for year, value in second.items() if value is not None]
    base_year = earlier_year(named_years, latest, 5) if named_years else None
    second_share = {year: share_of(second.get(year), revenue.get(year)) for year in by_year}
    margin_drop = None
    if margin.get(latest) is not None and base_year and margin.get(base_year) is not None:
        margin_drop = margin[base_year] - margin[latest]
    cfo_negative_two = by_year[latest].get("cfo") is not None and by_year[latest]["cfo"] < 0 and by_year.get(latest - 1, {}).get("cfo") is not None and by_year[latest - 1]["cfo"] < 0
    share_up_two = (
        second_share.get(latest) is not None and second_share.get(latest - 1) is not None and second_share.get(latest - 2) is not None
        and second_share[latest] > second_share[latest - 1] > second_share[latest - 2]
    )
    margin_down_two = (
        margin.get(latest) is not None and margin.get(latest - 2) is not None and margin[latest - 2] - margin[latest] > 0.03
    )
    if second_name is None:
        third = "待验证"
    elif (share_up_two and margin_down_two) or cfo_negative_two:
        third = "已证伪"
    elif (
        base_year and second_share.get(latest) is not None and second_share.get(base_year) is not None and second_share[latest] > second_share[base_year]
        and margin.get(latest) is not None and margin.get(base_year) is not None and margin[latest] >= margin[base_year] - 0.02
        and by_year[latest].get("cfo") is not None and by_year[latest]["cfo"] > 0
    ):
        third = "部分验证"
    else:
        third = "待验证"
    result["second_share"] = {str(year): second_share.get(year) for year in sorted(by_year)}
    result["gross_margin"] = {str(year): margin.get(year) for year in sorted(by_year)}
    result["comparison_year"] = base_year
    result["propositions"]["第二曲线与现金"] = third
    result["regions"] = regions
    result["propositions"]["全国化与渠道"] = "待验证"
    return result


def region_status(status: dict, regions: list[dict], annual: list[dict]) -> dict:
    by_year = {int(row["fy"]): row for row in annual}
    latest = max(by_year)
    names = {row["name"] for row in regions if int(row["fy"]) == latest}
    if any("广东" in name for name in names):
        home = next(name for name in names if "广东" in name)
        basis = "广东"
    elif any("华南" in name for name in names):
        home = next(name for name in names if "华南" in name)
        basis = "华南"
    else:
        status["home_basis"] = None
        status["propositions"]["全国化与渠道"] = "待验证"
        return status
    home_revenue = {}
    outside = {}
    grouped: dict[int, list[dict]] = {}
    for row in regions:
        grouped.setdefault(int(row["fy"]), []).append(row)
    for year, rows in grouped.items():
        match = next((row for row in rows if row["name"] == home), None)
        total = by_year.get(year, {}).get("revenue")
        if match is None or not total:
            continue
        home_revenue[year] = match.get("revenue")
        if match.get("revenue") is not None:
            outside[year] = total - match["revenue"]
    share = {year: (None if home_revenue.get(year) is None or not by_year.get(year, {}).get("revenue") else home_revenue[year] / by_year[year]["revenue"]) for year in by_year}
    base_year = earlier_year(sorted(by_year), latest, 5)
    outside_yoy = yoy(outside, latest)
    two_up = share.get(latest) is not None and share.get(latest - 1) is not None and share.get(latest - 2) is not None and share[latest] > share[latest - 1] > share[latest - 2]
    if two_up:
        second = "已证伪"
    elif base_year and share.get(latest) is not None and share.get(base_year) is not None and share[latest] < share[base_year] and outside_yoy is not None and outside_yoy > 0:
        second = "部分验证"
    else:
        second = "待验证"
    guangdong = {}
    for year, rows in grouped.items():
        match = next((row for row in rows if row["name"] == "广东区域"), None)
        total = by_year.get(year, {}).get("revenue")
        if match is not None and match.get("revenue") is not None and total:
            guangdong[str(year)] = match["revenue"] / total
    status["home_name"] = home
    status["home_basis"] = basis
    status["home_share"] = {str(year): share.get(year) for year in sorted(by_year)}
    status["guangdong_share"] = guangdong
    status["outside_yoy"] = outside_yoy
    status["definition_break"] = "2025年地区改为战区。广东区域止于2024年，不与华南战区连成一条占比曲线，因此这条命题保持待验证，除非同一名称在最新年和比较年都存在。"
    if basis == "华南" and not any(share.get(year) is not None for year in by_year if year < latest):
        second = "待验证"
    status["propositions"]["全国化与渠道"] = second
    return status


def build_valuation(document: dict, price_payload: dict | None) -> dict:
    annual = document["annual"]
    latest = annual[-1]
    years = {row["fy"]: row for row in annual}
    earlier = years.get(latest["fy"] - 4)
    cash_cagr = None if earlier is None else cagr(latest.get("simplified_cash"), earlier.get("simplified_cash"), 4)
    inputs = scenario_inputs(cash_cagr)
    latest_balance = document["cumulative"][-1]
    shares = latest_balance.get("shares")
    net_cash = latest_balance.get("net_cash")
    c0 = latest.get("simplified_cash")
    scenarios = {}
    if inputs and c0 and net_cash is not None and shares:
        for name, item in inputs.items():
            valued = value_equity(c0, item["g"], item["g_term"], item["r"], net_cash, shares)
            scenarios[name] = {**item, **(valued or {}), "valued": valued is not None}
    close = None
    price_date = None
    if price_payload and price_payload.get("records"):
        usable = [row for row in price_payload["records"] if str(row.get("日期", ""))[:10] <= "2026-12-04"]
        if usable:
            last = usable[-1]
            close = last.get("收盘")
            price_date = str(last.get("日期"))[:10]
    market_cap = None if close is None or not shares else close * shares
    base = scenarios.get("基准")
    reverse = None
    if base and base.get("valued") and market_cap is not None:
        reverse = solve_growth(c0, base["g_term"], base["r"], net_cash, shares, market_cap)
    equity = latest_balance.get("equity")
    minority = latest_balance.get("minority_equity")
    minority_ratio = None if not equity or minority is None else minority / equity
    theses = product_status(annual, document.get("segments", {}).get("product", []))
    theses = region_status(theses, document.get("segments", {}).get("region", []), annual)
    eps = latest.get("eps_basic")
    pe = None if close is None or eps is None or eps <= 0 else close / eps
    return {
        "method": "简化剩余现金折现加净现金。简化剩余现金 = 经营现金流 − 资本开支。",
        "fy": latest["fy"],
        "period_end": latest["period_end"],
        "c0": c0,
        "cash_cagr_5y": cash_cagr,
        "net_cash": net_cash,
        "shares": shares,
        "shares_date": latest_balance["period_end"],
        "net_cash_date": latest_balance["period_end"],
        "share_note": "股本和净现金取最新资产负债表。基期现金仍是最新完整财年。A股收盘价乘以含H股的实收资本，等于假设H股每股价格与A股相同。",
        "pe_note": "市盈率使用最新完整财年基本每股收益。该每股收益的加权股本早于最新资产负债表的总股本。",
        "minority_ratio": minority_ratio,
        "price": None if close is None else {"date": price_date, "close": close, "source": "02_原始资料/akshare/price.json"},
        "market_cap": market_cap,
        "pe_basic": pe,
        "scenarios": scenarios,
        "reverse_growth": reverse,
        "theses": theses,
    }


def main() -> None:
    document = json.loads(EXTRACT.read_text())
    price = json.loads(PRICE.read_text()) if PRICE.exists() else None
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(build_valuation(document, price), ensure_ascii=False, indent=2))
    print(OUT)


if __name__ == "__main__":
    main()
