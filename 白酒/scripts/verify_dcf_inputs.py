"""Check DCF cash/debt and annual cash flows against issuer PDF table columns."""
from decimal import Decimal
import json
import re

import pdfplumber
from pypdf import PdfReader

import liquor_pipeline as pipeline
from verify_dcf_reports import AUDIT_DIR, PDF_DIR

MONEY = re.compile(r"^-?[\d,]+\.\d{1,2}$")
FIELDS = {"cash": "货币资金", "short_debt": "短期借款", "long_debt": "长期借款", "bonds": "应付债券",
          "current_debt": "一年内到期", "lease_debt": "租赁负债"}


def table_rows(page, number, stop_title=None, start_title=None, text_strategy=False):
    stops = page.search(stop_title) if stop_title else []
    cutoff = min((hit["top"] for hit in stops or []), default=page.height)
    starts = page.search(start_title) if start_title else []
    lower = max((hit["bottom"] for hit in starts or []), default=0)
    result = []
    settings = {"vertical_strategy": "text", "horizontal_strategy": "text"} if text_strategy else {}
    for table in page.find_tables(settings):
        if table.bbox[1] >= cutoff or table.bbox[3] <= lower:
            continue
        for row, geometry in zip(table.extract(), table.rows):
            result.append({"cells": row, "boxes": geometry.cells, "page": number,
                           "text": re.sub(r"\s+", "", "".join(cell or "" for cell in row))})
    return result


def table_amount(row, edge):
    cells = [cell for cell, box in zip(row["cells"], row["boxes"]) if box and abs(box[2] - edge) < 3]
    if len(cells) != 1:
        raise ValueError("未唯一匹配本期金额单元格")
    raw = re.sub(r"\s+", "", cells[0] or "")
    if raw in ("", "-", "—", "–"):
        return None
    if not MONEY.fullmatch(raw):
        raise ValueError(f"本期金额格式异常 {raw}")
    return float(Decimal(raw.replace(",", "")))


def current_edge(rows):
    for row in rows:
        money = [i for i, cell in enumerate(row["cells"]) if MONEY.fullmatch(re.sub(r"\s+", "", cell or ""))]
        if len(money) >= 2:
            return row["boxes"][money[0]][2]
    raise ValueError("未找到本期与上期金额列")


def verify_company(report, company):
    path = PDF_DIR / (company["code"] + ".pdf")
    latest = next(r for r in company["annual"] if r["year"] == 2025)
    facts = {}
    with pdfplumber.open(path) as pdf:
        rows = [row for n in report["balance_pages"] for row in table_rows(pdf.pages[n - 1], n, "母公司资产负债表")]
        text_strategy = not any("货币资金" in row["text"] for row in rows)
        if text_strategy:
            rows = [row for n in report["balance_pages"] for row in table_rows(pdf.pages[n - 1], n, "母公司资产负债表", text_strategy=True)]
        cash = next(row for row in rows if "货币资金" in row["text"])
        edge = current_edge([cash])
        for key, label in FIELDS.items():
            label = "一年内到期的非流动负债" if key == "current_debt" else label
            row = next((r for r in rows if r["text"].startswith(label)), None)
            if row is None:
                if key not in ("bonds", "lease_debt"):
                    raise ValueError(f"年报未找到项目 {label}")
                start = next(i for i, r in enumerate(rows) if r["text"].startswith("流动负债合计"))
                end = next(i for i in range(start + 1, len(rows)) if "非流动负债合计" in rows[i]["text"])
                parts = [table_amount(r, edge) or 0 for r in rows[start + 1:end] if "其中" not in r["text"] and any(MONEY.fullmatch(re.sub(r"\s+", "", c or "")) for c in r["cells"])]
                total = table_amount(rows[end], edge)
                if total is None or abs(sum(parts) - total) > .03:
                    raise ValueError(f"未列示{label}，且非流动负债未闭合")
                facts[key] = {"value": 0, "page": rows[end]["page"], "line": f"未列示{label}；其他非流动负债逐项相加与合计相符", "basis": "not_listed_and_subtotal_reconciled"}
                continue
            value = table_amount(row, edge)
            facts[key] = {"value": value if value is not None else 0, "page": row["page"], "line": row["text"],
                          "basis": "reported_amount" if value is not None else "explicit_report_row_empty_current_column"}
            if key in latest and latest[key] is not None and abs(facts[key]["value"] - latest[key]) > .03:
                raise ValueError(f"{key} 与财务快照不一致：PDF={facts[key]['value']}，快照={latest[key]}")
        reader = PdfReader(path)
        cash_start = None
        for index in range(report["balance_pages"][0], min(report["balance_pages"][-1] + 45, len(reader.pages))):
            compact = re.sub(r"\s+", "", reader.pages[index].extract_text() or "")
            if "合并现金流量表" in compact:
                cash_start = index
                break
        if cash_start is None:
            raise ValueError("未定位合并现金流量表")
        flow_rows = []
        for index in range(cash_start, min(cash_start + 5, len(pdf.pages))):
            text = re.sub(r"\s+", "", reader.pages[index].extract_text() or "")
            flow_rows.extend(table_rows(pdf.pages[index], index + 1, "母公司现金流量表", "合并现金流量表" if index == cash_start else None, text_strategy=text_strategy))
            if index > cash_start and "母公司现金流量表" in text:
                break
        flow_edge = current_edge(flow_rows)
        for key, labels in {"cfo": ["经营活动产生的现金流量净额", "经营活动产生的现金流"], "capex": ["购建固定资产", "购建固定资"]}.items():
            row = next((r for r in flow_rows if any(r["text"].startswith(label) for label in labels)), None)
            if row is None:
                raise ValueError(f"现金流量表未找到 {key}")
            index = flow_rows.index(row)
            value = table_amount(row, flow_edge)
            if value is None or latest[key] is None or abs(value - latest[key]) > .03:
                raise ValueError(f"{key} 与现金流快照不一致：PDF={value}，快照={latest[key]}")
            facts[key] = {"value": value, "page": row["page"], "line": row["text"], "basis": "reported_amount_matches_snapshot"}
    return {"code": company["code"], "name": company["name"], "report_date": "2025-12-31", "source_date": report["source_date"],
            "source_file": report["file"], "source_url": report["url"], "sha256": report["sha256"], "fields": facts,
            "net_cash_CNY": facts["cash"]["value"] - sum(facts[k]["value"] for k in ("short_debt", "long_debt", "bonds", "current_debt", "lease_debt")),
            "additional_debt_CNY": facts["current_debt"]["value"] + facts["lease_debt"]["value"]}


def main():
    reports = json.loads((AUDIT_DIR / "reports.json").read_text())["reports"]
    companies = {c["code"]: c for c in json.loads((pipeline.OUT / "data.json").read_text())["companies"]}
    verified, failures = [], []
    for report in reports:
        code = report["code"]
        try:
            result = verify_company(report, companies[code])
            verified.append(result)
            print(json.dumps({"code": code, "fields": {k: v["value"] for k, v in result["fields"].items()}}, ensure_ascii=False), flush=True)
        except Exception as error:
            failures.append({"code": code, "error": str(error)})
            print(json.dumps(failures[-1], ensure_ascii=False), flush=True)
    pipeline.dump(AUDIT_DIR / "verified_inputs.json", {"verified": verified, "failures": failures})
    if failures or len(verified) != len(companies):
        raise SystemExit(1)
    pipeline.dump(pipeline.ROOT / "02_原始资料" / "verified_dcf_inputs.json", {
        "report_date": "2025-12-31", "unit": "CNY", "method": "issuer_consolidated_annual_report_table_cells",
        "net_cash_formula": "cash - short_debt - long_debt - bonds - current_debt - lease_debt",
        "cash_scope": "报表货币资金；未另行扣除受限和经营必需资金，属于模型简化净现金，不等同于可分配超额现金",
        "companies": {r["code"]: r for r in verified}})
    lines = ["# 2025年报DCF输入核验", "", f"共核验 {len(verified)} 家、{len(verified) * 8} 个本期金额项目。",
             "", "来源为各公司2025年年度报告全文合并报表；公告标识、PDF散列、物理页码及逐项文本保存在同目录JSON中。",
             "", "货币资金、经营现金流和资本开支均与现有财务快照交叉比对。债务空余额仅在原表本期单元格明确为空或横杠时确认；未单列债券的公司另核对非流动负债分项合计。",
             "", "简化净现金 = 货币资金 − 短期借款 − 长期借款 − 应付债券 − 一年内到期的非流动负债 − 租赁负债。",
             "", "该口径未另扣受限及经营必需资金，不等于可分配超额现金；仅用于本研究模型调整。以下金额单位为亿元。", "",
             "| 公司 | 货币资金 | 短期借款 | 长期借款 | 应付债券 | 一年内到期 | 租赁负债 | 简化净现金 | CFO | 资本开支 | 年报及核验页码 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for company in verified:
        fields = company["fields"]
        amounts = [fields[k]["value"] for k in ("cash", "short_debt", "long_debt", "bonds", "current_debt", "lease_debt")]
        amounts += [company["net_cash_CNY"], fields["cfo"]["value"], fields["capex"]["value"]]
        pages = "、".join(str(p) for p in sorted({f["page"] for f in fields.values()}))
        lines.append("| " + company["name"] + " | " + " | ".join(f"{n / 1e8:.4f}" for n in amounts)
                     + f" | [原文]({company['source_url']}) 第{pages}页 |")
    (AUDIT_DIR / "核验报告.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
