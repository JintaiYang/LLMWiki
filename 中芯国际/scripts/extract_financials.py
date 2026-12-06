import json
from pathlib import Path
import common

UNIT_SCALE = {"元": 1, "万元": 10_000, "亿元": 100_000_000}
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"


def pick(row, names, scale):
    found_empty = None
    for name in names:
        if name not in row:
            continue
        value = common.to_float(row.get(name))
        if value is not None:
            return name, value * scale
        if found_empty is None:
            found_empty = name
    if found_empty is not None:
        return found_empty, None
    return None, None


def index_rows(records, scale):
    out = {}
    for row in records:
        period = common.norm_period(row.get("报告日"))
        if period is None:
            continue
        values, columns = {}, {}
        for field, names in common.FIELD_COLUMNS.items():
            column, value = pick(row, names, scale)
            if field == "capex" and value is not None:
                value = abs(value)
            values[field] = value
            if column:
                columns[field] = column
        gross, gross_source = common.resolve_gross(values.get("gross_profit"), values.get("revenue"), values.get("cost"))
        values["gross_profit"] = gross
        values["gross_profit_source"] = gross_source
        values["owner_cash"] = common.owner_cash(values.get("cfo"), values.get("capex"))
        values["columns"] = columns
        values["period"] = period
        out[period] = values
    return out


def apply_identity(balance_index):
    accepted, rejected = {}, []
    for period, row in balance_index.items():
        status, gap = common.assess_identity(row.get("assets"), row.get("liabilities"), row.get("equity"))
        row["identity"] = status
        row["identity_gap"] = gap
        row["displayed"] = status != "fail"
        if status == "fail":
            limit = None if row.get("assets") is None else max(10_000, row["assets"] * 0.0001)
            rejected.append({"period": period, "gap": gap, "limit": limit})
        else:
            accepted[period] = row
    return accepted, rejected


def merge_period(period, income, cash, balance, dividends, par_ok):
    base = {field: None for field in list(common.FIELD_COLUMNS) + ["owner_cash", "gross_profit_source"]}
    columns = {}
    for source in (income, cash, balance):
        if not source:
            continue
        for field, value in source.items():
            if field in common.FIELD_COLUMNS and value is not None:
                base[field] = value
            if field == "columns":
                columns.update(value)
        if source.get("gross_profit_source"):
            base["gross_profit_source"] = source.get("gross_profit_source")
    base["period"] = period
    base["columns"] = columns
    base["identity"] = balance.get("identity") if balance else "fail"
    base["identity_gap"] = balance.get("identity_gap") if balance else None
    base["displayed"] = bool(balance and balance.get("displayed"))
    base["owner_cash"] = common.owner_cash(base.get("cfo"), base.get("capex"))
    base["debt_total"] = common.debt_total(base)
    dividend = dividends.get(period)
    if base.get("dividend") is None and dividend:
        base["dividend"] = dividend["value"]
        base["dividend_source"] = dividend["source"]
    elif base.get("dividend") is not None:
        base["dividend_source"] = base["columns"].get("dividend")
    else:
        base["dividend_source"] = None
    base["capital_stock"] = base.get("shares")
    if not par_ok:
        base["shares"] = None
    return base


def build_extract(snapshots, par, dividends, segments, price, shares_override=None):
    scale = UNIT_SCALE.get(snapshots.get("unit"))
    if scale is None:
        raise ValueError("unit")
    par_ok = bool(par and par.get("value") == 1.0)
    income = index_rows(snapshots["income"], scale)
    cash = index_rows(snapshots["cashflow"], scale)
    balance, rejected = apply_identity(index_rows(snapshots["balance"], scale))
    periods = set(income) | set(cash) | set(balance)
    ytd = {}
    for period in periods:
        if period not in balance:
            continue
        ytd[period] = merge_period(period, income.get(period), cash.get(period), balance.get(period), dividends, par_ok)
    annual = {period: row for period, row in ytd.items() if period.endswith("1231")}
    quarters = {}
    for period, row in ytd.items():
        if period.endswith("0331"):
            quarter = dict(row)
            quarters[period] = quarter
            continue
        year, md = period[:4], period[4:]
        previous_md = {"0630": "0331", "0930": "0630", "1231": "0930"}[md]
        previous = ytd.get(year + previous_md)
        if previous is None:
            continue
        flowed = common.single_quarter(row, previous)
        quarter = dict(row)
        for field in common.FLOW_FIELDS:
            quarter[field] = flowed[field]
        quarter["owner_cash"] = common.owner_cash(quarter.get("cfo"), quarter.get("capex"))
        quarter["gross_profit"], quarter["gross_profit_source"] = common.resolve_gross(
            None, quarter.get("revenue"), quarter.get("cost")
        )
        quarters[period] = quarter
    shares = None
    latest = max(annual) if annual else None
    if latest and par_ok:
        shares = annual[latest].get("shares")
    result = {
        "company": "中芯国际集成电路制造有限公司",
        "tickers": ["688981.SH", "00981.HK"],
        "as_of": "2026-12-06",
        "unit": "CNY",
        "par": par if par_ok else None,
        "price": price,
        "annual": annual,
        "quarters": quarters,
        "ytd": ytd,
        "segments": segments,
        "rejected": rejected,
        "shares_latest": shares,
    }
    if shares_override and shares_override.get("count"):
        result["shares_latest"] = shares_override["count"]
        result["shares_disclosure"] = shares_override
    return result


SHARES = {
    "count": 8_562_345_591,
    "date": "2026-09-30",
    "source": "02_原始资料/定期报告/N1225669092.txt",
    "page": 7,
    "a_shares": 2_547_775_982,
    "h_shares": 6_014_569_609,
    "note": "普通股每股面值 0.004 美元，实收资本不是股数。行情日 2026-12-04 的精确股本未知，估值分母用这份季报已发行股份。",
    "year_end_2025": 8_000_408_035,
    "year_end_2025_source": "02_原始资料/定期报告/N1225037057.txt",
    "year_end_2025_page": 111,
}


def load_segments():
    path = RAW / "ak_segments.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text())
    grouped = {}
    for record in payload.get("records") or []:
        period = common.norm_period(str(record.get("报告日期", "")).replace("-", "")[:8])
        name = str(record.get("主营构成") or "")
        if period is None or not name or name.startswith("其中"):
            continue
        grouped.setdefault(period, {"lines": [], "source": "02_原始资料/AKShare/20261206/ak_segments.json"})
        grouped[period]["lines"].append({
            "name": name,
            "dimension": record.get("分类类型") or "未分类",
            "revenue": common.to_float(record.get("主营收入")),
            "margin": common.to_float(record.get("毛利率")),
            "share": common.to_float(record.get("收入比例")),
        })
    return grouped


def main():
    def load(name):
        path = RAW / f"{name}.json"
        if not path.exists():
            raise SystemExit(f"缺少 {path}")
        payload = json.loads(path.read_text())
        if payload.get("error"):
            raise SystemExit(payload["error"])
        return payload["records"]

    price = None
    price_path = ROOT / "02_原始资料" / "price.json"
    if price_path.exists():
        price = json.loads(price_path.read_text())
    extract = build_extract(
        {"income": load("sina_income"), "balance": load("sina_balance"), "cashflow": load("sina_cashflow"), "unit": "元"},
        par=None,
        dividends={},
        segments=load_segments(),
        price=price,
        shares_override=SHARES,
    )
    extract["dividend_proposal"] = {
        "year": "2025",
        "amount": 0,
        "status": "预案，尚待股东大会",
        "source": "02_原始资料/定期报告/N1225037057.txt",
        "page": 2,
    }
    extract["unit_check"] = "2026 年第三季度报告写明单位为人民币千元。60,618,050 千元与新浪 20260930 营业收入 60618050000 元一致，快照按元使用。"
    out = ROOT / "02_原始资料" / "extract.json"
    out.write_text(json.dumps(extract, ensure_ascii=False, indent=2))
    latest = max(extract["annual"])
    row = extract["annual"][latest]
    print("extract", latest, "revenue", row.get("revenue"), "owner_cash", row.get("owner_cash"), "identity", row.get("identity"), "rejected", len(extract["rejected"]))


if __name__ == "__main__":
    main()
