#!/usr/bin/env python3
"""从已落盘的新浪三表、主营构成和年报文本抽取东鹏饮料财务事实。不访问网络。"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "akshare"
DOC = ROOT / "02_原始资料" / "定期报告"
OUT = ROOT / "02_原始资料" / "extract.json"

FLOW_FIELDS = {
    "revenue": "营业收入",
    "cost": "营业成本",
    "tax_surcharge": "营业税金及附加",
    "selling": "销售费用",
    "admin": "管理费用",
    "rd": "研发费用",
    "finance": "财务费用",
    "operating_income": "营业利润",
    "pretax": "利润总额",
    "tax": "所得税费用",
    "net_income": "净利润",
    "net_income_parent": "归属于母公司所有者的净利润",
    "minority_pnl": "少数股东损益",
    "cfo": "经营活动产生的现金流量净额",
    "capex": "购建固定资产、无形资产和其他长期资产所支付的现金",
    "dividend_interest_paid": "分配股利、利润或偿付利息所支付的现金",
    "eps_basic": "基本每股收益",
}
STOCK_FIELDS = {
    "cash": "货币资金",
    "trading_securities": "交易性金融资产",
    "receivables": "应收账款",
    "inventory": "存货",
    "assets": "资产总计",
    "short_debt": "短期借款",
    "bonds": "应付债券",
    "long_debt": "长期借款",
    "current_portion": "一年内到期的非流动负债",
    "contract_liab": "合同负债",
    "liabilities": "负债合计",
    "equity": "所有者权益(或股东权益)合计",
    "equity_parent": "归属于母公司股东权益合计",
    "minority_equity": "少数股东权益",
    "shares": "实收资本(或股本)",
}
BLANK_DEBT_AS_ZERO = {"bonds", "long_debt"}
MONEY_FIELDS = set(FLOW_FIELDS) - {"eps_basic"} | set(STOCK_FIELDS)


def load(name: str) -> dict:
    return json.loads((RAW / name).read_text())


def as_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = float(value.replace(",", ""))
        except ValueError:
            return None
    if isinstance(value, float) and value != value:
        return None
    return float(value)


def as_int(value, blank_zero: bool = False):
    number = as_number(value)
    if number is None:
        return 0 if blank_zero else None
    return int(round(number))


def period_end(value: str) -> str:
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text[:10]


def fiscal_point(end: str) -> str | None:
    month_day = end[5:]
    return {"03-31": "Q1", "06-30": "H1", "09-30": "Q3", "12-31": "FY"}.get(month_day)


def subtract(current, previous):
    if current is None or previous is None:
        return None
    return current - previous


def build_statements() -> tuple[list[dict], list[str]]:
    income = {period_end(row["报告日"]): row for row in load("sina_income.json")["records"]}
    balance = {period_end(row["报告日"]): row for row in load("sina_balance.json")["records"]}
    cashflow = {period_end(row["报告日"]): row for row in load("sina_cashflow.json")["records"]}
    notes = []
    rows = []
    for end in sorted(set(income) | set(balance) | set(cashflow)):
        point = fiscal_point(end)
        if point is None:
            notes.append(f"{end} 不是标准季末，未纳入。")
            continue
        item = {"period_end": end, "fy": int(end[:4]), "fp": point, "source": "02_原始资料/akshare/sina_income.json"}
        present = {"income": income.get(end), "balance": balance.get(end), "cashflow": cashflow.get(end)}
        for key, column in FLOW_FIELDS.items():
            table = "cashflow" if key in {"cfo", "capex", "dividend_interest_paid"} else "income"
            source_row = present[table]
            item[key] = None if source_row is None else (as_number(source_row.get(column)) if key == "eps_basic" else as_int(source_row.get(column)))
        for key, column in STOCK_FIELDS.items():
            source_row = present["balance"]
            item[key] = None if source_row is None else as_int(source_row.get(column), blank_zero=key in BLANK_DEBT_AS_ZERO)
        if item.get("revenue") is not None and item.get("cost") is not None:
            item["gross_profit"] = item["revenue"] - item["cost"]
        else:
            item["gross_profit"] = None
        if item.get("cfo") is not None and item.get("capex") is not None:
            item["simplified_cash"] = item["cfo"] - item["capex"]
        else:
            item["simplified_cash"] = None
        parts = [item.get(name) for name in ("cash", "trading_securities", "short_debt", "bonds", "long_debt")]
        if any(part is None for part in parts):
            item["net_cash"] = None
        else:
            item["net_cash"] = item["cash"] + item["trading_securities"] - item["short_debt"] - item["bonds"] - item["long_debt"]
        item["debt_blank_as_zero"] = [name for name in BLANK_DEBT_AS_ZERO if present["balance"] is not None and present["balance"].get(STOCK_FIELDS[name]) is None]
        rows.append(item)
    if any(row["debt_blank_as_zero"] for row in rows):
        notes.append("应付债券和长期借款在新浪模板中为空时按 0。短期借款在有余额时会给出数字。一年内到期的非流动负债不进入净现金。")
    return rows, notes


def derive_quarters(cumulative: list[dict]) -> list[dict]:
    by_end = {row["period_end"]: row for row in cumulative}
    quarters = []
    years = sorted({row["fy"] for row in cumulative})
    for year in years:
        anchors = {
            "Q1": by_end.get(f"{year}-03-31"),
            "H1": by_end.get(f"{year}-06-30"),
            "Q3": by_end.get(f"{year}-09-30"),
            "FY": by_end.get(f"{year}-12-31"),
        }
        specs = [
            ("Q1", anchors["Q1"], None, False),
            ("Q2", anchors["H1"], anchors["Q1"], True),
            ("Q3", anchors["Q3"], anchors["H1"], True),
            ("Q4", anchors["FY"], anchors["Q3"], True),
        ]
        for label, current, previous, derived in specs:
            if current is None:
                continue
            row = {
                "period_end": current["period_end"],
                "fy": year,
                "fp": label,
                "derived": derived,
                "source": current["source"],
            }
            for key in list(FLOW_FIELDS) + ["gross_profit", "simplified_cash"]:
                if key in STOCK_FIELDS or key == "eps_basic":
                    row[key] = None if derived else current.get(key)
                    continue
                row[key] = current.get(key) if not derived else subtract(current.get(key), None if previous is None else previous.get(key))
            if derived and previous is None:
                for key in list(FLOW_FIELDS) + ["gross_profit", "simplified_cash"]:
                    if key != "eps_basic":
                        row[key] = None
            if row.get("revenue") is not None and row.get("cost") is not None:
                row["gross_profit"] = row["revenue"] - row["cost"]
            for key in STOCK_FIELDS:
                row[key] = current.get(key)
            row["net_cash"] = current.get("net_cash")
            row["debt_blank_as_zero"] = current.get("debt_blank_as_zero")
            quarters.append(row)
    return quarters


def parse_amount(text: str) -> int | None:
    try:
        return int(round(float(text.replace(",", ""))))
    except ValueError:
        return None


def pdf_operating_rows() -> list[dict]:
    rows = []
    pattern = re.compile(
        r"(能量饮料|电解质饮料|其他饮料)\s+([\d,]+)\s+[-.\d]+\s+([\d,]+)\s+[-.\d]+\s+[-.\d]+\s+([\d,.]+)\s+[-.\d]+"
    )
    for path in sorted(DOC.glob("annual_*.txt")):
        text = path.read_text(errors="ignore")
        year_match = re.search(r"annual_(20\d{2})_", path.name)
        if not year_match:
            continue
        year = int(year_match.group(1))
        for name, _production, volume, revenue_wan in pattern.findall(text):
            volume_kl = parse_amount(volume)
            revenue = None if parse_amount(revenue_wan) is None else parse_amount(revenue_wan) * 10000
            rows.append({
                "fy": year,
                "period_end": f"{year}-12-31",
                "name": name,
                "volume_kl": volume_kl,
                "revenue": revenue,
                "unit_volume": "千升",
                "source": str(path.relative_to(ROOT)),
            })
    return rows


def build_segments(pdf_rows: list[dict]) -> tuple[dict, list[str]]:
    notes = []
    payload = json.loads((RAW / "segments.json").read_text())
    symbol = payload.get("params", {}).get("symbol")
    notes.append(f"主营构成使用 stock_zygc_em，代码 {symbol}。")
    pdf_index = {(row["fy"], row["name"]): row for row in pdf_rows}
    product, region = [], []
    for row in payload.get("records") or []:
        end = str(row.get("报告日期") or "")[:10]
        if len(end) != 10:
            continue
        name = row.get("主营构成") or ""
        if "补充" in name:
            continue
        item = {
            "fy": int(end[:4]),
            "period_end": end,
            "name": name,
            "revenue": as_int(row.get("主营收入")),
            "cost": as_int(row.get("主营成本")),
            "margin": as_number(row.get("毛利率")),
            "source": "02_原始资料/akshare/segments.json",
            "source_level": "medium",
        }
        pdf = pdf_index.get((item["fy"], name))
        if pdf and pdf.get("revenue") is not None and item["revenue"] is not None and abs(pdf["revenue"] - item["revenue"]) <= 10000:
            item["source"] = pdf["source"]
            item["source_level"] = "high"
            item["volume_kl"] = pdf.get("volume_kl")
            item["pdf_revenue"] = pdf["revenue"]
        kind = row.get("分类类型")
        if kind == "按产品分类":
            product.append(item)
        elif kind == "按地区分类":
            region.append(item)
    matched = sum(1 for row in product if row["source_level"] == "high")
    notes.append(f"产品收入与年报《产品情况》表格对上 {matched} 行，这些行改用年报文本作来源。对不上的行保留主营构成。")
    return {"product": product, "region": region}, notes


def governance() -> dict:
    paths = sorted(DOC.glob("annual_2025_*.txt"))
    if not paths:
        return {"chair": None}
    text = paths[-1].read_text(errors="ignore")
    chair = "林木勤" if "林木勤" in text and "董事长、总裁" in text else None
    nielsen = None
    match = re.search(r"尼尔森IQ.{0,80}51\.6%.{0,40}38\.3%", text.replace("\n", ""))
    if match:
        nielsen = match.group(0)
    return {
        "chair": chair,
        "roles": "董事长、总裁" if chair else None,
        "source": str(paths[-1].relative_to(ROOT)),
        "company_statement_nielsen": nielsen,
        "total_shares_20260930": 734199310,
        "h_share_note": "2026年第三季度报告写明实收资本 734,199,310 元，并列示 H 股约占已发行总股本 7.92%。",
    }


def main() -> None:
    cumulative, notes = build_statements()
    quarters = derive_quarters(cumulative)
    annual = [row for row in cumulative if row["fp"] == "FY"]
    pdf_rows = pdf_operating_rows()
    segments, segment_notes = build_segments(pdf_rows)
    document = {
        "company": "东鹏饮料",
        "ticker": "605499.SH",
        "as_of": "2026-12-06",
        "unit": "CNY",
        "annual": annual,
        "cumulative": cumulative,
        "quarters": quarters,
        "segments": segments,
        "pdf_operations": pdf_rows,
        "dividends": load("dividends.json").get("records") or [],
        "governance": governance(),
        "notes": notes + segment_notes,
    }
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"annual {len(annual)} cumulative {len(cumulative)} quarters {len(quarters)} products {len(segments['product'])}")


if __name__ == "__main__":
    main()
