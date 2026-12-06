#!/usr/bin/env python3
"""Accounting identities for the Apple extract. Run from the vault: python3 scripts/test_extract.py"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sec_extract import RAW, extract_company

TOLERANCE_BALANCE = 5_000_000
TOLERANCE_GROSS = 1_000_000


def fail(message: str) -> None:
    raise SystemExit(message)


def latest_revenue_fact() -> int:
    usgaap = json.loads((RAW / "companyfacts.json").read_text())["facts"]["us-gaap"]
    rows = usgaap["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"]
    chosen = None
    for fact in rows:
        if fact.get("end") != "2026-09-26" or fact.get("form") not in {"10-K", "10-K/A"} or fact.get("fp") != "FY":
            continue
        if not fact.get("start"):
            continue
        span = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days
        if not 350 <= span <= 380:
            continue
        if chosen is None or fact["filed"] > chosen["filed"]:
            chosen = fact
    if chosen is None:
        fail("companyfacts 中没有 2026-09-26 的年度收入")
    return int(chosen["val"])


def main() -> None:
    document = extract_company()
    annual = {row["fy"]: row for row in document["annual"]}
    if 2026 not in annual:
        fail("缺少 2026 财年")
    if annual[2026]["revenue"] != latest_revenue_fact():
        fail(f"2026 收入 {annual[2026]['revenue']} 与 companyfacts 不一致")
    if annual[2026]["revenue"] == 0:
        fail("收入被写成了 0")
    for row in document["annual"]:
        if any(row.get(name) == 0 for name in ("revenue", "assets", "net_income") if name in row and row.get("assets") is not None):
            if row.get("revenue") == 0 or row.get("assets") == 0:
                fail(f"{row['fy']} 出现被填成 0 的主科目")
        if None in (row.get("assets"), row.get("liabilities"), row.get("equity")):
            fail(f"{row['fy']} 资产负债权益缺失")
        gap = abs(row["assets"] - row["liabilities"] - row["equity"])
        if gap > TOLERANCE_BALANCE:
            fail(f"{row['fy']} 资产负债权益差额 {gap}")
        if row.get("revenue") is None or row.get("cost") is None or row.get("gross_profit") is None:
            fail(f"{row['fy']} 收入、成本或毛利缺失")
        if abs((row["revenue"] - row["cost"]) - row["gross_profit"]) > TOLERANCE_GROSS:
            fail(f"{row['fy']} 毛利勾稽失败")
    quarters = document["quarters"]
    for fy, year in annual.items():
        parts = [row for row in quarters if row["fy"] == fy and row["fp"] in {"Q1", "Q2", "Q3", "Q4"} and row.get("revenue") is not None]
        if len(parts) != 4:
            continue
        total = sum(row["revenue"] for row in parts)
        if total != year["revenue"]:
            fail(f"{fy} 四季收入 {total} 不等于年度 {year['revenue']}")
        q4 = next(row for row in parts if row["fp"] == "Q4")
        if not q4["derived"]:
            fail(f"{fy} Q4 应标记为差分")
        if q4.get("assets") != year["assets"]:
            fail(f"{fy} Q4 资产与年末资产不一致")
        q3 = next(row for row in quarters if row["fy"] == fy and row["fp"] == "Q3")
        if q3.get("assets") is None:
            continue
        differenced = year["assets"] - q3["assets"]
        if q3["assets"] == differenced:
            fail(f"{fy} Q3 资产看起来被差分了")
    latest_product = document["segments"]["product"][-1]
    if latest_product["fy"] != annual[max(annual)]["fy"]:
        fail("产品拆分没有覆盖最新财年")
    if not latest_product.get("reconciled_to_revenue"):
        fail(f"最新产品拆分与收入不勾稽：{latest_product.get('parts_sum')} vs {annual[latest_product['fy']]['revenue']}")
    services = latest_product.get("services")
    if services is None or services <= 0:
        fail("最新财年服务收入缺失")
    geos = {row["fy"] for row in document["segments"]["geography"]}
    if 2026 not in geos or 2016 not in geos:
        fail(f"地区拆分年份不完整：{sorted(geos)}")
    q2 = next(row for row in quarters if row["fy"] == 2026 and row["fp"] == "Q2")
    if q2.get("cfo") != 28_702_000_000:
        fail(f"2026 Q2 经营现金流应由半年累计减去第一季，实际 {q2.get('cfo')}")
    cfo_quarters = [row.get("cfo") for row in quarters if row["fy"] == 2026]
    if None in cfo_quarters or sum(cfo_quarters) != annual[2026]["cfo"]:
        fail(f"2026 四季经营现金流没有加总到全年：{cfo_quarters}")
    q1 = next(row for row in quarters if row["fy"] == 2016 and row["fp"] == "Q1")
    if q1["period_end"] == annual[2016]["period_end"] or q1.get("revenue") is None:
        fail(f"2016 Q1 期间错误：{q1['period_end']} revenue={q1.get('revenue')}")
    for row in document["segments"]["product"]:
        if row.get("wearables") is not None and row.get("other_products") is not None:
            fail(f"{row['fy']} 同时保留了可穿戴和 Other Products")
        if not row.get("reconciled_to_revenue"):
            fail(f"{row['fy']} 产品拆分未与收入勾稽")
    print("PASS extract identities")
    print(f"FY{annual[2026]['fy']} revenue={annual[2026]['revenue']} net_income={annual[2026]['net_income']} cfo={annual[2026]['cfo']}")


if __name__ == "__main__":
    main()
