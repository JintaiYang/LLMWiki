"""三条命题的机械状态。已验证留给人确认。"""
import common

CHINA_NAMES = ("中国区", "中国大陆及香港", "中国内地及香港", "中国内地及中国香港")


def gross_margin(row):
    revenue, cost = row.get("revenue"), row.get("cost")
    if revenue is None or cost is None or revenue <= 0:
        return None
    return (revenue - cost) / revenue


def china_line(segments, period):
    lines = (segments.get(period) or {}).get("lines") or []
    named = [line for line in lines if line.get("dimension") == "按地区分类" and line.get("name") in CHINA_NAMES and line.get("revenue") is not None]
    if not named:
        return None
    return max(named, key=lambda line: line["revenue"])


def proposition_status(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed")}
    segments = extract.get("segments") or {}
    latest = max(annual) if annual else None
    result = {
        "prop1": {"status": "待验证", "line": "营业收入与毛利率"},
        "prop2": {"status": "待验证", "line": None},
        "prop3": {"status": "待验证", "line": "owner_cash"},
    }
    if latest is None:
        return result
    year = int(latest[:4])

    def key(offset):
        return f"{year - offset}1231"

    now, prev, prev2 = (annual.get(key(n)) for n in (0, 1, 2))
    yoy_now = common.yoy((now or {}).get("revenue"), (prev or {}).get("revenue"))
    yoy_prev = common.yoy((prev or {}).get("revenue"), (prev2 or {}).get("revenue"))
    margin_now, margin_prev = gross_margin(now or {}), gross_margin(prev or {})
    if yoy_now is not None and yoy_prev is not None and yoy_now < 0 and yoy_prev < 0:
        result["prop1"]["status"] = "已证伪"
    elif yoy_now is not None and yoy_now > 0 and margin_now is not None and margin_prev is not None and margin_now >= margin_prev:
        result["prop1"]["status"] = "部分验证"

    current_china, prior_china, older_china = (china_line(segments, key(n)) for n in (0, 1, 2))
    result["prop2"]["line"] = None if current_china is None else current_china["name"]
    if current_china and prior_china and current_china["name"] == prior_china["name"]:
        share_now, share_prev = current_china.get("share"), prior_china.get("share")
        china_yoy = common.yoy(current_china.get("revenue"), prior_china.get("revenue"))
        share_down = None
        if older_china and older_china["name"] == current_china["name"] and None not in (share_now, share_prev, older_china.get("share")):
            share_down = share_now < share_prev < older_china["share"]
        if share_down:
            result["prop2"]["status"] = "已证伪"
        elif china_yoy is not None and china_yoy > 0 and None not in (share_now, share_prev) and share_now >= share_prev:
            result["prop2"]["status"] = "部分验证"

    cash_now = (now or {}).get("owner_cash")
    cash_prev = (prev or {}).get("owner_cash")
    dividend = (now or {}).get("dividend")
    if cash_now is not None and cash_prev is not None and cash_now < 0 and cash_prev < 0:
        result["prop3"]["status"] = "已证伪"
    elif cash_now is not None and dividend is not None and cash_now > 0 and dividend > 0:
        result["prop3"]["status"] = "部分验证"
    return result
