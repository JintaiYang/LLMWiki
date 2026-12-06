"""三情景与反向估值。股权价值不含现金及等价物。"""
import json
from pathlib import Path

import common

ROOT = Path(__file__).resolve().parents[1]
PRESETS = {
    "pessimistic": {"g_term": 0.010, "r": 0.10, "pe": 12, "shift": -0.02, "lo": -0.08, "hi": 0.02},
    "base": {"g_term": 0.020, "r": 0.09, "pe": 16, "shift": 0.0, "lo": -0.02, "hi": 0.06},
    "optimistic": {"g_term": 0.025, "r": 0.08, "pe": 22, "shift": 0.02, "lo": 0.00, "hi": 0.10},
}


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
    if not current.get("displayed") or not previous.get("displayed"):
        return None
    c0, c1 = current.get("owner_cash"), previous.get("owner_cash")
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


def build_valuation(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed") and key.endswith("1231")}
    latest = max(annual) if annual else None
    row = annual.get(latest) or {}
    c0 = row.get("owner_cash")
    growth = cagr5(annual, latest) if latest else None
    weighted = None if latest is None else row.get("shares")
    price = extract.get("price") or {}
    issued = price.get("issued_shares")
    shares = issued or weighted
    shares_basis = "行情日总股本" if issued else ("加权平均股数" if weighted else None)
    eps = row.get("eps_basic")
    fx = extract.get("fx") or {}
    close = price.get("close")
    fx_rate = fx.get("cny_per_hkd")
    market_cap = common.market_cap_cny(close, shares, fx_rate)
    scenarios = {}
    for name, preset in PRESETS.items():
        g = None if growth is None else clamp(growth + preset["shift"], preset["lo"], preset["hi"])
        valued = value_equity(c0, g, preset["g_term"], preset["r"], shares)
        pe_value = eps * preset["pe"] if eps is not None and eps > 0 else None
        price_cny = None if close is None or fx_rate is None else close * fx_rate
        margin = None
        if valued["per_share"] is not None and price_cny:
            margin = valued["per_share"] / price_cny - 1
        scenarios[name] = {
            "g": g,
            "g_term": preset["g_term"],
            "r": preset["r"],
            "pe": preset["pe"],
            "equity_value": valued["equity_value"],
            "per_share": valued["per_share"],
            "explicit_pv": valued["explicit_pv"],
            "terminal_pv": valued["terminal_pv"],
            "pe_value": pe_value,
            "margin": margin,
        }
    base = scenarios["base"]
    reverse = solve_growth(c0, base["g_term"], base["r"], shares, market_cap)
    return {
        "as_of": "2026-12-06",
        "latest": latest,
        "c0": c0,
        "cagr5": growth,
        "shares": shares,
        "shares_basis": shares_basis,
        "weighted_shares": weighted,
        "eps_basic": eps,
        "price": price or None,
        "fx": fx or None,
        "market_cap": market_cap,
        "scenarios": scenarios,
        "reverse": reverse,
        "cash_excluded": row.get("cash"),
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
