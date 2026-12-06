#!/usr/bin/env python3
"""三情景与反向估值。增长率和折现率是假设，和已实现现金分开。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "02_原始资料" / "extract.json"
PRICE = ROOT / "02_原始资料" / "akshare" / "price.json"
OUT = ROOT / "08_估值" / "valuation.json"

OVERSEAS_KEYS = ("国际", "境外", "海外", "国外")
IVD_KEYS = ("体外诊断",)
CORE_KEYS = (("生命信息", "生命信息与支持"), ("体外诊断", "体外诊断"), ("医学影像", "医学影像"))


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


def annual_rows(rows: list[dict]) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        if not str(row.get("period_end", "")).endswith("12-31"):
            continue
        if str(row.get("name", "")).startswith("其中"):
            continue
        grouped.setdefault(int(row["fy"]), []).append(row)
    return grouped


def pick_named(rows: list[dict], keys: tuple[str, ...]) -> dict | None:
    chosen = [row for row in rows if any(key in str(row.get("name", "")) for key in keys)]
    if not chosen:
        return None
    return max(chosen, key=lambda row: row.get("revenue") or 0)


def series_from(grouped: dict[int, list[dict]], picker) -> dict[int, float | None]:
    output = {}
    for year, rows in grouped.items():
        match = picker(rows)
        output[year] = None if match is None else match.get("revenue")
    return output


def two_down(series: dict, latest: int) -> bool:
    return yoy(series, latest) is not None and yoy(series, latest) < 0 and yoy(series, latest - 1) is not None and yoy(series, latest - 1) < 0


def medical_status(annual: list[dict], segments: dict, governance: dict | None = None) -> dict:
    by_year = {int(row["fy"]): row for row in annual}
    latest = max(by_year)
    products = annual_rows(segments.get("product") or [])
    regions = annual_rows(segments.get("region") or [])
    revenue = {year: row.get("revenue") for year, row in by_year.items()}
    margin = {}
    rd_ratio = {}
    for year, row in by_year.items():
        if row.get("revenue"):
            if row.get("gross_profit") is not None:
                margin[year] = row["gross_profit"] / row["revenue"]
            if row.get("rd") is not None:
                rd_ratio[year] = row["rd"] / row["revenue"]
    result = {
        "as_of_fy": latest,
        "thresholds": {
            "overseas_note": "国际收入占比高于五年前且最新财年同比为正，记为部分验证。连续两年占比下降，或连续两年同比为负，记为已证伪。",
            "ivd_note": "体外诊断收入最新财年同比为正，且毛利率不低于五年前减 2 个百分点，记为部分验证。连续两个完整财年收入同比为负，记为已证伪。8% 与 2 个百分点是研究阈值，标为假设。",
            "rd_cash_note": "研发费用率不低于 8%、最新财年简化剩余现金为正、且三年收入复合增速不低于 5%，记为部分验证。简化剩余现金连续两年为负，或收入连续两年同比为负，或研发费用率连续两年低于 5%，记为已证伪。这些百分比是假设。",
        },
        "gross_margin": {str(year): margin.get(year) for year in sorted(by_year)},
        "rd_ratio": {str(year): rd_ratio.get(year) for year in sorted(by_year)},
        "propositions": {},
    }
    overseas_rows = {}
    overseas_name = None
    current_overseas = pick_named(regions.get(latest, []), OVERSEAS_KEYS)
    if current_overseas is not None:
        overseas_name = current_overseas["name"]
        for year, rows in regions.items():
            match = next((row for row in rows if row["name"] == overseas_name), None)
            overseas_rows[year] = None if match is None else match.get("revenue")
    overseas_share = {year: share_of(overseas_rows.get(year), revenue.get(year)) for year in by_year}
    base_year = earlier_year(sorted(year for year, value in overseas_share.items() if value is not None), latest, 5) if any(value is not None for value in overseas_share.values()) else None
    overseas_yoy = yoy(overseas_rows, latest) if overseas_rows else None
    share_down_two = (
        overseas_share.get(latest) is not None
        and overseas_share.get(latest - 1) is not None
        and overseas_share.get(latest - 2) is not None
        and overseas_share[latest] < overseas_share[latest - 1] < overseas_share[latest - 2]
    )
    if overseas_name is None:
        first = "待验证"
    elif share_down_two or two_down(overseas_rows, latest):
        first = "已证伪"
    elif base_year and overseas_share.get(latest) is not None and overseas_share.get(base_year) is not None and overseas_share[latest] > overseas_share[base_year] and overseas_yoy is not None and overseas_yoy > 0:
        first = "部分验证"
    else:
        first = "待验证"
    result["overseas_name"] = overseas_name
    result["overseas_share"] = {str(year): overseas_share.get(year) for year in sorted(by_year)}
    result["overseas_yoy"] = overseas_yoy
    result["overseas_base_year"] = base_year
    result["propositions"]["国际收入"] = first

    ivd_name = None
    ivd_rows = {}
    ivd_margin = {}
    current_ivd = pick_named(products.get(latest, []), IVD_KEYS)
    if current_ivd is not None:
        ivd_name = current_ivd["name"]
        for year, rows in products.items():
            match = next((row for row in rows if row["name"] == ivd_name), None)
            if match is None:
                continue
            ivd_rows[year] = match.get("revenue")
            ivd_margin[year] = match.get("margin")
    ivd_share = {year: share_of(ivd_rows.get(year), revenue.get(year)) for year in by_year}
    ivd_base = earlier_year(sorted(ivd_margin), latest, 5) if ivd_margin else None
    ivd_yoy = yoy(ivd_rows, latest) if ivd_rows else None
    if ivd_name is None:
        second = "待验证"
    elif two_down(ivd_rows, latest):
        second = "已证伪"
    elif ivd_yoy is not None and ivd_yoy > 0 and ivd_base and ivd_margin.get(latest) is not None and ivd_margin.get(ivd_base) is not None and ivd_margin[latest] >= ivd_margin[ivd_base] - 0.02:
        second = "部分验证"
    elif ivd_yoy is not None and ivd_yoy > 0 and (ivd_margin.get(latest) is None or ivd_base is None):
        second = "待验证"
    else:
        second = "待验证"
    result["ivd_name"] = ivd_name
    result["ivd_share"] = {str(year): ivd_share.get(year) for year in sorted(by_year)}
    result["ivd_margin"] = {str(year): ivd_margin.get(year) for year in sorted(by_year)}
    result["ivd_yoy"] = ivd_yoy
    result["ivd_base_year"] = ivd_base
    disclosed = ((governance or {}).get("disclosures") or {}).get("items") or {}
    ivd_disclosed = disclosed.get("体外诊断")
    reclass = ((governance or {}).get("disclosures") or {}).get("reclass")
    if ivd_disclosed:
        result["ivd_yoy_comparable"] = ivd_disclosed["yoy"]
    if reclass:
        result["classification_break"] = True
        result["ivd_yoy_note"] = "2025 年产线口径变更。年报可比同比只覆盖变更后的一年，五年毛利率和主营构成直接相减不用于证伪。"
        second = "待验证"
    result["propositions"]["体外诊断"] = second

    core = []
    for keys in CORE_KEYS:
        match = pick_named(products.get(latest, []), keys)
        if match is None:
            core.append({"key": keys[0], "name": None})
            continue
        prior_rows = products.get(latest - 1, [])
        prior = next((row for row in prior_rows if row["name"] == match["name"]), None)
        prior_revenue = None if prior is None else prior.get("revenue")
        change = None
        if match.get("revenue") is not None and prior_revenue not in (None, 0) and prior_revenue > 0:
            change = match["revenue"] / prior_revenue - 1
        core.append({
            "key": keys[0],
            "name": match["name"],
            "revenue": match.get("revenue"),
            "margin": match.get("margin"),
            "share": share_of(match.get("revenue"), revenue.get(latest)),
            "yoy": change,
        })
    result["core_lines"] = core

    cash = {year: row.get("simplified_cash") for year, row in by_year.items()}
    revenue_cagr = cagr(revenue.get(latest), revenue.get(latest - 3), 3)
    rd_low_two = rd_ratio.get(latest) is not None and rd_ratio.get(latest - 1) is not None and rd_ratio[latest] < 0.05 and rd_ratio[latest - 1] < 0.05
    cash_down_two = cash.get(latest) is not None and cash.get(latest - 1) is not None and cash[latest] < 0 and cash[latest - 1] < 0
    if cash_down_two or two_down(revenue, latest) or rd_low_two:
        third = "已证伪"
    elif rd_ratio.get(latest) is not None and rd_ratio[latest] >= 0.08 and cash.get(latest) is not None and cash[latest] > 0 and revenue_cagr is not None and revenue_cagr >= 0.05:
        third = "部分验证"
    else:
        third = "待验证"
    result["revenue_cagr_3y"] = revenue_cagr
    result["simplified_cash"] = {str(year): cash.get(year) for year in sorted(by_year)}
    result["propositions"]["研发与现金"] = third
    return result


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
    price_source = None
    if price_payload and price_payload.get("records"):
        usable = [row for row in price_payload["records"] if str(row.get("日期", ""))[:10] <= "2026-12-04"]
        if usable:
            last = usable[-1]
            close = last.get("收盘")
            price_date = str(last.get("日期"))[:10]
            price_source = (price_payload.get("params") or {}).get("function") or "02_原始资料/akshare/price.json"
    market_cap = None if close is None or not shares else close * shares
    base = scenarios.get("基准") or {}
    reverse = None
    if base.get("valued") and market_cap is not None:
        reverse = solve_growth(c0, base["g_term"], base["r"], net_cash, shares, market_cap)
    equity = latest_balance.get("equity")
    minority = latest_balance.get("minority_equity")
    minority_ratio = None if not equity or minority is None else minority / equity
    theses = medical_status(annual, document.get("segments") or {}, document.get("governance"))
    eps = latest.get("eps_basic")
    pe = None if close is None or eps is None or eps <= 0 else close / eps
    gdr = (document.get("governance") or {}).get("mentions_gdr")
    share_note = "股本和净现金取最新资产负债表。基期现金是最新完整财年的简化剩余现金。市值 = A 股收盘价 × 实收资本。"
    if gdr:
        share_note += " 年报文本出现全球存托凭证或 GDR。本库没有 GDR 行情，不把存托凭证价格混进市值。"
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
        "share_note": share_note,
        "pe_note": "市盈率使用最新完整财年基本每股收益，分母是该收益对应的加权股本，不一定等于最新资产负债表的实收资本。",
        "minority_ratio": minority_ratio,
        "price": None if close is None else {"date": price_date, "close": close, "source": price_source or "02_原始资料/akshare/price.json"},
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
