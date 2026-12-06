#!/usr/bin/env python3
"""Read saved SEC files and write extract.json. Does not download or overwrite raw filings."""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "sec" / "raw"
OUT = ROOT / "02_原始资料" / "sec" / "extract.json"

FLOW = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "cost": ["CostOfGoodsAndServicesSold", "CostOfRevenue"],
    "gross_profit": ["GrossProfit"],
    "rd": ["ResearchAndDevelopmentExpense"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "operating_income": ["OperatingIncomeLoss"],
    "pretax": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxes",
    ],
    "tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "dividends": ["PaymentsOfDividends"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "sbc": ["ShareBasedCompensation"],
    "eps_diluted": ["EarningsPerShareDiluted"],
    "shares_diluted": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
}
INSTANT = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "securities_current": ["MarketableSecuritiesCurrent"],
    "securities_noncurrent": ["MarketableSecuritiesNoncurrent"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "commercial_paper": ["CommercialPaper"],
    "debt_current": ["LongTermDebtCurrent"],
    "debt_long": ["LongTermDebtNoncurrent"],
    "shares_end": ["CommonStockSharesOutstanding"],
}
ABS_FIELDS = {"dividends", "buybacks"}
MONEY = set(FLOW) - {"eps_diluted", "shares_diluted"}
FLOW_DERIVE = [
    "revenue", "cost", "gross_profit", "rd", "sga", "operating_income", "pretax", "tax",
    "net_income", "cfo", "capex", "dividends", "buybacks", "sbc",
]
MEMBER = {
    "aapl:IPhoneMember": ("product", "iphone"),
    "aapl:MacMember": ("product", "mac"),
    "aapl:IPadMember": ("product", "ipad"),
    "aapl:WearablesHomeandAccessoriesMember": ("product", "wearables"),
    "us-gaap:ServiceMember": ("product", "services"),
    "us-gaap:ProductMember": ("product", "products_total"),
    "aapl:AmericasSegmentMember": ("geography", "americas"),
    "aapl:EuropeSegmentMember": ("geography", "europe"),
    "aapl:GreaterChinaSegmentMember": ("geography", "greater_china"),
    "aapl:JapanSegmentMember": ("geography", "japan"),
    "aapl:RestOfAsiaPacificSegmentMember": ("geography", "rest_of_asia_pacific"),
}
LEGACY_LABELS = [
    ("americas", "Americas"),
    ("europe", "Europe"),
    ("greater_china", "Greater China"),
    ("japan", "Japan"),
    ("rest_of_asia_pacific", "Rest of Asia Pacific"),
    ("iphone", "iPhone"),
    ("ipad", "iPad"),
    ("mac", "Mac"),
    ("services", "Services"),
    ("other_products", "Other Products"),
    ("wearables", "Wearables, Home and Accessories"),
]


def fiscal_year(end: str) -> int:
    parsed = date.fromisoformat(end)
    return parsed.year if parsed.month >= 6 else parsed.year - 1


def days_between(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def prefer(new: dict, old: dict | None) -> dict:
    if old is None:
        return new
    if new["filed"] != old["filed"]:
        return new if new["filed"] > old["filed"] else old
    if bool(new.get("frame")) != bool(old.get("frame")):
        return new if new.get("frame") else old
    return old


def load_facts() -> dict:
    document = json.loads((RAW / "companyfacts.json").read_text())
    return document["facts"]["us-gaap"]


def concept_facts(usgaap: dict, names: list[str], unit: str) -> list[dict]:
    rows = []
    for name in names:
        node = usgaap.get(name)
        if not node or unit not in node.get("units", {}):
            continue
        for fact in node["units"][unit]:
            rows.append({**fact, "concept": name})
    return rows


def select_duration(rows: list[dict], annual: bool) -> dict:
    chosen = {}
    for fact in rows:
        start, end = fact.get("start"), fact.get("end")
        if not start or not end:
            continue
        span = days_between(start, end)
        form = fact.get("form") or ""
        fp = fact.get("fp")
        if not annual and fp in {"Q1", "Q2", "Q3"}:
            month = int(end[5:7])
            expected = {"Q1": {10, 11, 12, 1}, "Q2": {2, 3, 4}, "Q3": {5, 6, 7}}[fp]
            if month not in expected:
                continue
        if annual:
            if form not in {"10-K", "10-K/A"} or fp != "FY" or not 350 <= span <= 380:
                continue
            key = end
        else:
            if form not in {"10-Q", "10-Q/A"} or fp not in {"Q1", "Q2", "Q3"} or not 80 <= span <= 100:
                continue
            key = (end, fp)
        chosen[key] = prefer(fact, chosen.get(key))
    return chosen


def select_instant(rows: list[dict], annual: bool) -> dict:
    chosen = {}
    for fact in rows:
        if fact.get("start") or not fact.get("end"):
            continue
        form = fact.get("form") or ""
        fp = fact.get("fp")
        if annual:
            if form not in {"10-K", "10-K/A"} or fp != "FY":
                continue
            key = fact["end"]
        else:
            if form not in {"10-Q", "10-Q/A"} or fp not in {"Q1", "Q2", "Q3"}:
                continue
            key = (fact["end"], fp)
        chosen[key] = prefer(fact, chosen.get(key))
    return chosen


def unit_for(field: str) -> str:
    if field == "eps_diluted":
        return "USD/shares"
    if field in {"shares_diluted", "shares_end"}:
        return "shares"
    return "USD"


def store_value(field: str, fact: dict) -> int | float:
    value = fact["val"]
    if field in ABS_FIELDS:
        value = abs(value)
    if field == "eps_diluted":
        return float(value)
    return int(round(value))


def source_of(fact: dict) -> dict:
    return {
        "concept": fact["concept"],
        "accn": fact.get("accn"),
        "filed": fact.get("filed"),
        "form": fact.get("form"),
        "fp": fact.get("fp"),
        "start": fact.get("start"),
        "end": fact.get("end"),
    }


def add_cash_measures(record: dict) -> None:
    cfo, capex, sbc = record.get("cfo"), record.get("capex"), record.get("sbc")
    record["simplified_cash"] = None if cfo is None or capex is None else cfo - capex
    record["cash_after_sbc"] = None if record["simplified_cash"] is None or sbc is None else record["simplified_cash"] - sbc
    parts = [record.get(name) for name in (
        "cash", "securities_current", "securities_noncurrent", "commercial_paper", "debt_current", "debt_long"
    )]
    if any(part is None for part in parts):
        record["net_cash"] = None
    else:
        cash, current, noncurrent, paper, debt_current, debt_long = parts
        record["net_cash"] = cash + current + noncurrent - paper - debt_current - debt_long


def choose_duration(usgaap: dict, names: list[str], unit: str, annual: bool) -> dict:
    per_concept = [select_duration(concept_facts(usgaap, [name], unit), annual) for name in names]
    chosen = {}
    for concept in per_concept:
        for key, fact in concept.items():
            if key not in chosen:
                chosen[key] = fact
    return chosen


def build_statements(usgaap: dict) -> tuple[list[dict], list[dict]]:
    annual_flow = {}
    quarter_flow = {}
    for field, names in FLOW.items():
        for end, fact in choose_duration(usgaap, names, unit_for(field), True).items():
            bucket = annual_flow.setdefault(end, {})
            bucket[field] = (store_value(field, fact), source_of(fact), fact)
        for (end, fp), fact in choose_duration(usgaap, names, unit_for(field), False).items():
            bucket = quarter_flow.setdefault((end, fp), {})
            bucket[field] = (store_value(field, fact), source_of(fact), fact)
    annual_instant = {}
    quarter_instant = {}
    for field, names in INSTANT.items():
        rows = concept_facts(usgaap, names, unit_for(field))
        for end, fact in select_instant(rows, True).items():
            bucket = annual_instant.setdefault(end, {})
            if field not in bucket:
                bucket[field] = (store_value(field, fact), source_of(fact))
        for key, fact in select_instant(rows, False).items():
            bucket = quarter_instant.setdefault(key, {})
            if field not in bucket:
                bucket[field] = (store_value(field, fact), source_of(fact))

    annual = []
    for end in sorted(annual_flow):
        if fiscal_year(end) < 2016:
            continue
        fields = annual_flow[end]
        anchor = fields["revenue"][2] if "revenue" in fields else next(iter(fields.values()))[2]
        record = {
            "fy": fiscal_year(end),
            "fp": "FY",
            "period_start": anchor.get("start"),
            "period_end": end,
            "form": anchor.get("form"),
            "filed": anchor.get("filed"),
            "derived": False,
            "sources": {},
        }
        for field, (value, source, _fact) in fields.items():
            record[field] = value
            record["sources"][field] = source
        for field, (value, source) in annual_instant.get(end, {}).items():
            record[field] = value
            record["sources"][field] = source
        if record.get("gross_profit") is None and record.get("revenue") is not None and record.get("cost") is not None:
            record["gross_profit"] = record["revenue"] - record["cost"]
            record["sources"]["gross_profit"] = {"concept": "revenue-minus-cost", "end": end}
        if record.get("shares_end") is None and record.get("shares_diluted") is not None:
            record["shares_end"] = record["shares_diluted"]
            record["shares_end_basis"] = "WeightedAverageNumberOfDilutedSharesOutstanding"
        else:
            record["shares_end_basis"] = "CommonStockSharesOutstanding" if record.get("shares_end") is not None else None
        add_cash_measures(record)
        annual.append(record)

    ends = [row["period_end"] for row in annual]
    # Include the prior year-end as a boundary even when that year is before the window.
    prior_rows = sorted(end for end in annual_flow if fiscal_year(end) == 2015)
    boundaries = prior_rows[-1:] + ends
    quarters = []
    annual_by_end = {row["period_end"]: row for row in annual}
    for index, end in enumerate(ends):
        previous = boundaries[index]
        group = []
        for (q_end, fp), fields in quarter_flow.items():
            if previous < q_end <= end:
                group.append((q_end, fp, fields))
        group.sort()
        by_fp = {}
        for q_end, fp, fields in group:
            by_fp[fp] = (q_end, fields)
        for fp in ("Q1", "Q2", "Q3"):
            if fp not in by_fp:
                continue
            q_end, fields = by_fp[fp]
            anchor = fields["revenue"][2] if "revenue" in fields else next(iter(fields.values()))[2]
            record = {
                "fy": fiscal_year(end),
                "fp": fp,
                "period_start": anchor.get("start"),
                "period_end": q_end,
                "form": anchor.get("form"),
                "filed": anchor.get("filed"),
                "derived": False,
                "sources": {},
            }
            for field, (value, source, _fact) in fields.items():
                record[field] = value
                record["sources"][field] = source
            for field, (value, source) in quarter_instant.get((q_end, fp), {}).items():
                record[field] = value
                record["sources"][field] = source
            if record.get("gross_profit") is None and record.get("revenue") is not None and record.get("cost") is not None:
                record["gross_profit"] = record["revenue"] - record["cost"]
                record["sources"]["gross_profit"] = {"concept": "revenue-minus-cost", "end": q_end}
            add_cash_measures(record)
            quarters.append(record)
        year = annual_by_end[end]
        derived = {
            "fy": year["fy"],
            "fp": "Q4",
            "period_start": None,
            "period_end": end,
            "form": year["form"],
            "filed": year["filed"],
            "derived": True,
            "sources": {},
        }
        ready = all(fp in by_fp and by_fp[fp][1].get(field) is not None for fp in ("Q1", "Q2", "Q3") for field in ("revenue",))
        for field in FLOW_DERIVE:
            parts = []
            complete = True
            for fp in ("Q1", "Q2", "Q3"):
                if fp not in by_fp or field not in by_fp[fp][1]:
                    complete = False
                    break
                parts.append(by_fp[fp][1][field][0])
            if complete and year.get(field) is not None:
                derived[field] = year[field] - sum(parts)
                derived["sources"][field] = {"concept": "fy-minus-q1-q2-q3", "end": end}
            else:
                derived[field] = None
        if "Q3" in by_fp:
            derived["period_start"] = (date.fromisoformat(by_fp["Q3"][0]) + timedelta(days=1)).isoformat()
        for field in INSTANT:
            if year.get(field) is not None:
                derived[field] = year[field]
                derived["sources"][field] = year["sources"].get(field)
        if derived.get("gross_profit") is None and derived.get("revenue") is not None and derived.get("cost") is not None:
            derived["gross_profit"] = derived["revenue"] - derived["cost"]
        derived["eps_diluted"] = None
        derived["shares_diluted"] = None
        add_cash_measures(derived)
        if ready:
            quarters.append(derived)
    fill_cumulative_quarters(usgaap, quarters, annual)
    return annual, quarters


def cumulative_value(usgaap: dict, field: str, end: str, low: int, high: int):
    chosen = None
    for name in FLOW[field]:
        for fact in concept_facts(usgaap, [name], unit_for(field)):
            if fact.get("end") != end or fact.get("form") not in {"10-Q", "10-Q/A"} or not fact.get("start"):
                continue
            if not low <= days_between(fact["start"], fact["end"]) <= high:
                continue
            chosen = prefer(fact, chosen)
        if chosen and chosen["concept"] == FLOW[field][0]:
            break
    if chosen is None:
        return None
    return store_value(field, chosen), source_of(chosen)


def fill_cumulative_quarters(usgaap: dict, quarters: list[dict], annual: list[dict]) -> None:
    """Apple often tags Q2/Q3 cash flow as year-to-date. Derive the quarter from that cumulative fact."""
    by_key = {(row["fy"], row["fp"]): row for row in quarters}
    years = {row["fy"]: row for row in annual}
    for row in quarters:
        if row["fp"] not in {"Q2", "Q3"}:
            continue
        q1 = by_key.get((row["fy"], "Q1"))
        priors = [q1] if row["fp"] == "Q2" else [q1, by_key.get((row["fy"], "Q2"))]
        bounds = (160, 200) if row["fp"] == "Q2" else (250, 290)
        if any(item is None for item in priors):
            continue
        for field in FLOW_DERIVE:
            if row.get(field) is not None or any(item.get(field) is None for item in priors):
                continue
            found = cumulative_value(usgaap, field, row["period_end"], *bounds)
            if found is None:
                continue
            value, source = found
            row[field] = value - sum(item[field] for item in priors)
            row["sources"][field] = {**source, "method": "ytd-minus-prior-quarters"}
        add_cash_measures(row)
    for row in quarters:
        if row["fp"] != "Q4":
            continue
        year = years.get(row["fy"])
        parts = [by_key.get((row["fy"], fp)) for fp in ("Q1", "Q2", "Q3")]
        if year is None or any(item is None for item in parts):
            continue
        for field in FLOW_DERIVE:
            if year.get(field) is None or any(item.get(field) is None for item in parts):
                row[field] = None if row.get(field) is None else row[field]
                continue
            row[field] = year[field] - sum(item[field] for item in parts)
            row["sources"][field] = {"concept": "fy-minus-q1-q2-q3", "end": row["period_end"]}
        add_cash_measures(row)


def plain_text(document: str) -> str:
    text = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", document)
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text)


def legacy_segments(path: Path, filed: str) -> list[dict]:
    text = plain_text(path.read_text(errors="replace"))
    match = re.search(r"(\d{4}) Change (\d{4}) Change (\d{4}) Net Sales by Reportable Segment:(.*?)Unit Sales", text)
    if not match:
        return []
    years = [int(match.group(i)) for i in (1, 2, 3)]
    blob = match.group(4)
    positions = []
    for key, label in LEGACY_LABELS:
        found = re.search(rf"(?<![A-Za-z]){re.escape(label)}(?![A-Za-z])", blob)
        if found:
            positions.append((found.start(), key))
    positions.sort()
    rows = []
    for index, (start, key) in enumerate(positions):
        stop = positions[index + 1][0] if index + 1 < len(positions) else len(blob)
        numbers = [int(item.replace(",", "")) * 1_000_000 for item in re.findall(r"\d{1,3}(?:,\d{3})+", blob[start:stop])]
        if len(numbers) < 3:
            continue
        for year, value in zip(years, numbers[:3]):
            rows.append({"fy": year, "field": key, "value": value, "source_file": path.name, "filed": filed, "method": "html-table"})
    return rows


def ixbrl_segments(path: Path, filed: str) -> list[dict]:
    document = path.read_text(errors="replace")
    contexts = {}
    for match in re.finditer(r"<xbrli:context[^>]*id=\"([^\"]+)\"[^>]*>(.*?)</xbrli:context>", document):
        body = match.group(2)
        start = re.search(r"<xbrli:startDate>([^<]+)", body)
        end = re.search(r"<xbrli:endDate>([^<]+)", body)
        members = re.findall(r"<[^>]*explicitMember[^>]*>([^<]+)", body)
        contexts[match.group(1)] = (start.group(1) if start else None, end.group(1) if end else None, members)
    rows = []
    for match in re.finditer(r"<ix:nonFraction\b([^>]*)>(.*?)</ix:nonFraction>", document, re.S):
        attrs, raw = match.group(1), re.sub(r"<[^>]+>", "", match.group(2))
        name = re.search(r'name="([^"]+)"', attrs)
        cref = re.search(r'contextRef="([^"]+)"', attrs)
        if not name or not cref or cref.group(1) not in contexts:
            continue
        concept = name.group(1).split(":")[-1]
        if concept not in {"RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "CostOfGoodsAndServicesSold", "GrossProfit"}:
            continue
        start, end, members = contexts[cref.group(1)]
        relevant = [member for member in members if member in MEMBER]
        if not start or not end or len(relevant) != 1:
            continue
        if not 350 <= days_between(start, end) <= 380:
            continue
        number = raw.replace(",", "").replace(" ", "").strip()
        if not re.fullmatch(r"-?\d+(?:\.\d+)?", number):
            continue
        value = float(number)
        scale = re.search(r'scale="(-?\d+)"', attrs)
        if scale:
            value *= 10 ** int(scale.group(1))
        if re.search(r'sign="-"', attrs):
            value = -value
        group, field = MEMBER[relevant[0]]
        rows.append({
            "group": group,
            "fy": fiscal_year(end),
            "period_end": end,
            "field": field,
            "concept": concept,
            "value": int(round(value)),
            "source_file": path.name,
            "filed": filed,
            "method": "ixbrl",
        })
    return rows


def assemble_segments(annual: list[dict]) -> dict:
    index = json.loads((RAW / "10k-index.json").read_text())
    by_file = {f"{row['fiscal_year']}-{row['accessionNumber']}.htm": row for row in index}
    collected = []
    for path in sorted((RAW / "10k").glob("*.htm")):
        meta = by_file.get(path.name)
        if not meta:
            continue
        document = path.read_text(errors="replace")
        if "ix:nonFraction" in document:
            collected.extend(ixbrl_segments(path, meta["filingDate"]))
        else:
            for row in legacy_segments(path, meta["filingDate"]):
                year = next((item for item in annual if item["fy"] == row["fy"]), None)
                if year is None:
                    continue
                group = "geography" if row["field"] in {"americas", "europe", "greater_china", "japan", "rest_of_asia_pacific"} else "product"
                collected.append({**row, "group": group, "period_end": year["period_end"]})
    chosen = {}
    for row in collected:
        key = (row["group"], row["period_end"], row["field"], row["concept"] if row["method"] == "ixbrl" else "revenue")
        current = chosen.get(key)
        if current is None or row["filed"] > current["filed"]:
            chosen[key] = row
    grouped = {"product": {}, "geography": {}}
    for row in sorted(chosen.values(), key=lambda item: item["filed"]):
        bucket = grouped[row["group"]].setdefault(row["period_end"], {
            "fy": row["fy"], "period_end": row["period_end"], "source_file": row["source_file"], "filed": row["filed"], "method": row["method"],
        })
        if row["filed"] >= bucket["filed"]:
            bucket["source_file"] = row["source_file"]
            bucket["filed"] = row["filed"]
            bucket["method"] = row["method"]
        concept = row.get("concept")
        if concept == "CostOfGoodsAndServicesSold":
            bucket[f"cost_{row['field']}"] = row["value"]
        elif concept == "GrossProfit":
            bucket[f"gross_{row['field']}"] = row["value"]
        elif concept == "SalesRevenueNet" and row["field"] in bucket:
            continue
        else:
            bucket[row["field"]] = row["value"]
    annual_revenue = {row["period_end"]: row.get("revenue") for row in annual}
    for group in grouped.values():
        for row in group.values():
            revenue = annual_revenue.get(row["period_end"])
            if row.get("wearables") is not None:
                row["other_products"] = None
            residual = row.get("wearables") if row.get("wearables") is not None else row.get("other_products")
            parts = [row.get("iphone"), row.get("mac"), row.get("ipad"), row.get("services"), residual]
            present = [part for part in parts if part is not None]
            row["reported_parts"] = len(present)
            row["parts_sum"] = sum(present) if present else None
            row["reconciled_to_revenue"] = revenue is not None and row["parts_sum"] is not None and abs(row["parts_sum"] - revenue) <= 1_000_000
    return {
        "product": [grouped["product"][key] for key in sorted(grouped["product"]) if grouped["product"][key]["fy"] >= 2016],
        "geography": [grouped["geography"][key] for key in sorted(grouped["geography"]) if grouped["geography"][key]["fy"] >= 2016],
    }


def installed_base_quote() -> dict | None:
    index = json.loads((RAW / "10k-index.json").read_text())
    latest = max(index, key=lambda row: row["fiscal_year"])
    path = RAW / "10k" / f"{latest['fiscal_year']}-{latest['accessionNumber']}.htm"
    text = plain_text(path.read_text(errors="replace"))
    match = re.search(r".{0,180}(active devices|installed base).{0,180}", text, re.I)
    if not match:
        return None
    sentence = match.group(0).strip()
    if not re.search(r"\d", sentence):
        return {"quote": None, "reason": "原文提到安装基数，但该句没有数字", "source_file": path.name, "filed": latest["filingDate"]}
    return {"quote": sentence, "source_file": path.name, "filed": latest["filingDate"]}


def extract_company(raw_dir: Path = RAW) -> dict:
    del raw_dir
    usgaap = load_facts()
    annual, quarters = build_statements(usgaap)
    segments = assemble_segments(annual)
    return {
        "entity": "Apple Inc.",
        "cik": "0000320193",
        "ticker": "AAPL",
        "extracted_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "02_原始资料/sec/raw/companyfacts.json",
        "annual": annual,
        "quarters": quarters,
        "segments": segments,
        "installed_base": installed_base_quote(),
    }


def main() -> None:
    document = extract_company()
    OUT.write_text(json.dumps(document, ensure_ascii=False, indent=2))
    print(f"annual {len(document['annual'])} quarters {len(document['quarters'])} product years {len(document['segments']['product'])}")


if __name__ == "__main__":
    main()
