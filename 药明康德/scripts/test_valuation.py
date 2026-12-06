#!/usr/bin/env python3
"""Valuation identities, plus the saved Midea reverse check when a price exists."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valuation import solve_growth, value_equity

ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    raise SystemExit(message)


def identities() -> None:
    c0, net_cash, shares = 100.0, 20.0, 10.0
    base = value_equity(c0, 0.05, 0.025, 0.08, net_cash, shares)
    if base is None:
        fail("基准情景没有产出")
    explicit = sum(c0 * (1.05) ** year / (1.08) ** year for year in range(1, 11))
    if abs(base["explicit_pv"] - explicit) > 1e-6:
        fail("显式期现值不一致")
    terminal = c0 * (1.05) ** 10 * 1.025 / (0.08 - 0.025)
    if abs(base["terminal_value"] - terminal) > 1e-6:
        fail("终值公式不一致")
    year10 = c0 * (1.05) ** 10
    without_year10 = explicit - year10 / (1.08) ** 10
    if abs(base["explicit_pv"] - without_year10) < 1e-6:
        fail("第10年现金没有留在显式期")
    if value_equity(c0, 0.05, 0.08, 0.08, net_cash, shares) is not None:
        fail("折现率不大于永续增长时仍给出了价值")
    if value_equity(c0, 0.05, 0.025, 0.08, None, shares) is not None:
        fail("净现金缺失时仍给出了价值")
    solved = solve_growth(c0, 0.025, 0.08, net_cash, shares, base["equity_value"])
    back = value_equity(c0, solved, 0.025, 0.08, net_cash, shares)
    gap = abs(back["equity_value"] - base["equity_value"]) / base["equity_value"]
    if gap >= 0.001:
        fail(f"反向代回误差 {gap}")
    if solve_growth(c0, 0.025, 0.08, net_cash, shares, 1.0) is not None:
        fail("过低市值不应在区间内有解")


def saved() -> None:
    path = ROOT / "08_估值" / "valuation.json"
    if not path.exists():
        return
    document = json.loads(path.read_text())
    if not document["scenarios"]:
        if document["reverse_growth"]["a"] is not None or document["reverse_growth"]["h"] is not None:
            fail("没有情景时反向结果应为空")
        if document["cash_cagr_5y"] is not None:
            fail("负的起点仍算出了复合增速")
        return
    base = document["scenarios"]["基准"]
    result = base["result"]
    price = document["price"]
    if not price.get("a"):
        if document["reverse_growth"]["a"] is not None:
            fail("没有 A 股行情时反向结果应为空")
        return
    market = price["a"]["close"] * document["shares_end"]
    solved = document["reverse_growth"]["a"]
    if solved is None:
        print("A 股反向在区间内无解")
        return
    back = value_equity(document["c0"], solved, base["g_term"], base["r"], document["net_cash"], document["shares_end"])
    gap = abs(back["equity_value"] - market) / market
    if gap >= 0.001:
        fail(f"A 股反向代回误差 {gap}")
    if price.get("h") and (price.get("fx") or {}).get("hkd_cny"):
        h_market = price["h"]["close"] * price["fx"]["hkd_cny"] * document["shares_end"]
        h_solved = document["reverse_growth"]["h"]
        if h_solved is not None:
            h_back = value_equity(document["c0"], h_solved, base["g_term"], base["r"], document["net_cash"], document["shares_end"])
            h_gap = abs(h_back["equity_value"] - h_market) / h_market
            if h_gap >= 0.001:
                fail(f"H 股反向代回误差 {h_gap}")
    if not (base["r"] > base["g_term"]):
        fail("基准折现率没有大于永续增长")


if __name__ == "__main__":
    identities()
    saved()
    print("PASS valuation")
