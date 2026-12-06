"""三情景与反向估值。股权价值不含货币资金。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def clamp(x, lo, hi):
    return min(max(x, lo), hi)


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


PRESETS = {
    "pessimistic": {"g_term": 0.015, "r": 0.10, "pe": 12, "shift": -0.02, "lo": -0.05, "hi": 0.04},
    "base": {"g_term": 0.025, "r": 0.09, "pe": 18, "shift": 0.0, "lo": 0.0, "hi": 0.08},
    "optimistic": {"g_term": 0.030, "r": 0.08, "pe": 24, "shift": 0.02, "lo": 0.02, "hi": 0.12},
}


def ttm_parent(extract, latest_annual):
    if not latest_annual:
        return None
    year = int(latest_annual[:4])
    q3 = f"{year + 1}0930"
    prior_q3 = f"{year}0930"
    parts = [
        extract.get("annual", {}).get(latest_annual, {}).get("net_income_parent"),
        extract.get("ytd", {}).get(q3, {}).get("net_income_parent"),
        extract.get("ytd", {}).get(prior_q3, {}).get("net_income_parent"),
    ]
    if any(part is None for part in parts):
        return None
    return parts[0] + parts[1] - parts[2]


def market_block(price, shares, disclosure):
    a = (price or {}).get("a") or {}
    h = (price or {}).get("h") or {}
    fx = (price or {}).get("fx") or {}
    a_close, h_close, rate = a.get("close"), h.get("close"), fx.get("hkd_cny")
    a_count = (disclosure or {}).get("a_shares")
    h_count = (disclosure or {}).get("h_shares")
    h_cny = None if h_close is None or rate is None else h_close * rate
    return {
        "a_close": a_close,
        "a_date": a.get("date"),
        "h_close": h_close,
        "h_date": h.get("date"),
        "hkd_cny": rate,
        "fx_date": fx.get("date"),
        "h_cny": h_cny,
        "a_on_all_shares": None if a_close is None or not shares else a_close * shares,
        "h_on_all_shares_cny": None if h_cny is None or not shares else h_cny * shares,
        "sum_of_listings": None if None in (a_close, h_cny, a_count, h_count) else a_close * a_count + h_cny * h_count,
    }


def build_valuation(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed") and key.endswith("1231")}
    latest = max(annual) if annual else None
    row = annual.get(latest) or {}
    c0 = row.get("owner_cash")
    growth = cagr5(annual, latest) if latest else None
    shares = extract.get("shares_latest")
    eps = row.get("eps_basic")
    price = extract.get("price") or {}
    close = price.get("close")
    if close is None and price.get("a"):
        close = price["a"].get("close")
    market_cap = close * shares if close is not None and shares else None
    scenarios = {}
    for name, preset in PRESETS.items():
        g = None if growth is None else clamp(growth + preset["shift"], preset["lo"], preset["hi"])
        valued = value_equity(c0, g, preset["g_term"], preset["r"], shares)
        pe_value = eps * preset["pe"] if eps is not None and eps > 0 else None
        scenarios[name] = {
            "g": g, "g_term": preset["g_term"], "r": preset["r"], "pe": preset["pe"],
            "equity_value": valued["equity_value"], "per_share": valued["per_share"],
            "explicit_pv": valued["explicit_pv"], "terminal_pv": valued["terminal_pv"],
            "terminal_weight": None if not valued["equity_value"] else valued["terminal_pv"] / valued["equity_value"],
            "pe_value": pe_value,
        }
    base = scenarios["base"]
    if c0 is None or c0 <= 0:
        reverse = {"g": None, "status": "未知", "reason": "基期简化剩余现金不是正数"}
        reverse_h = {"g": None, "status": "未知", "reason": "基期简化剩余现金不是正数"}
    else:
        reverse = solve_growth(c0, base["g_term"], base["r"], shares, market_cap)
        h_cap = market_block(price, shares, extract.get("shares_disclosure")).get("h_on_all_shares_cny")
        reverse_h = solve_growth(c0, base["g_term"], base["r"], shares, h_cap)
    ttm = ttm_parent(extract, latest)
    markets = market_block(price, shares, extract.get("shares_disclosure"))
    pe_a = None if not ttm or not markets["a_on_all_shares"] else markets["a_on_all_shares"] / ttm
    pe_h = None if not ttm or not markets["h_on_all_shares_cny"] else markets["h_on_all_shares_cny"] / ttm
    return {
        "as_of": "2026-12-06",
        "latest": latest,
        "c0": c0,
        "cagr5": growth,
        "shares": shares,
        "shares_disclosure": extract.get("shares_disclosure"),
        "eps_basic": eps,
        "ttm_parent": ttm,
        "pe_a": pe_a,
        "pe_h": pe_h,
        "price": price or None,
        "market": markets,
        "market_cap": market_cap,
        "scenarios": scenarios,
        "reverse": reverse,
        "reverse_h": reverse_h,
        "model_note": "股权价值只含简化剩余现金的十年现值和终值现值，不加货币资金，也不扣有息负债。基期现金不是正数时不输出每股价值。",
    }


def main():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    payload = build_valuation(extract)
    out = ROOT / "08_估值" / "valuation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(payload["latest"], payload["cagr5"], payload["reverse"]["status"])


if __name__ == "__main__":
    main()
