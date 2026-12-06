#!/usr/bin/env python3
"""从 extract.json 和 valuation.json 生成迈瑞医疗研究台数据。不下载。"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
OUT = ROOT / "dashboard" / "data.json"

FLOWS = [
    "revenue", "cost", "gross_profit", "tax_surcharge", "selling", "admin", "rd", "finance",
    "operating_income", "pretax", "tax", "net_income", "net_income_parent", "cfo", "capex",
    "simplified_cash", "dividend_interest_paid",
]
STOCKS = [
    "assets", "liabilities", "equity", "cash", "trading_securities", "short_debt", "bonds",
    "long_debt", "current_portion", "net_cash", "contract_liab", "receivables", "inventory", "shares",
]
METRICS = [
    ("scale", "收入与利润", [
        ("revenue", "营业收入", "利润表", "flow"),
        ("gross_profit", "毛利", "营业收入 − 营业成本", "flow"),
        ("gross_margin", "毛利率", "毛利 / 营业收入", "ratio"),
        ("operating_income", "营业利润", "利润表", "flow"),
        ("operating_margin", "营业利润率", "营业利润 / 营业收入", "ratio"),
        ("net_income", "净利润", "合并净利润", "flow"),
        ("net_income_parent", "归母净利润", "归属于母公司所有者的净利润", "flow"),
        ("net_margin", "归母净利率", "归母净利润 / 营业收入", "ratio"),
        ("eps_basic", "基本每股收益", "元/股；单季不差分", "per_share"),
    ]),
    ("expense", "费用", [
        ("tax_surcharge", "税金及附加", "营业税金及附加", "flow"),
        ("selling", "销售费用", "利润表", "flow"),
        ("admin", "管理费用", "利润表", "flow"),
        ("rd", "研发费用", "利润表", "flow"),
        ("rd_ratio", "研发费用率", "研发费用 / 营业收入", "ratio"),
        ("finance", "财务费用", "利润表", "flow"),
    ]),
    ("device", "研发与回款", [
        ("rd_ratio", "研发费用率", "研发费用 / 当期收入", "ratio"),
        ("receivable_days", "应收近似天数", "期末应收账款 / 当期收入 × 365 或 90。年度和 TTM 用 365，单季用 90。不是年报周转天数", "days"),
        ("inventory_days", "存货近似天数", "期末存货 / 当期营业成本 × 365 或 90", "days"),
        ("receivables", "应收账款", "期末数。医院回款停在这里", "stock"),
        ("inventory", "存货", "期末数，设备与试剂没有拆开", "stock"),
    ]),
    ("cash", "现金流", [
        ("cfo", "经营现金流", "合并口径，不是自由现金流", "flow"),
        ("capex", "资本开支", "购建长期资产支付的现金", "flow"),
        ("simplified_cash", "简化剩余现金", "经营现金流 − 资本开支", "flow"),
        ("dividend_interest_paid", "分红与利息支付的现金", "含偿付利息，不是纯分红", "flow"),
    ]),
    ("balance", "资产负债", [
        ("assets", "资产", "期末数，不差分", "stock"),
        ("liabilities", "负债", "期末数，不差分", "stock"),
        ("equity", "所有者权益", "期末数，不差分", "stock"),
        ("net_cash", "净现金", "货币资金 + 交易性金融资产 − 短期借款 − 应付债券 − 长期借款", "stock"),
        ("cash", "货币资金", "期末数", "stock"),
        ("contract_liab", "合同负债", "期末数", "stock"),
        ("receivables", "应收账款", "期末数", "stock"),
        ("inventory", "存货", "期末数", "stock"),
    ]),
    ("return", "股本", [
        ("shares", "实收资本", "股，面值 1 元", "shares"),
        ("short_debt", "短期借款", "期末数", "stock"),
    ]),
]


def ratio(part, whole):
    if part is None or not whole:
        return None
    return part / whole


def annotate(values: dict, fp: str) -> dict:
    revenue = values.get("revenue")
    cost = values.get("cost")
    day_count = 365 if fp in {"FY", "TTM"} else 90
    values["gross_margin"] = ratio(values.get("gross_profit"), revenue)
    values["operating_margin"] = ratio(values.get("operating_income"), revenue)
    values["net_margin"] = ratio(values.get("net_income_parent"), revenue)
    values["rd_ratio"] = ratio(values.get("rd"), revenue)
    values["receivable_days"] = None if values.get("receivables") is None or not revenue else values["receivables"] / revenue * day_count
    values["inventory_days"] = None if values.get("inventory") is None or not cost else values["inventory"] / cost * day_count
    return values


def pack(row: dict, fp: str | None = None) -> dict:
    point = fp or row["fp"]
    values = {key: row.get(key) for key in FLOWS + STOCKS}
    values["eps_basic"] = None if point in {"Q2", "Q3", "Q4", "TTM"} and row.get("derived") else row.get("eps_basic")
    if point == "TTM":
        values["eps_basic"] = None
    return {
        "fy": row["fy"],
        "fp": point,
        "period_end": row["period_end"],
        "derived": row.get("derived", False),
        "values": annotate(values, point),
    }


def build_ttm(cumulative: list[dict]) -> list[dict]:
    by_end = {row["period_end"]: row for row in cumulative}
    rows = []
    for current in cumulative:
        end = current["period_end"]
        year = current["fy"]
        if current["fp"] == "FY":
            packed = pack(current, "TTM")
            packed["derived"] = False
            rows.append(packed)
            continue
        prior_fy = by_end.get(f"{year - 1}-12-31")
        prior_same = by_end.get(f"{year - 1}{end[4:]}")
        if prior_fy is None or prior_same is None:
            continue
        packed = pack(current, "TTM")
        for key in FLOWS:
            parts = [prior_fy.get(key), current.get(key), prior_same.get(key)]
            packed["values"][key] = None if any(part is None for part in parts) else prior_fy[key] + current[key] - prior_same[key]
        packed["values"]["eps_basic"] = None
        packed["derived"] = True
        annotate(packed["values"], "TTM")
        rows.append(packed)
    return rows


def annual_segments(kind: str) -> list[dict]:
    return [
        row for row in EXTRACT["segments"].get(kind) or []
        if str(row["period_end"]).endswith("12-31") and "补充" not in str(row["name"])
    ]


def main() -> None:
    annual = [pack(row, "FY") for row in EXTRACT["annual"]]
    quarters = [pack(row) for row in EXTRACT["quarters"]]
    groups, meta = [], {}
    for group_id, label, metrics in METRICS:
        keys = []
        for key, name, formula, kind in metrics:
            keys.append(key)
            meta[key] = {"label": name, "formula": formula, "kind": kind}
        groups.append({"id": group_id, "label": label, "metrics": keys})
    reports = sorted((ROOT / "02_原始资料" / "定期报告").glob(f"annual_{EXTRACT['annual'][-1]['fy']}_*.pdf"))
    quarter = sorted((ROOT / "02_原始资料" / "定期报告").glob("quarter_2026_*.pdf"))
    sources = [
        {"title": "新浪利润表快照", "file": "02_原始资料/akshare/sina_income.json"},
        {"title": "新浪资产负债表快照", "file": "02_原始资料/akshare/sina_balance.json"},
        {"title": "新浪现金流量表快照", "file": "02_原始资料/akshare/sina_cashflow.json"},
        {"title": "主营构成", "file": "02_原始资料/akshare/segments.json"},
        {"title": "抽取结果", "file": "02_原始资料/extract.json"},
        {"title": "腾讯日线", "file": "02_原始资料/akshare/price.json"},
        {"title": "新浪日线核对", "file": "02_原始资料/akshare/price_sina.json"},
        {"title": "估值结果", "file": "08_估值/valuation.json"},
    ]
    if reports:
        sources.append({"title": f"{EXTRACT['annual'][-1]['fy']}年年度报告", "file": str(reports[-1].relative_to(ROOT))})
    if quarter:
        sources.append({"title": "2026年季度报告", "file": str(quarter[-1].relative_to(ROOT))})
    payload = {
        "company": "迈瑞医疗",
        "ticker": "300760.SZ",
        "unit": "亿元",
        "as_of": "2026-12-06",
        "latest_annual": annual[-1]["period_end"],
        "latest": EXTRACT["cumulative"][-1]["period_end"],
        "modes": {"annual": annual, "quarter": quarters, "ttm": build_ttm(EXTRACT["cumulative"])},
        "groups": groups,
        "metrics": meta,
        "segments": {"product": annual_segments("product"), "region": annual_segments("region")},
        "valuation": {
            "c0": VAL["c0"],
            "c0_period": VAL["period_end"],
            "net_cash": VAL["net_cash"],
            "net_cash_date": VAL["net_cash_date"],
            "shares": VAL["shares"],
            "shares_date": VAL["shares_date"],
            "price": VAL["price"],
            "market_cap": VAL["market_cap"],
            "cash_cagr_5y": VAL["cash_cagr_5y"],
            "reverse_growth": VAL["reverse_growth"],
            "share_note": VAL["share_note"],
            "presets": {name: {"g": row["g"], "g_term": row["g_term"], "r": row["r"]} for name, row in VAL["scenarios"].items()},
            "published_per_share": {name: row.get("per_share") for name, row in VAL["scenarios"].items()},
        },
        "sources": sources,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False))
    print(f"annual {len(annual)} quarters {len(quarters)} ttm {len(payload['modes']['ttm'])}")


if __name__ == "__main__":
    main()
