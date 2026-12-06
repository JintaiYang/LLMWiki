import json
from pathlib import Path
import common

UNIT_SCALE = {"元": 1, "万元": 10_000, "亿元": 100_000_000}
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"


def pick(row, names, scale):
    for name in names:
        if name in row and common.to_float(row.get(name)) is not None:
            return name, common.to_float(row.get(name)) * scale
        if name in row and row.get(name) in (None, "", "--"):
            return name, None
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
    if not par_ok:
        base["shares"] = None
    return base


def build_extract(snapshots, par, dividends, segments, price, innovative=None, quotes=None):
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
    return {
        "company": "江苏恒瑞医药股份有限公司",
        "ticker": "600276.SH",
        "as_of": "2026-12-06",
        "unit": "CNY",
        "par": par if par_ok else None,
        "price": price,
        "annual": annual,
        "quarters": quarters,
        "ytd": ytd,
        "segments": segments,
        "innovative": innovative or {},
        "quotes": quotes or {},
        "rejected": rejected,
        "shares_latest": shares,
    }


def main():
    import re
    import extract_text
    import fetch_price

    def load(name):
        path = RAW / f"{name}.json"
        if not path.exists():
            raise SystemExit(f"缺少 {path}")
        payload = json.loads(path.read_text())
        if payload.get("error"):
            raise SystemExit(payload["error"])
        return payload["records"]

    reports = ROOT / "02_原始资料" / "定期报告" / "reports.json"
    manifest = json.loads(reports.read_text()) if reports.exists() else []
    par = None
    dividends = {}
    segments = {}
    innovative = {}
    quotes = {}
    quote_date = ""
    for item in manifest:
        if not item.get("txt") or item.get("error"):
            continue
        text = (ROOT / item["txt"]).read_text(errors="replace")
        pages = extract_text.split_pages(text)
        if "年度报告" in item.get("title", "") and "半年度" not in item.get("title", ""):
            found = extract_text.find_par(pages)
            if found and (par is None or item.get("date", "") > par.get("date", "")):
                found["source"] = item["txt"]
                found["date"] = item.get("date", "")
                par = found
            item["_pages"] = pages
        dividend = extract_text.find_dividend(pages)
        if dividend and "年度报告" in item.get("title", "") and "半年度" not in item.get("title", ""):
            year = item["title"]
            import re
            match = re.search(r"(20\d{2})", item["title"])
            if match:
                dividends[match.group(1) + "1231"] = {"value": dividend["value"], "source": f"{item['txt']}#p{dividend['page']}"}
        match = re.search(r"(20\d{2})", item.get("title", ""))
        products, channels, regions = extract_text.find_breakdown(pages)
        if match and (products or channels or regions):
            period = match.group(1) + ("0630" if "半年度" in item["title"] else "1231")
            segments[period] = {
                "lines": products, "channels": channels, "regions": regions,
                "denominator": "revenue", "shares_ok": True, "conflict": None, "source": item["txt"],
            }
        year = match.group(1) if match else None
        innov = extract_text.find_innovative(pages, year)
        if innov and match and "年度报告" in item.get("title", "") and "半年度" not in item.get("title", ""):
            innovative[match.group(1) + "1231"] = {
                "value": innov["value"], "page": innov["page"], "unit": innov["unit"],
                "text": innov.get("text"), "source": item["txt"],
                "includes_tax": innov.get("includes_tax"), "ex_license": innov.get("ex_license"),
            }
        if match and "年度报告" in item.get("title", "") and "半年度" not in item.get("title", "") and item.get("date", "") >= quote_date:
            found_quotes = extract_text.find_quotes(pages)
            if found_quotes:
                quotes = {
                    "id": item.get("id"),
                    "title": item.get("title"),
                    "date": item.get("date"),
                    "source": item.get("txt"),
                    "items": found_quotes,
                }
                quote_date = item.get("date", "")
    price = None
    history = RAW / "a_history.json"
    if history.exists():
        payload = json.loads(history.read_text())
        price = payload.get("selected")
        if price:
            price = {"date": price["date"], "close": price["close"], "source": payload.get("function") or "a_history.json"}
    if par is None:
        latest_shares, latest_period = None, ""
        for row in load("sina_balance"):
            period = common.norm_period(row.get("报告日"))
            shares = common.to_float(row.get("实收资本(或股本)"))
            if period and period.endswith("1231") and shares and period > latest_period:
                latest_shares, latest_period = shares, period
        for item in manifest:
            if latest_period[:4] not in item.get("title", "") or "半年度" in item.get("title", ""):
                continue
            found = extract_text.confirm_par_from_shares(item.get("_pages") or [], latest_shares)
            if found:
                found["source"] = item.get("txt")
                par = found
                break
    ak_path = RAW / "ak_segments.json"
    ak_segments = json.loads(ak_path.read_text())["records"] if ak_path.exists() and not json.loads(ak_path.read_text()).get("error") else []
    segments = extract_text.merge_ak_segments(segments, ak_segments)
    extract = build_extract(
        {"income": load("sina_income"), "balance": load("sina_balance"), "cashflow": load("sina_cashflow"), "unit": "元"},
        par, dividends, segments, price, innovative, quotes,
    )
    for period, block in extract["segments"].items():
        host = extract["annual"].get(period) or extract["ytd"].get(period) or {}
        total = sum(line["revenue"] for line in block.get("lines") or [] if line.get("revenue") is not None)
        revenue, revenue_total = host.get("revenue"), host.get("revenue_total")
        gaps = []
        if revenue is not None:
            gaps.append(abs(total - revenue))
        if revenue_total is not None:
            gaps.append(abs(total - revenue_total))
        block["segment_total"] = total
        block["shares_ok"] = bool(gaps) and min(gaps) <= 1_000_000
        if revenue is not None and abs(total - revenue) <= 1_000_000:
            block["denominator"] = "revenue"
        elif revenue_total is not None and abs(total - revenue_total) <= 1_000_000:
            block["denominator"] = "revenue_total"
    out = ROOT / "02_原始资料" / "extract.json"
    out.write_text(json.dumps(extract, ensure_ascii=False, indent=2))
    print("extract", out, "annual", len(extract["annual"]), "rejected", len(extract["rejected"]))


if __name__ == "__main__":
    main()
