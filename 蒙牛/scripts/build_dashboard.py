"""只读 extract 与 valuation，写出 dashboard/data.json。"""
import json
from pathlib import Path

import common
import propositions

ROOT = Path(__file__).resolve().parents[1]
FLOW = [
    "revenue", "cost", "gross_profit", "selling", "admin", "other_income", "other_expense",
    "impairment", "operating_income", "interest_income", "finance", "associate", "joint_venture",
    "pretax", "tax", "net_income", "net_income_parent", "cfo", "capex", "dividend",
]
STOCK = ["cash", "assets", "liabilities", "equity", "equity_parent", "goodwill", "inventory", "receivables", "debt_total"]


def with_ratios(row):
    out = {field: row.get(field) for field in FLOW + STOCK}
    out["owner_cash"] = row.get("owner_cash")
    if out["owner_cash"] is None:
        out["owner_cash"] = common.owner_cash(out.get("cfo"), out.get("capex"))
    out["displayed"] = row.get("displayed", True)
    revenue = out.get("revenue")
    out["gross_margin"] = None if revenue is None or revenue <= 0 or out.get("gross_profit") is None else out["gross_profit"] / revenue
    out["selling_ratio"] = None if revenue is None or revenue <= 0 or out.get("selling") is None else out["selling"] / revenue
    return out


def build_ttm(extract):
    annual, ytd = extract["annual"], extract["ytd"]
    ttm = {}
    for period, source in list(annual.items()) + [(key, row) for key, row in ytd.items() if key.endswith("0630")]:
        if not source.get("displayed"):
            continue
        row = {}
        for field in FLOW:
            row[field] = common.ttm_flow(annual, ytd, period, field)
        for field in STOCK:
            row[field] = source.get(field)
        row["owner_cash"] = common.owner_cash(row.get("cfo"), row.get("capex"))
        row["displayed"] = True
        ttm[period] = with_ratios(row)
    return ttm


def build_payload(extract, valuation):
    latest_key = valuation["latest"]
    latest = extract["annual"][latest_key]
    structural = []
    if all(row.get("rd") is None for row in extract["annual"].values()):
        structural.append("研发费用")
    structural.append("税金及附加")
    return {
        "company": extract["company"],
        "ticker": extract["ticker"],
        "as_of": extract["as_of"],
        "latest_period": latest_key,
        "latest_display": {
            "revenue": common.yuan_to_yi(latest.get("revenue")),
            "net_income_parent": common.yuan_to_yi(latest.get("net_income_parent")),
            "cfo": common.yuan_to_yi(latest.get("cfo")),
        },
        "price": extract.get("price"),
        "fx": extract.get("fx"),
        "market_cap": valuation.get("market_cap"),
        "propositions": propositions.proposition_status(extract),
        "annual": {key: with_ratios(row) for key, row in extract["annual"].items()},
        "h1": {key: with_ratios(row) for key, row in extract["ytd"].items() if key.endswith("0630") and row.get("displayed")},
        "h2": {key: with_ratios(row) for key, row in extract["halves"].items() if key.endswith("H2") and row.get("displayed")},
        "ttm": build_ttm(extract),
        "segments": extract.get("segments") or {},
        "valuation": valuation,
        "structural_absent": structural,
        "sources": [
            {"title": "利润表快照", "href": "/evidence/02_原始资料/AKShare/20261206/em_income.json"},
            {"title": "资产负债表快照", "href": "/evidence/02_原始资料/AKShare/20261206/em_balance.json"},
            {"title": "现金流量表快照", "href": "/evidence/02_原始资料/AKShare/20261206/em_cashflow.json"},
            {"title": "行情与总股本", "href": "/evidence/02_原始资料/AKShare/20261206/a_history.json"},
            {"title": "港币汇率", "href": "/evidence/02_原始资料/AKShare/20261206/fx_hkd.json"},
            {"title": "2025年年报", "href": "/evidence/02_原始资料/定期报告/2026042703201_c.pdf"},
        ],
    }


def main():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    payload = build_payload(extract, valuation)
    out = ROOT / "dashboard" / "data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False))
    print("data", out.stat().st_size, payload["latest_display"])


if __name__ == "__main__":
    main()
