"""从已入库年报文本解析对外分部收入。较新年报覆盖同一年的旧口径。"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "02_原始资料" / "定期报告"
OUT = ROOT / "02_原始资料" / "segments.json"
LABELS = (
    ("Liquid milk", "液态奶"),
    ("Ice cream", "冰淇淋"),
    ("Milk formula", "奶粉"),
    ("Milk powder", "奶粉"),
    ("Cheese", "奶酪"),
    ("Others", "其他"),
)
PERIODS = (
    (re.compile(r"Year ended 31 December (20\d\d)"), "1231"),
    (re.compile(r"Six months ended 30 June (20\d\d)"), "0630"),
)
SALES = re.compile(r"Sales to external customers[^\d]*([\d,]+(?:\s+[\d,]+)*)")
PAGE = re.compile(r"----- PAGE (\d+) -----")


def parse_text(text, source):
    found = []
    for match in SALES.finditer(text):
        window = text[max(0, match.start() - 1800):match.start()]
        period = None
        header_at = -1
        for regex, suffix in PERIODS:
            hits = list(regex.finditer(window))
            if hits and hits[-1].start() > header_at:
                period = (hits[-1].group(1), suffix)
                header_at = hits[-1].start()
        if period is None:
            continue
        header = window[header_at:]
        best = {}
        for english, chinese in LABELS:
            position = header.rfind(english)
            if position != -1 and position >= best.get(chinese, (-1,))[0]:
                best[chinese] = (position, chinese)
        names = [name for _, name in sorted(best.values())]
        numbers = [int(piece.replace(",", "")) * 1000 for piece in match.group(1).split()]
        if len(numbers) < 2 or len(names) != len(numbers) - 1:
            continue
        total = numbers[-1]
        parts = numbers[:-1]
        if sum(parts) != total:
            continue
        pages = PAGE.findall(text[:match.start()])
        found.append({
            "year": period[0] + period[1],
            "lines": [{"name": name, "revenue": value, "page": int(pages[-1]) if pages else None, "source": source} for name, value in zip(names, parts)],
            "total": total,
            "page": int(pages[-1]) if pages else None,
            "source": source,
            "parsed": True,
        })
    return found


def latest_report_year(text):
    years = [int(match.group(1)) for regex, _suffix in PERIODS for match in regex.finditer(text)]
    return max(years) if years else 0


def build_segments(files):
    periods = {}
    ordered = []
    for path in files:
        text = path.read_text(errors="ignore")
        ordered.append((latest_report_year(text), path.name, text))
    for _, name, text in sorted(ordered):
        for item in parse_text(text, f"定期报告/{name}"):
            periods[item["year"]] = {
                "parsed": True,
                "lines": item["lines"],
                "total": item["total"],
                "page": item["page"],
                "source": item["source"],
                "unit": "人民币元",
                "note": "对外客户销售收入，人民币千元已乘以 1000",
            }
    return {"periods": periods}


def main():
    payload = build_segments(sorted(REPORTS.glob("*.txt")))
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print("years", ", ".join(sorted(payload["periods"])))


if __name__ == "__main__":
    main()
