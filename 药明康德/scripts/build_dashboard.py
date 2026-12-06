#!/usr/bin/env python3
"""Build dashboard/data.json. Does not download data."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
SEGMENTS = json.loads((ROOT / "02_原始资料" / "segments.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
OPERATING = json.loads((ROOT / "02_原始资料" / "operating.json").read_text())
OUT = ROOT / "dashboard" / "data.json"

FLOWS = [
    "revenue", "cost", "gross_profit", "selling", "admin", "rd", "finance_expense",
    "operating_income", "pretax", "tax", "net_income", "parent_net_income",
    "cfo", "capex", "simplified_cash", "investment_income", "discontinued_net_income",
]
STOCKS = [
    "assets", "liabilities", "equity", "parent_equity", "cash", "trading_financial_assets",
    "short_debt", "debt_current", "long_debt", "bonds", "net_cash", "shares_end",
    "receivables", "inventory", "contract_liabilities",
]
GROUPS = [
    ("scale", "收入与利润", [
        ("revenue", "营业收入", "合并利润表，含终止经营", "flow"),
        ("gross_profit", "毛利", "营业收入减营业成本", "flow"),
        ("gross_margin", "毛利率", "毛利 / 营业收入", "ratio"),
        ("operating_income", "营业利润", "合并利润表", "flow"),
        ("parent_net_income", "归母净利润", "含投资收益和终止经营", "flow"),
        ("net_income", "净利润", "合并净利润", "flow"),
        ("net_margin", "归母净利率", "归母净利润 / 营业收入", "ratio"),
        ("investment_income", "投资收益", "出售股权会进这个科目", "flow"),
        ("discontinued_net_income", "终止经营净利润", "不是持续经营利润", "flow"),
    ]),
    ("expense", "费用", [
        ("selling", "销售费用", "合并利润表", "flow"),
        ("admin", "管理费用", "合并利润表", "flow"),
        ("rd", "研发费用", "合并利润表，服务成本里的研发不在这里", "flow"),
        ("finance_expense", "财务费用", "合并利润表", "flow"),
    ]),
    ("cash", "现金流", [
        ("cfo", "经营现金流", "不是自由现金流", "flow"),
        ("capex", "资本开支", "购建长期资产支付的现金", "flow"),
        ("simplified_cash", "合并简化剩余现金", "经营现金流减资本开支", "flow"),
    ]),
    ("balance", "资产负债", [
        ("assets", "资产", "期末数", "stock"),
        ("liabilities", "负债", "期末数", "stock"),
        ("equity", "股东权益", "期末数", "stock"),
        ("net_cash", "净现金", "货币资金加交易性金融资产减有息债务", "stock"),
        ("cash", "货币资金", "期末数", "stock"),
        ("receivables", "应收账款", "期末数", "stock"),
        ("inventory", "存货", "期末数", "stock"),
        ("contract_liabilities", "合同负债", "预收款，不是在手订单", "stock"),
    ]),
    ("return", "股东回报", [
        ("shares_end", "期末股本", "实收资本", "shares"),
    ]),
]


def ratio(part, whole):
    if part is None or not whole:
        return None
    return part / whole


def pack(row: dict, fp: str | None = None) -> dict:
    values = {key: row.get(key) for key in FLOWS + STOCKS}
    values["gross_margin"] = ratio(row.get("gross_profit"), row.get("revenue"))
    values["net_margin"] = ratio(row.get("parent_net_income"), row.get("revenue"))
    return {
        "fy": row["fy"],
        "fp": fp or row["fp"],
        "period_end": row["period_end"],
        "derived": row.get("derived", False),
        "values": values,
    }


def build_ttm() -> list[dict]:
    cumulative = {row["period_end"]: row for row in EXTRACT["cumulative"]}
    rows = []
    for row in EXTRACT["cumulative"]:
        day = date.fromisoformat(row["period_end"])
        current = dict(row)
        if (day.month, day.day) != (12, 31):
            previous_year = cumulative.get(date(day.year - 1, 12, 31).isoformat())
            previous_same = cumulative.get(date(day.year - 1, day.month, day.day).isoformat())
            for key in FLOWS:
                parts = [
                    None if previous_year is None else previous_year.get(key),
                    row.get(key),
                    None if previous_same is None else previous_same.get(key),
                ]
                current[key] = None if any(part is None for part in parts) else parts[0] + parts[1] - parts[2]
        packed = pack(current, "TTM")
        packed["derived"] = (day.month, day.day) != (12, 31)
        rows.append(packed)
    return rows


def main() -> None:
    metrics = {}
    groups = []
    for group_id, label, items in GROUPS:
        keys = []
        for key, name, formula, kind in items:
            metrics[key] = {"label": name, "formula": formula, "kind": kind}
            keys.append(key)
        groups.append({"id": group_id, "label": label, "metrics": keys})
    presets = {}
    published = {}
    for name, item in VAL["scenarios"].items():
        presets[name] = {"g": item["g"], "g_term": item["g_term"], "r": item["r"]}
        published[name] = None if not item.get("result") else item["result"]["per_share"]
    price = VAL["price"]
    fx = (price.get("fx") or {}).get("hkd_cny")
    h_close = (price.get("h") or {}).get("close")
    geo = OPERATING["geography_continuing_2025"]
    document = {
        "company": "药明康德",
        "tickers": ["603259.SH", "2359.HK"],
        "as_of": "2026-12-06",
        "latest": EXTRACT["annual"][-1]["period_end"],
        "modes": {
            "annual": [pack(row) for row in EXTRACT["annual"]],
            "quarter": [pack(row) for row in EXTRACT["quarters"]],
            "ttm": build_ttm(),
        },
        "metrics": metrics,
        "groups": groups,
        "segments": {
            "rows": [row for row in SEGMENTS["rows"] if row["period_end"].endswith("-12-31")],
            "region": SEGMENTS["annual_region"],
        },
        "operating": {
            "geography": [
                {"name": "美国客户", "revenue": geo["us"]["revenue"], "yoy": geo["us"]["yoy"]},
                {"name": "欧洲客户", "revenue": geo["europe"]["revenue"], "yoy": geo["europe"]["yoy"]},
                {"name": "中国客户", "revenue": geo["china"]["revenue"], "yoy": geo["china"]["yoy"]},
                {"name": "其他地区", "revenue": geo["other"]["revenue"], "yoy": geo["other"]["yoy"]},
            ],
            "backlog": OPERATING["backlog"],
            "modes_2025": OPERATING["modes_2025"],
            "modes_2026_q3": OPERATING["modes_2026_q3"],
            "customers": OPERATING["customers_2025"],
            "guidance": OPERATING["guidance"],
            "adjusted": OPERATING["adjusted_non_ifrs_q3_2026"],
            "platforms": ["TIDES", "寡核苷酸", "多肽", "小分子商业化生产", "细胞及基因疗法"],
        },
        "valuation": {
            "c0": VAL["c0"],
            "net_cash": VAL["net_cash"],
            "shares": VAL["shares_end"],
            "shares_date": VAL["shares_date"],
            "cash_cagr_5y": VAL["cash_cagr_5y"],
            "presets": presets,
            "published": published,
            "reverse": VAL["reverse_growth"],
            "a": price.get("a"),
            "h": price.get("h"),
            "fx": price.get("fx"),
            "h_cny": None if h_close is None or fx is None else h_close * fx,
            "preset_note": "2021年简化剩余现金为负，五年复合增速留空，三情景不预填增速",
        },
        "sources": [
            {"title": "新浪利润表", "file": "02_原始资料/AKShare/sina_income.json"},
            {"title": "新浪资产负债表", "file": "02_原始资料/AKShare/sina_balance.json"},
            {"title": "新浪现金流量表", "file": "02_原始资料/AKShare/sina_cashflow.json"},
            {"title": "主营构成", "file": "02_原始资料/AKShare/segments.json"},
            {"title": "2025年年度报告", "file": "02_原始资料/定期报告/annual_2025_1225025225.pdf"},
            {"title": "2026年第三季度报告", "file": "02_原始资料/定期报告/q3_2026_1225624435.pdf"},
            {"title": "2026年半年度报告", "file": "02_原始资料/定期报告/interim_2026_1225455027.pdf"},
            {"title": "A股收盘原件", "file": "02_原始资料/AKShare/a_history_tencent.json"},
            {"title": "H股收盘原件", "file": "02_原始资料/AKShare/hk_history_tencent.json"},
            {"title": "港元牌价", "file": "02_原始资料/AKShare/fx_hkd_safe.json"},
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(document, ensure_ascii=False))
    print(f"dashboard rows annual {len(document['modes']['annual'])} quarter {len(document['modes']['quarter'])}")


if __name__ == "__main__":
    main()
