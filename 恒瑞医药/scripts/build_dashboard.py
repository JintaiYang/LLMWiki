"""只读 extract 与 valuation，写出 dashboard/data.json。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def latest_annual_source():
    path = ROOT / "02_原始资料" / "定期报告" / "reports.json"
    if not path.exists():
        return None
    items = []
    for item in json.loads(path.read_text()):
        title = item.get("title") or ""
        if "年度报告" in title and "半年度" not in title and item.get("pdf") and not item.get("error"):
            items.append(item)
    if not items:
        return None
    item = max(items, key=lambda row: row.get("date") or "")
    return {"title": item["title"], "href": "/evidence/" + item["pdf"]}


def build_payload(extract, valuation):
    latest_key = valuation["latest"]
    latest = dict(extract["annual"][latest_key])
    sources = [
        {"title": "利润表", "href": "/evidence/02_原始资料/AKShare/20261206/sina_income.json"},
        {"title": "资产负债表", "href": "/evidence/02_原始资料/AKShare/20261206/sina_balance.json"},
        {"title": "现金流量表", "href": "/evidence/02_原始资料/AKShare/20261206/sina_cashflow.json"},
    ]
    annual = latest_annual_source()
    if annual:
        sources.append(annual)
    return {
        "company": extract["company"],
        "ticker": extract["ticker"],
        "as_of": extract["as_of"],
        "latest_period": latest_key,
        "latest": {
            "revenue": latest.get("revenue"),
            "net_income_parent": latest.get("net_income_parent"),
            "cfo": latest.get("cfo"),
            "capex": latest.get("capex"),
            "owner_cash": latest.get("owner_cash"),
            "dividend": latest.get("dividend"),
            "shares": latest.get("shares"),
            "cash": latest.get("cash"),
            "rd": latest.get("rd"),
            "selling": latest.get("selling"),
            "gross_profit": latest.get("gross_profit"),
        },
        "annual": extract["annual"],
        "quarters": extract["quarters"],
        "ytd": extract["ytd"],
        "segments": extract["segments"],
        "innovative": extract.get("innovative") or {},
        "valuation": valuation,
        "sources": sources,
    }


def main():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    payload = build_payload(extract, valuation)
    out = ROOT / "dashboard" / "data.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False))
    print("data", out.stat().st_size)


if __name__ == "__main__":
    main()
