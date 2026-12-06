"""创新药收入、研发投入、利润到现金。状态是机械结果，待人确认。"""
import common


def innov_value(extract, period):
    block = (extract.get("innovative") or {}).get(period) or {}
    if block.get("value") is not None:
        return block["value"], "创新药销售收入"
    for line in ((extract.get("segments") or {}).get(period) or {}).get("lines") or []:
        if "创新药" in (line.get("name") or "") and line.get("revenue") is not None:
            return line["revenue"], line["name"]
    return None, None


def proposition_status(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed")}
    latest = max(annual) if annual else None
    result = {
        "prop1": {"status": "待验证", "line": None, "evidence": []},
        "prop2": {"status": "待验证", "line": "rd", "evidence": []},
        "prop3": {"status": "待验证", "line": "owner_cash", "evidence": []},
    }
    if latest is None:
        return result
    year = int(latest[:4])

    def key(offset):
        return f"{year - offset}1231"

    now, line = innov_value(extract, latest)
    result["prop1"]["line"] = line
    prev = innov_value(extract, key(1))[0]
    prev2 = innov_value(extract, key(2))[0]
    back = innov_value(extract, key(5))[0]
    if None not in (now, prev, prev2) and now < prev and prev < prev2:
        result["prop1"]["status"] = "已证伪"
    elif None not in (now, prev, back) and common.yoy(now, prev) is not None and common.yoy(now, prev) > 0 and now > back:
        result["prop1"]["status"] = "部分验证"

    def rd(offset):
        return annual.get(key(offset), {}).get("rd")

    rd_now, rd_prev, rd_prev2, rd_back = rd(0), rd(1), rd(2), rd(5)
    if None not in (rd_now, rd_prev, rd_prev2) and rd_now < rd_prev and rd_prev < rd_prev2:
        result["prop2"]["status"] = "已证伪"
    elif None not in (rd_now, rd_prev, rd_back) and common.yoy(rd_now, rd_prev) is not None and common.yoy(rd_now, rd_prev) > 0 and rd_now > rd_back:
        result["prop2"]["status"] = "部分验证"

    cash_now = annual.get(latest, {}).get("owner_cash")
    cash_prev = annual.get(key(1), {}).get("owner_cash")
    dividend = annual.get(latest, {}).get("dividend")
    if cash_now is not None and cash_prev is not None and cash_now < 0 and cash_prev < 0:
        result["prop3"]["status"] = "已证伪"
    elif cash_now is not None and dividend is not None and cash_now > 0 and dividend > 0:
        result["prop3"]["status"] = "部分验证"
    return result
