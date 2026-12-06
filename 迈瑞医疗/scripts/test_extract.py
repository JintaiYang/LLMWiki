#!/usr/bin/env python3
"""三表勾稽。资产、负债、权益差额不超过 1 万元；毛利等于收入减成本。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_financials import OUT, main as build

TOLERANCE = 10_000


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    build()
    document = json.loads(OUT.read_text())
    annual = {row["fy"]: row for row in document["annual"]}
    if not annual:
        fail("没有年度行")
    for row in document["annual"]:
        if row.get("revenue") in (None, 0) or row.get("assets") in (None, 0):
            fail(f"{row['fy']} 收入或资产缺失，或被写成 0")
        if None in (row.get("assets"), row.get("liabilities"), row.get("equity")):
            fail(f"{row['fy']} 资产负债权益缺失")
        gap = abs(row["assets"] - row["liabilities"] - row["equity"])
        if gap > TOLERANCE:
            fail(f"{row['fy']} 资产负债权益差额 {gap}")
        if None in (row.get("revenue"), row.get("cost"), row.get("gross_profit")):
            fail(f"{row['fy']} 收入、成本或毛利缺失")
        if abs((row["revenue"] - row["cost"]) - row["gross_profit"]) > TOLERANCE:
            fail(f"{row['fy']} 毛利勾稽失败")
        if row.get("receivables") == 0 and row["revenue"] > 1_000_000_000:
            fail(f"{row['fy']} 应收账款被写成 0")
    for year, row in annual.items():
        parts = [item for item in document["quarters"] if item["fy"] == year and item["fp"] in {"Q1", "Q2", "Q3", "Q4"} and item.get("revenue") is not None]
        if len(parts) != 4:
            continue
        total = sum(item["revenue"] for item in parts)
        if abs(total - row["revenue"]) > TOLERANCE:
            fail(f"{year} 四季收入 {total} 不等于年度 {row['revenue']}")
        q4 = next(item for item in parts if item["fp"] == "Q4")
        if not q4["derived"]:
            fail(f"{year} Q4 应标记为差分")
        if q4.get("assets") != row["assets"]:
            fail(f"{year} Q4 资产应等于年末资产")
        q3 = next(item for item in document["quarters"] if item["fy"] == year and item["fp"] == "Q3")
        if q3.get("assets") is not None and q4["assets"] == row["assets"] - q3["assets"]:
            fail(f"{year} Q4 资产看起来被差分了")
    latest = document["annual"][-1]
    if latest.get("net_cash") is None:
        fail("最新财年净现金为空")
    ivd = [row for row in document["segments"]["product"] if row["fy"] == latest["fy"] and "体外诊断" in row["name"] and str(row["period_end"]).endswith("12-31")]
    if not ivd or ivd[0].get("revenue") in (None, 0):
        fail("最新财年没有体外诊断收入")
    if ivd[0].get("source_level") != "high" or ivd[0].get("comparable_yoy") is None:
        fail("体外诊断收入没有对上 2025 年报可比口径")
    overseas = [row for row in document["segments"]["region"] if row["fy"] == latest["fy"] and row["name"] == "境外"]
    if not overseas or overseas[0].get("revenue") in (None, 0):
        fail("最新财年没有境外收入")
    print("PASS extract identities")


if __name__ == "__main__":
    main()
