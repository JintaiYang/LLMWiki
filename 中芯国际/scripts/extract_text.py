"""从已入库年报文本读取面值、现金分红和产品分项。"""
import re

PRODUCTS = ("液体乳", "奶粉及奶制品", "冷饮产品", "其他产品")


def split_pages(text):
    if "=== PDF页" in text:
        parts = re.split(r"\n=== PDF页 (\d+) ===\n", text)
        pages = []
        if parts[0].strip():
            pages.append(parts[0])
        for index in range(1, len(parts), 2):
            pages.append(parts[index + 1] if index + 1 < len(parts) else "")
        return pages or [text]
    return text.split("\f") or [text]


def find_par(pages):
    patterns = (
        r"每股面值\s*(?:人民币\s*)?1(?:\.0+)?\s*元",
        r"面值\s*人民币\s*1(?:\.0+)?\s*元",
        r"每股人民币\s*1(?:\.0+)?\s*元",
    )
    for index, page in enumerate(pages, start=1):
        if any(re.search(pattern, page) for pattern in patterns):
            return {"value": 1.0, "page": index, "source": "par"}
    return None


def confirm_par_from_shares(pages, shares):
    if not shares:
        return None
    for index, page in enumerate(pages, start=1):
        for match in re.finditer(r"总股本\s*([0-9,]+(?:\.[0-9]+)?)\s*股", page):
            count = float(match.group(1).replace(",", ""))
            if abs(count - shares) <= 1:
                return {"value": 1.0, "page": index, "source": "总股本与实收资本一致"}
    return None


def find_dividend(pages):
    patterns = (
        ("本年度派发现金红利总额", r"本年度派发现金红利总额为([0-9,]+(?:\.[0-9]+)?)元"),
        ("现金分红总额", r"现金分红总额([0-9,]+(?:\.[0-9]+)?)元"),
        ("拟派发现金红利总额", r"拟派发现金红利总额为([0-9,]+(?:\.[0-9]+)?)元"),
    )
    for index, page in enumerate(pages, start=1):
        flat = re.sub(r"\s+", "", page)
        if "偿付利息" in flat and "现金分红总额" not in flat and "派发现金红利总额" not in flat:
            continue
        for source, pattern in patterns:
            match = re.search(pattern, flat)
            if match:
                return {"value": float(match.group(1).replace(",", "")), "page": index, "source": source}
    return None


def find_segments(pages):
    found = {}
    pattern = re.compile(
        r"(液体乳|奶粉及奶制品|冷饮产品|其他产品)\s+([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)\s+([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)"
    )
    for index, page in enumerate(pages, start=1):
        if "分产品" not in page:
            continue
        for match in pattern.finditer(page):
            name = match.group(1)
            revenue = float(match.group(2).replace(",", ""))
            cost = float(match.group(3).replace(",", ""))
            if revenue < 1_000_000:
                continue
            previous = found.get(name)
            if previous is None or revenue > previous["revenue"]:
                found[name] = {"name": name, "revenue": revenue, "cost": cost, "gross_margin": None, "page": index, "source": "pdf"}
    return list(found.values())


def merge_ak_segments(pdf_segments, records):
    """PDF 已解析的报告期保留 PDF。PDF 没有的年份不拿接口数字填上。冲突超过 100 万元时记下两边。"""
    grouped = {}
    for row in records:
        if row.get("分类类型") != "按产品分类":
            continue
        period = str(row.get("报告日期", "")).replace("-", "")[:8]
        if not period.endswith(("1231", "0630")):
            continue
        grouped.setdefault(period, []).append(row)
    for period, rows in grouped.items():
        block = pdf_segments.get(period)
        if not block or not block.get("lines"):
            continue
        notes = []
        for line in block["lines"]:
            match = next((row for row in rows if row.get("主营构成") == line["name"]), None)
            if not match or match.get("主营收入") is None:
                continue
            other = float(match["主营收入"])
            if line.get("revenue") is not None and abs(line["revenue"] - other) > 1_000_000:
                notes.append({"name": line["name"], "pdf": line["revenue"], "ak": other})
        if notes:
            block["conflict"] = notes
    return pdf_segments
