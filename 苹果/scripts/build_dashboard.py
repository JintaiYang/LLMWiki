#!/usr/bin/env python3
"""Build dashboard/data.json from the extract and valuation. Does not download data."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "sec" / "extract.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
OUT = ROOT / "dashboard" / "data.json"

FLOWS = [
    "revenue", "cost", "gross_profit", "rd", "sga", "operating_income", "pretax", "tax",
    "net_income", "cfo", "capex", "dividends", "buybacks", "sbc", "simplified_cash", "cash_after_sbc",
]
STOCKS = [
    "assets", "liabilities", "equity", "cash", "securities_current", "securities_noncurrent",
    "commercial_paper", "debt_current", "debt_long", "net_cash", "shares_end",
]
METRICS = [
    ("scale", "收入与利润", [
        ("revenue", "净销售额", "10-K 或 10-Q 收入", "flow"),
        ("gross_profit", "毛利", "报表毛利；缺失时用收入减成本", "flow"),
        ("gross_margin", "毛利率", "毛利 / 净销售额", "ratio"),
        ("operating_income", "经营利润", "OperatingIncomeLoss", "flow"),
        ("operating_margin", "经营利润率", "经营利润 / 净销售额", "ratio"),
        ("net_income", "净利润", "NetIncomeLoss", "flow"),
        ("net_margin", "净利率", "净利润 / 净销售额", "ratio"),
        ("eps_diluted", "稀释 EPS", "美元/股；第四季不差分", "per_share"),
    ]),
    ("expense", "费用", [
        ("rd", "研发费用", "ResearchAndDevelopmentExpense", "flow"),
        ("sga", "销售及管理费用", "SellingGeneralAndAdministrativeExpense", "flow"),
        ("rd_ratio", "研发费用率", "研发 / 净销售额", "ratio"),
        ("sga_ratio", "销售及管理费用率", "销售及管理费用 / 净销售额", "ratio"),
    ]),
    ("cash", "现金流", [
        ("cfo", "经营现金流", "不是自由现金流", "flow"),
        ("capex", "资本开支", "购建固定资产支付的现金", "flow"),
        ("simplified_cash", "简化股东现金", "经营现金流 − 资本开支", "flow"),
        ("sbc", "股份支付", "已在净利润扣除、在经营现金流加回", "flow"),
        ("cash_after_sbc", "扣股份支付后的现金", "简化股东现金 − 股份支付", "flow"),
    ]),
    ("balance", "资产负债", [
        ("assets", "资产", "期末数，不差分", "stock"),
        ("liabilities", "负债", "期末数，不差分", "stock"),
        ("equity", "股东权益", "期末数，不差分", "stock"),
        ("net_cash", "净现金", "现金和有价证券减去商业票据与长期债务", "stock"),
        ("cash", "现金及现金等价物", "期末数", "stock"),
    ]),
    ("return", "股东回报", [
        ("dividends", "分红", "现金流量表，取绝对值", "flow"),
        ("buybacks", "回购", "现金流量表，取绝对值", "flow"),
        ("shares_end", "期末股本", "股；拆股前后不可直接连增长率", "shares"),
    ]),
]


def ratio(part, whole):
    if part is None or not whole:
        return None
    return part / whole


def pack(row: dict) -> dict:
    values = {key: row.get(key) for key in FLOWS + STOCKS + ["eps_diluted"]}
    values["gross_margin"] = ratio(row.get("gross_profit"), row.get("revenue"))
    values["operating_margin"] = ratio(row.get("operating_income"), row.get("revenue"))
    values["net_margin"] = ratio(row.get("net_income"), row.get("revenue"))
    values["rd_ratio"] = ratio(row.get("rd"), row.get("revenue"))
    values["sga_ratio"] = ratio(row.get("sga"), row.get("revenue"))
    return {
        "fy": row["fy"],
        "fp": row["fp"],
        "period_end": row["period_end"],
        "period_start": row.get("period_start"),
        "derived": row.get("derived", False),
        "values": values,
    }


def span_days(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def build_ttm(quarters: list[dict]) -> list[dict]:
    rows = []
    ordered = sorted(quarters, key=lambda item: item["period_end"])
    for index, current in enumerate(ordered):
        if index < 3:
            continue
        window = ordered[index - 3:index + 1]
        days = span_days(window[0].get("period_start"), current["period_end"])
        if days is None or not 340 <= days <= 390:
            continue
        packed = pack(current)
        for key in FLOWS:
            parts = [item["values"].get(key) for item in window]
            packed["values"][key] = None if any(part is None for part in parts) else sum(parts)
        revenue = packed["values"]["revenue"]
        packed["values"]["gross_margin"] = ratio(packed["values"]["gross_profit"], revenue)
        packed["values"]["operating_margin"] = ratio(packed["values"]["operating_income"], revenue)
        packed["values"]["net_margin"] = ratio(packed["values"]["net_income"], revenue)
        packed["values"]["rd_ratio"] = ratio(packed["values"]["rd"], revenue)
        packed["values"]["sga_ratio"] = ratio(packed["values"]["sga"], revenue)
        packed["values"]["eps_diluted"] = None
        packed["derived"] = True
        rows.append(packed)
    return rows


def main() -> None:
    annual = [pack(row) for row in EXTRACT["annual"]]
    quarters = [pack(row) for row in EXTRACT["quarters"]]
    groups = []
    meta = {}
    for group_id, label, metrics in METRICS:
        keys = []
        for key, name, formula, kind in metrics:
            keys.append(key)
            meta[key] = {"label": name, "formula": formula, "kind": kind}
        groups.append({"id": group_id, "label": label, "metrics": keys})
    payload = {
        "company": "Apple Inc.",
        "ticker": "AAPL",
        "unit": "亿美元",
        "as_of": "2026-12-06",
        "latest": annual[-1]["period_end"],
        "modes": {"annual": annual, "quarter": quarters, "ttm": build_ttm(quarters)},
        "groups": groups,
        "metrics": meta,
        "segments": EXTRACT["segments"],
        "valuation": {
            "c0": VAL["c0"],
            "net_cash": VAL["net_cash"],
            "shares": VAL["shares"],
            "shares_date": VAL["shares_date"],
            "price": VAL["price"],
            "market_cap": VAL["market_cap"],
            "cash_cagr_5y": VAL["cash_cagr_5y"],
            "reverse_growth": VAL["reverse_growth"],
            "presets": {name: {"g": row["g"], "g_term": row["g_term"], "r": row["r"]} for name, row in VAL["scenarios"].items()},
            "published_per_share": {name: row["per_share"] for name, row in VAL["scenarios"].items()},
        },
        "sources": [
            {"title": "SEC companyfacts", "file": "02_原始资料/sec/raw/companyfacts.json"},
            {"title": "抽取结果", "file": "02_原始资料/sec/extract.json"},
            {"title": "2026 财年 10-K", "file": "02_原始资料/sec/raw/10k/2026-0000320193-26-000026.htm"},
            {"title": "Nasdaq 行情原始响应", "file": "02_原始资料/sec/raw/nasdaq-aapl-20261120-20261205.json"},
            {"title": "估值结果", "file": "08_估值/valuation.json"},
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False))
    print(f"annual {len(annual)} quarters {len(quarters)} ttm {len(payload['modes']['ttm'])}")


if __name__ == "__main__":
    main()
