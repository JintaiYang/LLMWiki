#!/usr/bin/env python3
"""Read the saved Eastmoney segment snapshot. Cumulative figures stay cumulative."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "segments.json"
OUT = ROOT / "02_原始资料" / "segments.json"
OVERSEAS = {"海外", "国外", "境外", "外销"}
DOMESTIC = {"国内", "中国", "境内"}


def parse_day(value) -> str:
    return datetime.fromisoformat(str(value)[:10]).date().isoformat()


def ratio(value):
    if value is None:
        return None
    number = float(value)
    if number > 1.5:
        number /= 100
    return number


def canonical(name: str) -> str:
    base = name.split("(")[0].strip()
    if base in {"其他", "其他业务", "其他(补充)"}:
        return "其他业务"
    return base


def main() -> None:
    rows = json.loads(RAW.read_text())["records"]
    parsed = []
    seen = set()
    for row in rows:
        dimension = row.get("分类类型")
        if not dimension:
            continue
        name = canonical(str(row["主营构成"]))
        period = parse_day(row["报告日期"])
        key = (period, dimension, name)
        if key in seen:
            continue
        seen.add(key)
        parsed.append({
            "period_end": period,
            "dimension": dimension,
            "name": name,
            "raw_name": str(row["主营构成"]),
            "subtotal": name.startswith("其中"),
            "discontinued": name == "终止经营业务",
            "revenue": None if row.get("主营收入") is None else int(round(float(row["主营收入"]))),
            "revenue_share": ratio(row.get("收入比例")),
            "cost": None if row.get("主营成本") is None else int(round(float(row["主营成本"]))),
            "margin": ratio(row.get("毛利率")),
            "cumulative": True,
            "evidence_level": "medium",
            "source": "02_原始资料/AKShare/segments.json",
            "restatement_note": "快照按披露当时的分类保存，未按以后年度的终止经营重述回改",
        })
    annual_region = {}
    for row in parsed:
        if row["dimension"] != "按地区分类" or not row["period_end"].endswith("-12-31"):
            continue
        if row["discontinued"] or row["name"] not in OVERSEAS | DOMESTIC:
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
