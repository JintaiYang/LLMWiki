#!/usr/bin/env python3
"""Read the saved Eastmoney segment snapshot. Cumulative figures stay cumulative."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "segments.json"
OUT = ROOT / "02_原始资料" / "segments.json"
OVERSEAS = {"海外", "国外", "境外", "外销"}
DOMESTIC = {"国内", "中国"}


def parse_day(value) -> date:
    return datetime.fromisoformat(str(value)[:10]).date()


def ratio(value):
    if value is None:
        return None
    number = float(value)
    if number > 1.5:
        number /= 100
    return number


def main() -> None:
    rows = json.loads(RAW.read_text())["records"]
    parsed = []
    for row in rows:
        if not row.get("分类类型"):
            continue
        name = str(row["主营构成"])
        parsed.append({
            "period_end": parse_day(row["报告日期"]).isoformat(),
            "dimension": row["分类类型"],
            "name": name,
            "subtotal": name.startswith("其中"),
            "revenue": None if row.get("主营收入") is None else int(round(float(row["主营收入"]))),
            "revenue_share": ratio(row.get("收入比例")),
            "cost": None if row.get("主营成本") is None else int(round(float(row["主营成本"]))),
            "margin": ratio(row.get("毛利率")),
            "cumulative": True,
            "evidence_level": "medium",
            "source": "02_原始资料/AKShare/segments.json",
        })
    annual_region = {}
    for row in parsed:
        if row["dimension"] != "按地区分类" or not row["period_end"].endswith("-12-31"):
            continue
        bucket = annual_region.setdefault(row["period_end"], {})
        if row["name"] in OVERSEAS:
            bucket["overseas"] = row
        elif row["name"] in DOMESTIC:
            bucket["domestic"] = row
    series = []
    for period in sorted(annual_region):
        item = annual_region[period]
        overseas = item.get("overseas")
        domestic = item.get("domestic")
        if overseas is None:
            continue
        series.append({
            "fy": int(period[:4]),
            "period_end": period,
            "overseas_name": overseas["name"],
            "overseas_revenue": overseas["revenue"],
            "overseas_share": overseas["revenue_share"],
            "domestic_name": None if domestic is None else domestic["name"],
            "domestic_revenue": None if domestic is None else domestic["revenue"],
        })
    document = {"rows": parsed, "annual_region": series}
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"segments {len(parsed)} region-years {len(series)}")


if __name__ == "__main__":
    main()
