#!/usr/bin/env python3
"""Valuation identities. The reverse-growth check uses the base case's own equity value."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valuation import solve_growth, value_equity


def main() -> None:
    c0, net_cash, shares = 100.0, 20.0, 10.0
    base = value_equity(c0, 0.05, 0.025, 0.08, net_cash, shares)
    if base is None:
        raise SystemExit("基准情景没有产出")
    explicit = sum(c0 * (1.05) ** year / (1.08) ** year for year in range(1, 11))
    if abs(base["explicit_pv"] - explicit) > 1e-6:
        raise SystemExit("显式期现值不一致")
    terminal = c0 * (1.05) ** 10 * 1.025 / (0.08 - 0.025)
    if abs(base["terminal_value"] - terminal) > 1e-6:
        raise SystemExit("终值公式不一致")
    year10 = c0 * (1.05) ** 10
    if abs(base["explicit_pv"] - (explicit - year10 / (1.08) ** 10)) < 1e-6:
        raise SystemExit("第10年现金没有留在显式期")
    if value_equity(c0, 0.05, 0.08, 0.08, net_cash, shares) is not None:
        raise SystemExit("折现率不大于永续增长时仍给出了价值")
    solved = solve_growth(c0, 0.025, 0.08, net_cash, shares, base["equity_value"])
    if solved is None:
        raise SystemExit("反向增速无解")
    back = value_equity(c0, solved, 0.025, 0.08, net_cash, shares)
    gap = abs(back["equity_value"] - base["equity_value"]) / base["equity_value"]
    if gap >= 0.001:
        raise SystemExit(f"反向代回误差 {gap}")
    if solve_growth(c0, 0.025, 0.08, net_cash, shares, 1.0) is not None:
        raise SystemExit("过低市值不应在区间内有解")
    print("PASS valuation identities")


if __name__ == "__main__":
    main()
