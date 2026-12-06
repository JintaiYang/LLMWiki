"""蒙牛三条命题的机械状态。"""
import common

PRIMARY_WORDS = ("液态奶", "液体奶", "液体乳", "液態奶")
SECONDARY_WORDS = ("冰淇淋", "雪糕", "奶粉", "奶酪", "芝士", "乾酪")


def _match(name, words):
    return any(word in (name or "") for word in words)


def choose_lines(lines):
    named = [line for line in lines if line.get("name") and line.get("revenue") is not None]
    primary_line = next((line for line in named if _match(line["name"], PRIMARY_WORDS)), None)
    if primary_line is None and named:
        primary_line = max(named, key=lambda line: line["revenue"])
    primary = None if primary_line is None else primary_line["name"]
    secondary = [line["name"] for line in named if line["name"] != primary and _match(line["name"], SECONDARY_WORDS)]
    if primary and not secondary:
        secondary = [line["name"] for line in named if line["name"] != primary]
    return primary, secondary


def line_revenue(segments, period, name, missing=None):
    parsed = segments.get(period) or {}
    if not parsed.get("parsed"):
        return None
    for line in parsed.get("lines") or []:
        if line.get("name") == name:
            return line.get("revenue")
    return missing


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
    if primary and (segments.get(latest) or {}).get("parsed"):
        now = line_revenue(segments, key(0), primary)
        prev = line_revenue(segments, key(1), primary)
        prev2 = line_revenue(segments, key(2), primary)
        back = line_revenue(segments, key(5), primary)
        if None not in (now, prev, prev2) and now < prev < prev2:
            result["prop1"]["status"] = "已证伪"
        elif None not in (now, prev, back) and common.yoy(now, prev) is not None and common.yoy(now, prev) > 0 and now > back:
            result["prop1"]["status"] = "部分验证"

    def secondary_sum(period):
        if not secondary or not (segments.get(period) or {}).get("parsed"):
            return None
        total = 0.0
        for name in secondary:
            value = line_revenue(segments, period, name, missing=None)
            if value is None:
                return None
            total += value
        return total

    def share(period, total):
        revenue = annual.get(period, {}).get("revenue")
        lines = (segments.get(period) or {}).get("lines") or []
        segment_total = 0.0
        for line in lines:
            if line.get("revenue") is None:
                return None
            segment_total += line["revenue"]
        if total is None or revenue is None or revenue <= 0 or abs(segment_total - revenue) > 1_000_000:
            return None
        return total / revenue

    if secondary:
        totals = [secondary_sum(key(n)) for n in (0, 1, 2, 5)]
        shares = [share(key(n), total) for n, total in zip((0, 1, 2, 5), totals)]
        combined_yoy = common.yoy(totals[0], totals[1])
        share_down = None not in shares[:3] and shares[0] < shares[1] < shares[2]
        revenue_down = combined_yoy is not None and combined_yoy < 0
        if share_down and revenue_down:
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
