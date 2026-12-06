"""只读三表快照，写出 extract.json。"""
import json
from pathlib import Path

import common

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"


def _accepted_code(period, code):
    code = str(code or "")
    if period.endswith("1231"):
        return code in {"001", "1"}
    if period.endswith("0630"):
        return code in {"002", "2"}
    return False


def collect_items(rows):
    grouped = {}
    conflicts = []
    for row in rows:
        period = common.norm_period(row.get("REPORT_DATE"))
        if period is None or not _accepted_code(period, row.get("DATE_TYPE_CODE")):
            continue
        name = row.get("STD_ITEM_NAME")
        if not name or name in common.IGNORED_DIVIDEND_COLUMNS:
            continue
        amount = common.to_float(row.get("AMOUNT"))
        bucket = grouped.setdefault(period, {})
        if name in USED_NAMES and name in bucket and bucket[name] is not None and amount is not None and abs(bucket[name] - amount) > 1:
            conflicts.append(period)
        elif name not in bucket:
            bucket[name] = amount
    return grouped, set(conflicts)


INCOME_FIELDS = {
    "revenue", "cost", "gross_profit", "selling", "admin", "rd", "other_income", "other_expense",
    "impairment", "interest_income", "finance", "associate", "joint_venture", "operating_income",
    "pretax", "tax", "net_income", "net_income_parent", "eps_basic", "eps_diluted",
}
BALANCE_FIELDS = {
    "cash", "assets", "liabilities", "equity", "equity_parent", "share_capital", "goodwill",
    "associates_equity", "inventory", "receivables", "st_debt", "lt_debt", "bonds",
}
CASH_FIELDS = {"cfo", "capex_ppe", "capex_intangible", "dividend_raw"}
USED_NAMES = {name for names in common.FIELD_COLUMNS.values() for name in names}


def map_period(income_items, balance_items, cash_items):
    period = {}
    columns = {}
    sources = {"income": income_items, "balance": balance_items, "cash": cash_items}
    groups = {"income": INCOME_FIELDS, "balance": BALANCE_FIELDS, "cash": CASH_FIELDS}
    for source_name, fields in groups.items():
        items = sources[source_name]
        for field in fields:
            chosen = next((name for name in common.FIELD_COLUMNS[field] if name in items), None)
            period[field] = None if chosen is None else items[chosen]
            if chosen:
                columns[field] = chosen
    lines = []
    capex = 0.0
    present = False
    for key, label in (("capex_ppe", "购建固定资产"), ("capex_intangible", "购建无形资产及其他资产")):
        if period.get(key) is not None:
            capex += abs(period[key])
            present = True
            lines.append(label)
    period["capex"] = capex if present else None
    period["capex_lines"] = lines
    raw_dividend = period.pop("dividend_raw")
    period["dividend"] = None if raw_dividend is None else abs(raw_dividend)
    period["dividend_source"] = columns.get("dividend_raw")
    gross, source = common.resolve_gross(period.get("gross_profit"), period.get("revenue"), period.get("cost"))
    period["gross_profit"] = gross
    period["gross_profit_source"] = source
    period["shares"] = common.weighted_shares(period.get("net_income_parent"), period.get("eps_basic"))
    period["shares_method"] = "股东应占溢利 / 每股基本盈利" if period["shares"] is not None else None
    period["owner_cash"] = common.owner_cash(period.get("cfo"), period.get("capex"))
    debt, scope = common.loan_total(period.get("st_debt"), period.get("lt_debt"), period.get("bonds"))
    period["debt_total"] = debt
    period["debt_scope"] = scope
    status, gap = common.assess_identity(period.get("assets"), period.get("liabilities"), period.get("equity"))
    period["identity"] = status
    period["identity_gap"] = gap
    period["displayed"] = status in {"pass", "round"}
    period["columns"] = columns
    return period


def _merge(left, right, period, conflicts):
    for name, amount in right.items():
        if name in left and left[name] is not None and amount is not None and abs(left[name] - amount) > 1:
            conflicts.add(period)
        elif name not in left:
            left[name] = amount
    return left


def build_extract(income_rows, balance_rows, cashflow_rows, currency="人民币", price=None, fx=None, segments=None):
    rejected = []
    annual = {}
    ytd = {}
    if currency != "人民币":
        return {
            "company": common.COMPANY,
            "ticker": common.TICKER,
            "as_of": "2026-12-06",
            "unit": None,
            "currency_error": currency,
            "annual": {},
            "ytd": {},
            "halves": {},
            "segments": {},
            "rejected": [],
            "price": price,
            "fx": fx,
            "shares_latest": None,
        }
    income, income_conflicts = collect_items(income_rows)
    balance, balance_conflicts = collect_items(balance_rows)
    cashflow, cash_conflicts = collect_items(cashflow_rows)
    conflicts = set(income_conflicts) | set(balance_conflicts) | set(cash_conflicts)
    periods = sorted(set(income) | set(balance) | set(cashflow))
    for period in periods:
        mapped = map_period(income.get(period, {}), balance.get(period, {}), cashflow.get(period, {}))
        if period in conflicts:
            mapped["displayed"] = False
            mapped["identity"] = "conflict"
        if not mapped["displayed"]:
            rejected.append({
                "period": period,
                "gap": mapped.get("identity_gap"),
                "identity": mapped.get("identity"),
            })
            continue
        if period.endswith("1231"):
            annual[period] = mapped
        ytd[period] = mapped
    halves = {}
    for period, row in annual.items():
        h1 = ytd.get(period[:4] + "0630")
        if not h1:
            continue
        h2 = common.single_quarter(row, h1)
        h2["displayed"] = bool(row.get("displayed") and h1.get("displayed"))
        h2["label"] = "H2"
        if h2["displayed"]:
            halves[period[:4] + "H1"] = dict(h1)
            halves[period[:4] + "H2"] = h2
    latest = max(annual) if annual else None
    return {
        "company": common.COMPANY,
        "ticker": common.TICKER,
        "as_of": "2026-12-06",
        "unit": "CNY",
        "accounting": "国际及香港会计准则",
        "annual": annual,
        "ytd": ytd,
        "halves": halves,
        "segments": segments or {},
        "rejected": rejected,
        "price": price,
        "fx": fx,
        "shares_latest": None if latest is None else annual[latest].get("shares"),
        "latest_annual": latest,
    }


def _load(name):
    path = RAW / name
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _records(payload):
    if not payload:
        return []
    return payload.get("records") or []


def _price(payload):
    if not payload:
        return None
    return payload.get("selected")


def _fx(payload):
    if not payload:
        return None
    return payload.get("selected")


def main():
    meta = _load("em_meta.json") or {}
    currency = meta.get("currency") or "人民币"
    segments_path = ROOT / "02_原始资料" / "segments.json"
    segments = json.loads(segments_path.read_text()) if segments_path.exists() else {}
    extract = build_extract(
        _records(_load("em_income.json")),
        _records(_load("em_balance.json")),
        _records(_load("em_cashflow.json")),
        currency=currency,
        price=_price(_load("a_history.json")),
        fx=_fx(_load("fx_hkd.json")),
        segments=segments.get("periods") if isinstance(segments, dict) else {},
    )
    out = ROOT / "02_原始资料" / "extract.json"
    out.write_text(json.dumps(extract, ensure_ascii=False))
    print(extract.get("latest_annual"), "annual", len(extract["annual"]), "rejected", len(extract["rejected"]))


if __name__ == "__main__":
    main()
