import common

NAMED = ("奶粉及奶制品", "冷饮产品")


def choose_lines(lines):
    named = [line for line in lines if line.get("revenue") is not None]
    names = [line["name"] for line in named]
    if "液体乳" in names:
        primary = "液体乳"
    elif named:
        primary = max(named, key=lambda line: line["revenue"])["name"]
    else:
        return None, []
    if all(name in names for name in NAMED):
        secondary = list(NAMED)
    elif any(name in names for name in NAMED):
        secondary = [name for name in NAMED if name in names]
    else:
        secondary = [name for name in names if name != primary]
    return primary, secondary


def line_revenue(segments, period, name):
    for line in (segments.get(period) or {}).get("lines") or []:
        if line.get("name") == name:
            return line.get("revenue")
    return None


def proposition_status(extract):
    annual = {key: row for key, row in extract.get("annual", {}).items() if row.get("displayed")}
    segments = extract.get("segments") or {}
    latest = max(annual) if annual else None
    result = {
        "prop1": {"status": "待验证", "line": None, "evidence": []},
        "prop2": {"status": "待验证", "line": [], "evidence": []},
        "prop3": {"status": "待验证", "line": "owner_cash", "evidence": []},
    }
    if latest is None:
        return result
    year = int(latest[:4])

    def key(offset):
        return f"{year - offset}1231"

    primary, secondary = choose_lines((segments.get(latest) or {}).get("lines") or [])
    result["prop1"]["line"] = primary
    result["prop2"]["line"] = secondary
    if primary:
        now, prev, prev2, back = (line_revenue(segments, key(n), primary) for n in (0, 1, 2, 5))
        if None not in (now, prev, prev2) and now < prev and prev < prev2:
            result["prop1"]["status"] = "已证伪"
        elif None not in (now, prev, back) and common.yoy(now, prev) is not None and common.yoy(now, prev) > 0 and now > back:
            result["prop1"]["status"] = "部分验证"

    def secondary_sum(period):
        if not secondary:
            return None
        total = 0.0
        for name in secondary:
            value = line_revenue(segments, period, name)
            if value is None:
                return None
            total += value
        return total

    def share(period, total):
        revenue = annual.get(period, {}).get("revenue")
        if not (segments.get(period) or {}).get("shares_ok") or total is None or revenue is None or revenue <= 0:
            return None
        return total / revenue

    if secondary:
        totals = [secondary_sum(key(n)) for n in (0, 1, 2, 5)]
        shares = [share(key(n), total) for n, total in zip((0, 1, 2, 5), totals)]
        combined_yoy = common.yoy(totals[0], totals[1])
        if (None not in shares[:3] and shares[0] < shares[1] and shares[1] < shares[2]) or (combined_yoy is not None and combined_yoy < 0):
            result["prop2"]["status"] = "已证伪"
        elif None not in (shares[0], shares[3]) and shares[0] > shares[3] and combined_yoy is not None and combined_yoy > 0:
            result["prop2"]["status"] = "部分验证"
    cash_now = annual.get(latest, {}).get("owner_cash")
    cash_prev = annual.get(key(1), {}).get("owner_cash")
    dividend = annual.get(latest, {}).get("dividend")
    if cash_now is not None and cash_prev is not None and cash_now < 0 and cash_prev < 0:
        result["prop3"]["status"] = "已证伪"
    elif cash_now is not None and dividend is not None and cash_now > 0 and dividend > 0:
        result["prop3"]["status"] = "部分验证"
    return result
