"""从已入库年报文本读取面值、现金分红、产品分项和创新药收入。"""
import re

SKIP_NAMES = {
    "营业收入", "营业成本", "毛利率", "分产品", "分行业", "分地区", "分销售模式",
    "合计", "小计", "抵销", "抵消", "内部抵销", "主营业务", "其他业务",
    "同比增减", "项目", "产品", "金额", "比例",
}
QUOTE_SPEC = (
    ("business", ("公司的主要业务涉及", "主要从事"), "事实"),
    ("ranking", ("Citeline",), "公司陈述"),
    ("innovative", ("创新药销售收入", "创新药收入"), "事实"),
    ("rd", ("研发投入",), "事实"),
    ("vbp", ("集中带量采购", "集采"), "公司陈述"),
    ("license", ("首付款", "对外许可"), "事实"),
    ("cfo_reason", ("经营活动产生的现金流量净额变动原因说明",), "事实"),
    ("hshare", ("H股股份募集",), "事实"),
    ("channel", ("销售模式",), "事实"),
    ("management", ("公司负责人",), "事实"),
    ("dividend_plan", ("每10股派发现金股利", "每10股派发现金红利"), "公司指引"),
)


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
        r"每股面值\s*(?:为\s*)?(?:人民币\s*)?1(?:\.0+)?\s*元",
        r"面值\s*人民币\s*1(?:\.0+)?\s*元",
        r"每股面值人民币\s*1(?:\.0+)?\s*元",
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


def _clip(flat, start):
    left = flat.rfind("。", max(0, start - 180), start)
    right = flat.find("。", start, start + 180)
    begin = max(0, start - 40) if left < 0 else left + 1
    end = min(len(flat), start + 140) if right < 0 else right + 1
    text = flat[begin:end].strip()
    if len(text) > 220:
        text = text[:220] + "…"
    if len(text) < 12:
        return None
    return text


def _acceptable_quote(key, text):
    if not text:
        return False
    if key == "rd" and "亿元" not in text and "费用化" not in text:
        return False
    if key == "vbp" and ("集采指" in text or "指国家组织" in text or "指药品集中" in text):
        return False
    if key == "license" and ("某一时点" in text or "某一时段" in text or not any(token in text for token in ("首付款", "美元", "欧元", "亿元"))):
        return False
    if key == "channel" and ("毛利率" in text or "营业收入" in text):
        return False
    if key == "management" and "声明" not in text and "：" not in text:
        return False
    if key == "ranking" and "管线" not in text and "50强" not in text:
        return False
    return True


def find_innovative(pages, year=None):
    patterns = (
        ("亿元", 100_000_000, r"创新药销售收入(?:达)?([0-9]+(?:\.[0-9]+)?)亿元"),
        ("亿元", 100_000_000, r"创新药实现销售收入(?:达)?([0-9]+(?:\.[0-9]+)?)亿元"),
        ("亿元", 100_000_000, r"创新药业务实现销售收入(?:达)?([0-9]+(?:\.[0-9]+)?)亿元"),
        ("亿元", 100_000_000, r"创新药收入(?:达)?([0-9]+(?:\.[0-9]+)?)亿元"),
        ("万元", 10_000, r"创新药销售收入([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)万元"),
    )
    best = None
    best_score = -1
    for index, page in enumerate(pages, start=1):
        flat = re.sub(r"\s+", "", page)
        for unit, scale, pattern in patterns:
            for match in re.finditer(pattern, flat):
                text = _clip(flat, match.start()) or ""
                if year and f"{int(year) - 1}年" in text and f"{year}年" not in text and "报告期内" not in text:
                    continue
                score = 0
                if year and f"{year}年" in text:
                    score += 5
                if "报告期内" in text or "上半年" in text:
                    score += 3
                if "不含对外许可" in text:
                    score += 2
                if "占药品销售收入" in text:
                    score += 1
                if score > best_score:
                    after = flat[match.end():match.end() + 16]
                    includes_tax = bool(re.match(r"[（(]含税[，,。.)）不含]", after)) or ("含税" in flat[max(0, match.start() - 6):match.start()])
                    best_score = score
                    best = {
                        "value": float(match.group(1).replace(",", "")) * scale,
                        "page": index,
                        "unit": unit,
                        "text": text,
                        "includes_tax": includes_tax,
                        "ex_license": "不含对外许可" in text,
                    }
    return best


def find_quotes(pages):
    found = {}
    for key, keywords, label in QUOTE_SPEC:
        for index, page in enumerate(pages, start=1):
            flat = re.sub(r"\s+", "", page)
            hit = next((word for word in keywords if word in flat), None)
            if not hit:
                continue
            text = _clip(flat, flat.find(hit))
            if _acceptable_quote(key, text):
                if key == "business" and "公司的主要业务涉及" in text:
                    text = text[text.find("公司的主要业务涉及"):]
                found[key] = {"page": index, "text": text, "keyword": hit, "label": label}
                break
    return found


def _slice(page, start_label, end_labels):
    start = page.find(start_label)
    if start < 0:
        return ""
    end = len(page)
    for label in end_labels:
        pos = page.find(label, start + len(start_label))
        if pos > start:
            end = min(end, pos)
    return page[start:end]


def _table_rows(chunk, page):
    row_re = re.compile(
        r"^([\u4e00-\u9fffA-Za-z0-9·]{2,16})\s+([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)\s+([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)(?:\s+([0-9]+(?:\.[0-9]+)?))?"
    )
    rows = []
    for line in chunk.splitlines():
        match = row_re.match(line.strip())
        if not match:
            continue
        name = match.group(1)
        if name in SKIP_NAMES or name.startswith("分") or name.endswith("情况") or name.endswith("率"):
            continue
        revenue = float(match.group(2).replace(",", ""))
        if revenue < 1_000_000:
            continue
        margin = float(match.group(4)) if match.group(4) else None
        rows.append({
            "name": name,
            "revenue": revenue,
            "cost": float(match.group(3).replace(",", "")),
            "gross_margin": margin,
            "page": page,
            "source": "pdf",
        })
    return rows


def find_breakdown(pages):
    products, channels, regions = {}, {}, {}
    for index, page in enumerate(pages, start=1):
        if "分产品" not in page and "按产品" not in page:
            continue
        for bucket, chunk in (
            (products, _slice(page, "主营业务分产品情况", ("主营业务分地区", "分地区情况"))),
            (regions, _slice(page, "主营业务分地区情况", ("主营业务分销售模式", "分销售模式情况"))),
            (channels, _slice(page, "主营业务分销售模式情况", ("主营业务分行业、分产品", "情况的说明"))),
        ):
            for row in _table_rows(chunk, index):
                previous = bucket.get(row["name"])
                if previous is None or row["revenue"] > previous["revenue"]:
                    bucket[row["name"]] = row
    return list(products.values()), list(channels.values()), list(regions.values())


def find_segments(pages):
    products, _, _ = find_breakdown(pages)
    return products


def merge_ak_segments(pdf_segments, records):
    """PDF 已解析的报告期保留 PDF。没有 PDF 的年份不用接口数字填上。"""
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
