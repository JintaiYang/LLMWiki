"""把 extract.json 写成研究台 data.json。不重新下载。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
OUT = ROOT / "dashboard" / "data.json"

GROUPS = [
    ("scale", "收入与利润", [
        ("revenue", "营业收入", "合并利润表", "flow"),
        ("gross_profit", "毛利", "营业收入减营业成本", "flow"),
        ("gross_margin", "毛利率", "毛利 / 营业收入", "ratio"),
        ("operating_income", "营业利润", "合并利润表", "flow"),
        ("parent_net_income", "归母净利润", "归属于母公司所有者的净利润", "flow"),
        ("net_income", "净利润", "合并净利润", "flow"),
        ("net_margin", "归母净利率", "归母净利润 / 营业收入", "ratio"),
    ]),
    ("expense", "费用", [
        ("selling", "销售费用", "合并利润表", "flow"),
        ("admin", "管理费用", "合并利润表", "flow"),
        ("rd", "研发费用", "合并利润表", "flow"),
        ("finance_expense", "财务费用", "合并利润表", "flow"),
    ]),
    ("cash", "现金流", [
        ("cfo", "经营现金流", "不是自由现金流", "flow"),
        ("capex", "资本开支", "购建长期资产支付的现金", "flow"),
        ("simplified_cash", "简化剩余现金", "经营现金流减资本开支", "flow"),
    ]),
    ("balance", "资产负债", [
        ("assets", "资产", "期末数", "stock"),
        ("liabilities", "负债", "期末数", "stock"),
        ("equity", "股东权益", "含少数股东权益", "stock"),
        ("cash", "货币资金", "期末数", "stock"),
        ("minority", "少数股东权益", "期末数", "stock"),
    ]),
]


def iso(period):
    return f"{period[:4]}-{period[4:6]}-{period[6:]}"


def ratio(part, whole):
    if part is None or not whole:
        return None
    return part / whole


def values_from(row):
    values = {
        "revenue": row.get("revenue"),
        "cost": row.get("cost"),
        "gross_profit": row.get("gross_profit"),
        "selling": row.get("selling"),
        "admin": row.get("admin"),
        "rd": row.get("rd"),
        "finance_expense": row.get("finance"),
        "operating_income": row.get("operating_income"),
        "pretax": row.get("pretax"),
        "tax": row.get("tax"),
        "net_income": row.get("net_income"),
        "parent_net_income": row.get("net_income_parent"),
        "cfo": row.get("cfo"),
        "capex": row.get("capex"),
        "simplified_cash": row.get("owner_cash"),
        "assets": row.get("assets"),
        "liabilities": row.get("liabilities"),
        "equity": row.get("equity"),
        "cash": row.get("cash"),
        "minority": row.get("minority"),
    }
    values["gross_margin"] = ratio(values["gross_profit"], values["revenue"])
    values["net_margin"] = ratio(values["parent_net_income"], values["revenue"])
    return values


def pack(period, row, fp):
    return {
        "fy": int(period[:4]),
        "fp": fp,
        "period_end": iso(period),
        "derived": fp not in {"FY", "Q1"},
        "values": values_from(row),
    }


def main():
    metrics, groups = {}, []
    for group_id, label, items in GROUPS:
        keys = []
        for key, name, formula, kind in items:
            metrics[key] = {"label": name, "formula": formula, "kind": kind}
            keys.append(key)
        groups.append({"id": group_id, "label": label, "metrics": keys})
    annual = [pack(period, row, "FY") for period, row in sorted(EXTRACT["annual"].items()) if row.get("displayed") and period >= "20181231"]
    quarter_fp = {"0331": "Q1", "0630": "Q2", "0930": "Q3", "1231": "Q4"}
    quarters = [pack(period, row, quarter_fp[period[4:]]) for period, row in sorted(EXTRACT["quarters"].items()) if period >= "20180331"]
    ttm = []
    for period, row in sorted(EXTRACT["ytd"].items()):
        if not row.get("displayed") or period < "20180331":
            continue
        current = dict(row)
        if not period.endswith("1231"):
            year, md = int(period[:4]), period[4:]
            previous_year = EXTRACT["annual"].get(f"{year - 1}1231")
            previous_same = EXTRACT["ytd"].get(f"{year - 1}{md}")
            for key in ("revenue", "cost", "gross_profit", "selling", "admin", "rd", "finance", "operating_income", "pretax", "tax", "net_income", "net_income_parent", "cfo", "capex", "owner_cash"):
                parts = [
                    None if previous_year is None else previous_year.get(key),
                    row.get(key),
                    None if previous_same is None else previous_same.get(key),
                ]
                current[key] = None if any(part is None for part in parts) else parts[0] + parts[1] - parts[2]
            if current.get("revenue") is not None and current.get("cost") is not None:
                current["gross_profit"] = current["revenue"] - current["cost"]
        ttm.append(pack(period, current, "TTM"))
    segment_rows = []
    region = []
    for period, block in sorted(EXTRACT.get("segments", {}).items()):
        if not period.endswith("1231"):
            continue
        for line in block.get("lines") or []:
            if line.get("dimension") != "按产品分类":
                continue
            segment_rows.append({
                "period_end": iso(period),
                "fy": int(period[:4]),
                "dimension": "按产品分类",
                "name": line["name"],
                "revenue": line.get("revenue"),
                "margin": line.get("margin"),
                "subtotal": False,
            })
        china = [line for line in block.get("lines") or [] if line.get("name") == "中国区" and line.get("dimension") == "按地区分类"]
        if china:
            region.append({"fy": int(period[:4]), "china_share": china[0].get("share")})
    market = VAL["market"]
    document = {
        "company": "中芯国际",
        "tickers": ["688981.SH", "00981.HK"],
        "as_of": "2026-12-06",
        "latest": annual[-1]["period_end"],
        "modes": {"annual": annual, "quarter": quarters, "ttm": ttm},
        "metrics": metrics,
        "groups": groups,
        "segments": {"rows": segment_rows, "region": region},
        "valuation": {
            "c0": VAL["c0"],
            "net_cash": None,
            "shares": VAL["shares"],
            "shares_date": "2026-09-30",
            "cash_cagr_5y": VAL["cagr5"],
            "presets": {
                "悲观": {"g": None, "g_term": 0.015, "r": 0.10},
                "基准": {"g": None, "g_term": 0.025, "r": 0.09},
                "乐观": {"g": None, "g_term": 0.030, "r": 0.08},
            },
            "published": {"悲观": None, "基准": None, "乐观": None},
            "reverse": {"a": None, "h": None},
            "a": None if market.get("a_close") is None else {"date": market.get("a_date"), "close": market.get("a_close")},
            "h": None if market.get("h_close") is None else {"date": market.get("h_date"), "close": market.get("h_close")},
            "fx": {"hkd_cny": market.get("hkd_cny")},
            "h_cny": market.get("h_cny"),
            "note": "基期简化剩余现金不是正数，研究台不计算每股价值。",
        },
        "sources": [
            {"title": "新浪利润表", "file": "02_原始资料/AKShare/20261206/sina_income.json"},
            {"title": "新浪资产负债表", "file": "02_原始资料/AKShare/20261206/sina_balance.json"},
            {"title": "新浪现金流量表", "file": "02_原始资料/AKShare/20261206/sina_cashflow.json"},
            {"title": "主营构成", "file": "02_原始资料/AKShare/20261206/ak_segments.json"},
            {"title": "A/H 收盘与汇率", "file": "02_原始资料/price.json"},
            {"title": "2025 年年度报告", "file": "02_原始资料/定期报告/N1225037057.pdf"},
            {"title": "2026 年第三季度报告", "file": "02_原始资料/定期报告/N1225669092.pdf"},
        ],
    }
    OUT.write_text(json.dumps(document, ensure_ascii=False))
    print("dashboard", document["latest"], "annual", len(annual), "quarter", len(quarters))


if __name__ == "__main__":
    main()
