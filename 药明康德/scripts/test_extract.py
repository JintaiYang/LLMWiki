#!/usr/bin/env python3
"""Reconciliation checks for the WuXi AppTec extract."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from display import yoy

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    annual = {row["fy"]: row for row in EXTRACT["annual"]}
    cumulative = {row["period_end"]: row for row in EXTRACT["cumulative"]}
    quarters = EXTRACT["quarters"]
    if not annual:
        fail("没有年度数据")
    for row in EXTRACT["annual"] + EXTRACT["cumulative"]:
        gap = row.get("balance_gap")
        if gap is not None and abs(gap) > 5_000_000:
            fail(f"{row['period_end']} 资产负债勾稽差 {gap}")
        if row.get("revenue") is not None and row.get("cost") is not None:
            if abs(row["gross_profit"] - (row["revenue"] - row["cost"])) > 1_000_000:
                fail(f"{row['period_end']} 毛利不等于收入减成本")
        if row.get("revenue") is None and row.get("revenue") == 0:
            fail("缺失收入被写成 0")
    if annual[2024]["bonds"] is not None or annual[2024]["net_cash"] is not None:
        fail("2024 年应付债券缺失时净现金应为空")
    if annual[2024]["bonds"] == 0:
        fail("2024 年缺失被写成 0")
    if annual[2025]["bonds"] != 0 or annual[2025]["net_cash"] is None:
        fail("2025 年应付债券应按年报记 0，净现金应能计算")
    if yoy(10, -1) is not None or yoy(10, 0) is not None:
        fail("负基数或零基数仍计算了同比")
    by_quarter = {}
    for row in quarters:
        by_quarter[(row["fy"], row["fp"])] = row
    for year, row in annual.items():
        parts = [by_quarter.get((year, fp)) for fp in ("Q1", "Q2", "Q3", "Q4")]
        if any(part is None or part.get("revenue") is None for part in parts):
            continue
        total = sum(part["revenue"] for part in parts)
        if abs(total - row["revenue"]) > 1_000_000:
            fail(f"{year} 单季收入加总 {total} 不等于年度 {row['revenue']}")
        q2 = by_quarter[(year, "Q2")]
        h1 = cumulative.get(f"{year}-06-30")
        q1 = cumulative.get(f"{year}-03-31")
        if h1 is None or q1 is None or h1.get("assets") is None or q1.get("assets") is None or q2.get("assets") is None:
            continue
        if q2["assets"] != h1["assets"]:
            fail(f"{year} 二季度资产不是期末余额")
        differenced = h1["assets"] - q1["assets"]
        if abs(q2["assets"] - differenced) <= 1_000_000:
            fail(f"{year} 二季度资产看起来做了差分")
    print("PASS extract")


if __name__ == "__main__":
    main()
