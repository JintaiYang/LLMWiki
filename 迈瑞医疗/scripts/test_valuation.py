#!/usr/bin/env python3
"""估值恒等式。反向增速代回后，股权价值应回到目标市值。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from valuation import solve_growth, value_equity

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    c0, net_cash, shares = 100.0, 20.0, 10.0
    base = value_equity(c0, 0.05, 0.03, 0.09, net_cash, shares)
    if base is None:
        raise SystemExit("基准情景没有产出")
    if not 0.09 > 0.03:
        raise SystemExit("基准折现率没有大于永续增长")
    explicit = sum(c0 * (1.05) ** year / (1.09) ** year for year in range(1, 11))
    if abs(base["explicit_pv"] - explicit) > 1e-6:
        raise SystemExit("显式期现值不一致")
    terminal = c0 * (1.05) ** 10 * 1.03 / (0.09 - 0.03)
    if abs(base["terminal_value"] - terminal) > 1e-6:
        raise SystemExit("终值公式不一致")
    year10_pv = c0 * (1.05) ** 10 / (1.09) ** 10
    if abs(base["explicit_pv"] - (explicit - year10_pv)) < 1e-6:
        raise SystemExit("第10年现金没有留在显式期")
    if value_equity(c0, 0.05, 0.09, 0.09, net_cash, shares) is not None:
        raise SystemExit("折现率不大于永续增长时仍给出了价值")
    solved = solve_growth(c0, 0.03, 0.09, net_cash, shares, base["equity_value"])
    if solved is None:
        raise SystemExit("反向增速无解")
    back = value_equity(c0, solved, 0.03, 0.09, net_cash, shares)
    gap = abs(back["equity_value"] - base["equity_value"]) / base["equity_value"]
    if gap >= 0.001:
        raise SystemExit(f"反向代回误差 {gap}")
    valuation_path = ROOT / "08_估值" / "valuation.json"
    if valuation_path.exists():
        valuation = json.loads(valuation_path.read_text())
        if valuation.get("price") is None:
            if valuation.get("reverse_growth") is not None:
                raise SystemExit("没有行情时反向结果应为未知")
        else:
            scenario = valuation["scenarios"]["基准"]
            solved_live = solve_growth(valuation["c0"], scenario["g_term"], scenario["r"], valuation["net_cash"], valuation["shares"], valuation["market_cap"])
            restored = value_equity(valuation["c0"], solved_live, scenario["g_term"], scenario["r"], valuation["net_cash"], valuation["shares"])
            live_gap = abs(restored["equity_value"] - valuation["market_cap"]) / valuation["market_cap"]
            if live_gap >= 0.001:
                raise SystemExit(f"行情反向代回误差 {live_gap}")
        for name in ("国际收入", "体外诊断", "研发与现金"):
            if name not in valuation["theses"]["propositions"]:
                raise SystemExit(f"缺少命题 {name}")
            if valuation["theses"]["propositions"][name] not in {"待验证", "部分验证", "已证伪"}:
                raise SystemExit(f"{name} 状态越界")
    print("PASS valuation identities")


if __name__ == "__main__":
    main()
