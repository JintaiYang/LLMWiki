#!/usr/bin/env python3
"""从已落盘的新浪三表、主营构成和年报文本抽取迈瑞医疗财务事实。不访问网络。"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "akshare"
DOC = ROOT / "02_原始资料" / "定期报告"
OUT = ROOT / "02_原始资料" / "extract.json"

FLOW_FIELDS = {
    "revenue": ["营业收入"],
    "cost": ["营业成本"],
    "tax_surcharge": ["营业税金及附加", "税金及附加"],
    "selling": ["销售费用"],
    "admin": ["管理费用"],
    "rd": ["研发费用"],
    "finance": ["财务费用"],
    "operating_income": ["营业利润"],
    "pretax": ["利润总额"],
    "tax": ["所得税费用"],
    "net_income": ["净利润"],
    "net_income_parent": ["归属于母公司所有者的净利润", "归属于母公司股东的净利润"],
    "minority_pnl": ["少数股东损益"],
    "cfo": ["经营活动产生的现金流量净额"],
    "capex": ["购建固定资产、无形资产和其他长期资产所支付的现金", "购建固定资产、无形资产和其他长期资产支付的现金"],
    "dividend_interest_paid": ["分配股利、利润或偿付利息所支付的现金", "分配股利、利润或偿付利息支付的现金"],
    "eps_basic": ["基本每股收益"],
}
STOCK_FIELDS = {
    "cash": ["货币资金"],
    "trading_securities": ["交易性金融资产", "以公允价值计量且其变动计入当期损益的金融资产"],
    "receivables": ["应收账款"],
    "inventory": ["存货"],
    "assets": ["资产总计"],
    "short_debt": ["短期借款"],
    "bonds": ["应付债券"],
    "long_debt": ["长期借款"],
    "current_portion": ["一年内到期的非流动负债"],
    "contract_liab": ["合同负债"],
    "liabilities": ["负债合计"],
    "equity": ["所有者权益(或股东权益)合计", "所有者权益合计", "股东权益合计"],
    "equity_parent": ["归属于母公司股东权益合计", "归属于母公司所有者权益合计"],
    "minority_equity": ["少数股东权益"],
    "shares": ["实收资本(或股本)", "股本", "实收资本"],
}
BLANK_DEBT_AS_ZERO = {"bonds", "long_debt"}
MONEY_KEYS = set(FLOW_FIELDS) - {"eps_basic"} | set(STOCK_FIELDS)


def load(name: str) -> dict:
    path = RAW / name
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def as_number(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        try:
            value = float(value.replace(",", "").replace("%", ""))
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


def pick(row: dict | None, names: list[str], blank_zero: bool = False, ratio: bool = False):
    if row is None:
        return None
    for name in names:
        if name in row and row.get(name) not in (None, ""):
            return as_number(row.get(name)) if ratio else as_int(row.get(name), blank_zero=False)
    return 0 if blank_zero else None


def period_end(value: str) -> str:
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text[:10]


def fiscal_point(end: str) -> str | None:
    return {"03-31": "Q1", "06-30": "H1", "09-30": "Q3", "12-31": "FY"}.get(end[5:])


def subtract(current, previous):
    if current is None or previous is None:
        return None
    return current - previous


def build_statements() -> tuple[list[dict], list[str]]:
    income = {period_end(row["报告日"]): row for row in load("sina_income.json").get("records") or []}
    balance = {period_end(row["报告日"]): row for row in load("sina_balance.json").get("records") or []}
    cashflow = {period_end(row["报告日"]): row for row in load("sina_cashflow.json").get("records") or []}
    notes = []
    rows = []
    for end in sorted(set(income) | set(balance) | set(cashflow)):
        point = fiscal_point(end)
        if point is None:
            notes.append(f"{end} 不是标准季末，未纳入。")
            continue
        item = {"period_end": end, "fy": int(end[:4]), "fp": point, "source": "02_原始资料/akshare/sina_income.json"}
        present = {"income": income.get(end), "balance": balance.get(end), "cashflow": cashflow.get(end)}
        for key, names in FLOW_FIELDS.items():
            table = "cashflow" if key in {"cfo", "capex", "dividend_interest_paid"} else "income"
            source_row = present[table]
            if key == "eps_basic":
                item[key] = None if source_row is None else pick(source_row, names, ratio=True)
            else:
                item[key] = None if source_row is None else pick(source_row, names)
        for key, names in STOCK_FIELDS.items():
            source_row = present["balance"]
            item[key] = None if source_row is None else pick(source_row, names, blank_zero=key in BLANK_DEBT_AS_ZERO)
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
        item["debt_blank_as_zero"] = []
        if present["balance"] is not None:
            item["debt_blank_as_zero"] = [name for name in BLANK_DEBT_AS_ZERO if pick(present["balance"], STOCK_FIELDS[name]) is None]
        rows.append(item)
    if any(row["debt_blank_as_zero"] for row in rows):
        notes.append("应付债券和长期借款在新浪模板中为空时按 0。短期借款为空则净现金为空，不把缺失写成 0。一年内到期的非流动负债不进入净现金。")
    return rows, notes


def derive_quarters(cumulative: list[dict]) -> list[dict]:
    by_end = {row["period_end"]: row for row in cumulative}
    quarters = []
    for year in sorted({row["fy"] for row in cumulative}):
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
            row = {"period_end": current["period_end"], "fy": year, "fp": label, "derived": derived, "source": current["source"]}
            for key in list(FLOW_FIELDS) + ["gross_profit", "simplified_cash"]:
                if key == "eps_basic":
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


def normalize_margin(value):
    number = as_number(value)
    if number is None:
        return None
    if abs(number) > 1.5:
        return number / 100
    return number


def build_segments() -> tuple[dict, list[str]]:
    notes = []
    payload = load("segments.json")
    if payload.get("error") and not payload.get("records"):
        notes.append(f"主营构成没有取到：{payload.get('error')}")
        return {"product": [], "region": [], "channel": []}, notes
    symbol = (payload.get("params") or {}).get("symbol")
    notes.append(f"主营构成使用 stock_zygc_em，代码 {symbol}。毛利率若大于 1.5 则按百分数除以 100。")
    grouped = {"product": [], "region": [], "channel": []}
    for row in payload.get("records") or []:
        end = str(row.get("报告日期") or "")[:10]
        if len(end) != 10:
            continue
        name = str(row.get("主营构成") or "")
        if not name or "补充" in name:
            continue
        item = {
            "fy": int(end[:4]),
            "period_end": end,
            "name": name,
            "kind": row.get("分类类型"),
            "revenue": as_int(row.get("主营收入")),
            "cost": as_int(row.get("主营成本")),
            "margin": normalize_margin(row.get("毛利率")),
            "source": "02_原始资料/akshare/segments.json",
            "source_level": "medium",
        }
        kind = str(row.get("分类类型") or "")
        if "地区" in kind:
            grouped["region"].append(item)
        elif "销售" in kind or "模式" in kind or "渠道" in kind:
            grouped["channel"].append(item)
        elif "产品" in kind or "行业" in kind or "业务" in kind:
            grouped["product"].append(item)
        else:
            notes.append(f"未归类的主营构成类型：{kind} / {name}")
    notes.append(f"产品 {len(grouped['product'])} 行，地区 {len(grouped['region'])} 行，渠道 {len(grouped['channel'])} 行。")
    return grouped, notes


def attach_annual_report(segments: dict, governance_doc: dict, notes: list[str]) -> None:
    items = (governance_doc.get("disclosures") or {}).get("items") or {}
    aliases = {
        "体外诊断": ("体外诊断",),
        "生命信息与支持": ("生命信息",),
        "医学影像": ("医学影像",),
        "新兴业务": ("新兴业务",),
        "overseas": ("境外", "国际"),
        "domestic": ("境内", "国内"),
    }
    matched = 0
    for key, names in aliases.items():
        disclosed = items.get(key)
        if not disclosed:
            continue
        pool = segments["region"] if key in {"overseas", "domestic"} else segments["product"]
        candidates = [
            row for row in pool
            if row["fy"] == 2025 and str(row["period_end"]).endswith("12-31") and any(name in row["name"] for name in names) and "补充" not in row["name"]
        ]
        if not candidates or candidates[0].get("revenue") is None:
            continue
        row = max(candidates, key=lambda item: item.get("revenue") or 0)
        if abs(row["revenue"] - disclosed["yuan"]) <= 10_000:
            row["source"] = disclosed["source"]
            row["source_level"] = "high"
            row["annual_report_page"] = disclosed["page"]
            row["comparable_yoy"] = disclosed["yoy"]
            matched += 1
    notes.append(f"2025 年年报万元数与主营构成对上 {matched} 行，差额不超过 1 万元，这些行改为年报来源。产线同比用年报可比口径。")


def page_at(text: str, index: int) -> str | None:
    page = None
    for match in re.finditer(r"=== PDF页 (\d+) ===", text):
        if match.start() <= index:
            page = match.group(1)
        else:
            break
    return page


def wan_to_yuan(text: str) -> int:
    return int(round(float(text.replace(",", "")) * 10000))


def signed_growth(direction: str, percent: str) -> float:
    value = float(percent) / 100
    return value if direction == "增长" else -value


def parse_disclosures(text: str, source: str) -> dict:
    patterns = {
        "revenue": r"公司实现营业收入\s*([\d,.]+)\s*万元，较上年同期(下降|增长)\s*([\d.]+)%",
        "net_income": r"实现净利润([\d,.]+)\s*万元，较上年同期(下降|增长)\s*([\d.]+)%",
        "net_income_parent": r"归属于上市公司股东的净利润([\d,.]+)\s*万元，较上年同期(下降|增长)\s*([\d.]+)%",
        "overseas": r"国际业务实现收入([\d,.]+)\s*万元，同比(增长|下降)\s*([\d.]+)%",
        "domestic": r"国内业务实现收入\s*([\d,.]+)\s*万元，同比(下降|增长)\s*([\d.]+)%",
        "体外诊断": r"体外诊断业务实现营业收入\s*([\d,.]+)\s*万元，同比(下降|增长)\s*([\d.]+)%",
        "生命信息与支持": r"生命信息与支持业务实现营业收入\s*([\d,.]+)\s*万元，同比(下降|增长)\s*([\d.]+)%",
        "医学影像": r"医学影像业务实现营业收入\s*([\d,.]+)\s*万元，同比(下降|增长)\s*([\d.]+)%",
        "新兴业务": r"新兴业务实现营业收入\s*([\d,.]+)\s*万元，同比(增长|下降)\s*([\d.]+)%",
    }
    found = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if not match:
            continue
        found[key] = {
            "yuan": wan_to_yuan(match.group(1)),
            "yoy": signed_growth(match.group(2), match.group(3)),
            "page": page_at(text, match.start()),
            "source": source,
        }
    compact = re.sub(r"\s+", "", text)
    reclass = None
    if "变更了收入分解信息的列报口径" in compact and "动物医疗板块相关收入皆自上述业务线中拆出" in compact and "原电生理与血管介入类产品，在本次变更后计入新兴业务中" in compact:
        anchor = text.find("变更了收入分解信息的列报口径")
        reclass = {
            "page": page_at(text, anchor) if anchor >= 0 else "26",
            "text": "2025年年报变更了收入分解口径。动物医疗从三条老产线拆出，微创外科从生命信息与支持并入，原电生理与血管介入和其他类产品计入新兴业务。新兴业务主要包括微创外科、微创介入及动物医疗。",
        }
    vbp = None
    vbp_anchor = compact.find("试剂集中带量采购、检验结果互认")
    if vbp_anchor >= 0:
        raw_anchor = text.find("试剂集中带量采购")
        vbp = {
            "page": page_at(text, raw_anchor) if raw_anchor >= 0 else None,
            "text": "年报写明国内体外诊断受到 DRG/DIP、试剂集中带量采购、检验结果互认和医疗服务价格治理影响，试剂用量和价格下滑，行业进入调整收缩期。",
        }
    return {"items": found, "reclass": reclass, "vbp": vbp}


def governance() -> dict:
    paths = sorted(DOC.glob("annual_*.txt"))
    if not paths:
        return {"chair": None, "source": None, "statements": {}, "disclosures": {}}
    path = paths[-1]
    text = path.read_text(errors="ignore")
    compact = re.sub(r"\s+", "", text)
    chair_match = re.search(r"公司负责人([\u4e00-\u9fff]{2,4})、主管会计", compact)
    chair = chair_match.group(1) if chair_match else None
    disclosures = parse_disclosures(text, str(path.relative_to(ROOT)))
    statements = {}
    if disclosures.get("vbp"):
        statements["vbp"] = disclosures["vbp"]["text"]
    if disclosures.get("reclass"):
        statements["reclass"] = disclosures["reclass"]["text"]
    gdr = "全球存托凭证" in compact or "GDR" in text
    return {
        "chair": chair,
        "roles": "董事长" if chair else None,
        "source": str(path.relative_to(ROOT)),
        "annual_file": path.name,
        "statements": statements,
        "disclosures": disclosures,
        "mentions_gdr": gdr,
    }


def main() -> None:
    cumulative, notes = build_statements()
    quarters = derive_quarters(cumulative)
    annual = [row for row in cumulative if row["fp"] == "FY"]
    segments, segment_notes = build_segments()
    gov = governance()
    attach_annual_report(segments, gov, segment_notes)
    manifest = load("report_manifest.json")
    document = {
        "company": "迈瑞医疗",
        "ticker": "300760.SZ",
        "as_of": "2026-12-06",
        "unit": "CNY",
        "annual": annual,
        "cumulative": cumulative,
        "quarters": quarters,
        "segments": segments,
        "dividends": load("dividends.json").get("records") or [],
        "reports": manifest.get("reports") or [],
        "governance": gov,
        "notes": notes + segment_notes,
    }
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"annual {len(annual)} cumulative {len(cumulative)} quarters {len(quarters)} products {len(segments['product'])} regions {len(segments['region'])}")


if __name__ == "__main__":
    main()
