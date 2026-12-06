#!/usr/bin/env python3
"""把已落盘的三表、行情和周期读数收成茅台式研究台数据。不访问网络。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "akshare"
OUT = ROOT / "dashboard" / "data.json"

FIELDS = [
    "revenue", "cost", "gross_profit", "tax_surcharge", "selling", "admin", "rd", "finance",
    "operating_income", "pretax", "tax", "net_income", "net_income_parent",
    "minority_pnl", "cfo", "capex", "simplified_cash", "cash", "trading_securities",
    "assets", "liabilities", "equity_parent", "interest_debt", "net_debt",
    "inventory", "fixed_assets", "productive_bio",
]


def yi(value):
    if value is None:
        return None
    return round(value / 1e8, 2)


def pack(row: dict) -> dict:
    item = {"id": row["period_end"].replace("-", ""), "period_end": row["period_end"], "fy": row["fy"], "fp": row["fp"]}
    for key in FIELDS:
        item[key] = yi(row.get(key))
    revenue = item["revenue"]
    item["gross_margin"] = round(item["gross_profit"] / revenue * 100, 1) if revenue not in (None, 0) and item["gross_profit"] is not None else None
    item["net_margin"] = round(item["net_income_parent"] / revenue * 100, 1) if revenue not in (None, 0) and item["net_income_parent"] is not None else None
    return item


def monthly_prices() -> list[dict]:
    buckets: dict[str, list[float]] = {}
    for row in json.loads((RAW / "hog_price_index.json").read_text())["records"]:
        day = str(row.get("日期") or "")[:10]
        price = row.get("成交均价")
        if not day or not price:
            continue
        buckets.setdefault(day[:7], []).append(float(price))
    return [{"month": month, "price": round(sum(values) / len(values), 2)} for month, values in sorted(buckets.items()) if month >= "2018-01"]


def segments() -> list[dict]:
    payload = json.loads((RAW / "segments.json").read_text())
    rows = []
    for row in payload.get("records") or []:
        end = str(row.get("报告日期") or "")[:10]
        if end not in {"2024-12-31", "2025-12-31", "2026-06-30"} or row.get("分类类型") != "按产品分类":
            continue
        name = row.get("主营构成") or ""
        if "抵消" in name or "补充" in name:
            continue
        revenue = row.get("主营收入")
        margin = row.get("毛利率")
        rows.append({
            "period_end": end,
            "name": name,
            "revenue": None if revenue is None else round(float(revenue) / 1e8, 2),
            "margin": None if margin is None else round(float(margin) * 100, 1),
        })
    return rows


def competition(extract: dict) -> dict:
    peer_tables: dict[str, dict] = {}
    for row in extract.get("peers") or []:
        year = int(str(row["period_end"])[:4])
        if year < 2018 or year > 2025:
            continue
        peer_tables.setdefault(row["company"], {})[year] = {
            "revenue": round(row["revenue"] / 1e8, 1) if row.get("revenue") is not None else None,
            "parent": round(row["net_income_parent"] / 1e8, 1) if row.get("net_income_parent") is not None else None,
        }
    muyuan = {}
    for row in extract["cumulative"]:
        if row["fp"] == "FY" and 2018 <= row["fy"] <= 2025:
            muyuan[row["fy"]] = {"revenue": yi(row.get("revenue")), "parent": yi(row.get("net_income_parent"))}
    years = list(range(2018, 2026))

    def points(table: dict) -> list[dict]:
        return [{"year": year, **table.get(year, {"revenue": None, "parent": None})} for year in years]

    return {
        "years": years,
        "companies": [
            {"name": "牧原", "model": "自繁自养", "note": "重资产，成本在集团内部", "points": points(muyuan)},
            {"name": "温氏", "model": "公司+农户", "note": "代养把一部分周期留在农户侧", "points": points(peer_tables.get("温氏股份", {}))},
            {"name": "新希望", "model": "饲料加养殖", "note": "饲料收入摊薄养猪利润弹性", "points": points(peer_tables.get("新希望", {}))},
        ],
        "shares": [
            {"label": "牧原商品猪占全国出栏", "value": "10.8%", "note": "2025 年 7,798 万头 / 71,973 万头"},
            {"label": "规模以上屠宰占比", "value": "48.07%", "note": "2024 年，年报转引农业农村部"},
            {"label": "上市公司合计出栏", "value": "20.5%", "note": "2023 年报所引，约 20.53%"},
        ],
    }


def main() -> None:
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    payload = {
        "as_of": "2026-12-06",
        "company": "牧原食品集团股份有限公司",
        "ticker": "002714.SZ",
        "h_ticker": "02714.HK",
        "cumulative": [pack(row) for row in extract["cumulative"] if row["fy"] >= 2016],
        "quarters": [pack(row) for row in extract["quarters"] if row["fy"] >= 2018 and row.get("revenue") is not None],
        "price_monthly": monthly_prices(),
        "sows": [
            {"label": "2022年末", "sows": 4390},
            {"label": "2023年末", "sows": 4142},
            {"label": "2024年末", "sows": 4078},
            {"label": "2025年末", "sows": 3961},
            {"label": "2026Q2", "sows": 3780},
            {"label": "2026Q3", "sows": 3602},
        ],
        "bands": {"normal": 3750, "green_low": 3450, "green_high": 3862.5},
        "company_month_2026": [
            {"month": "01", "volume": 700.9, "price": 12.57, "revenue": 105.66},
            {"month": "02", "volume": 460.3, "price": 11.59, "revenue": 64.05},
            {"month": "03", "volume": 675.1, "price": 9.91, "revenue": 86.06},
            {"month": "04", "volume": 714.3, "price": 9.45, "revenue": 85.03},
            {"month": "05", "volume": 688.3, "price": 9.80, "revenue": 85.65},
            {"month": "06", "volume": 622.7, "price": 9.69, "revenue": 75.00},
            {"month": "07", "volume": 666.1, "price": 10.64, "revenue": 88.97},
            {"month": "08", "volume": 703.0, "price": 10.30, "revenue": 92.54},
            {"month": "09", "volume": 642.3, "price": 10.36, "revenue": 85.20},
            {"month": "10", "volume": 591.3, "price": 9.64, "revenue": 72.53},
        ],
        "segments": segments(),
        "competition": competition(extract),
        "valuation": {
            "a_price": valuation["a_close_cny"],
            "h_price": valuation["h_close_hkd"],
            "fx": valuation["hkd_cny"],
            "equity_yi": round(valuation["equity_value"] / 1e8, 1),
            "pb": valuation["pb"],
            "net_debt_yi": round(valuation["net_debt"] / 1e8, 1),
            "implied": {k: round(v / 1e8, 1) for k, v in valuation["implied_profit"].items()},
        },
        "sources": [
            {"title": "更正后三季报", "file": "02_原始资料/定期报告/quarter_2026_Q3_1225706704.pdf", "note": "2026-12-04 · 未经审计"},
            {"title": "2025 年年度报告", "file": "02_原始资料/定期报告/annual_2025_FY_1225042507.pdf", "note": "出栏与完全成本"},
            {"title": "2026 年 10 月销售简报", "file": "02_原始资料/销售简报/sales_2026_2026年10月份销售简报_1225660101.pdf", "note": "月度销量与均价"},
            {"title": "统计局三季度解读", "file": "02_原始资料/官方/nbs_2026q3_livestock.html", "note": "能繁母猪 3602 万头"},
            {"title": "产能调控方案", "file": "02_原始资料/官方/mara_2026_capacity_plan.html", "note": "正常保有量 3750 万头"},
            {"title": "新浪三表快照", "file": "02_原始资料/extract.json", "note": "勾稽通过后的计算底账"},
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"cumulative {len(payload['cumulative'])} quarters {len(payload['quarters'])} prices {len(payload['price_monthly'])}")


if __name__ == "__main__":
    main()
