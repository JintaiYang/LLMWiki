"""下载蒙牛港交所中文年报和中期报告。已有文件不覆盖。"""
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "02_原始资料" / "定期报告"
INDEX = OUT_DIR / "reports.json"
SEARCH = "https://www1.hkexnews.hk/search/titleSearchServlet.do"
PREFIX = "https://www1.hkexnews.hk"


def session():
    client = requests.Session()
    client.headers.update({
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh",
        "X-Requested-With": "XMLHttpRequest",
    })
    return client


def search(client, title):
    response = client.get(SEARCH, params={
        "sortDir": "0",
        "sortByOptions": "DateTime",
        "category": "0",
        "market": "SEHK",
        "stockId": "7578",
        "documentType": "-1",
        "fromDate": "20160101",
        "toDate": "20261206",
        "title": title,
        "searchType": "1",
        "t1code": "-2",
        "t2Gcode": "-2",
        "t2code": "-2",
        "rowRange": "100",
        "lang": "zh",
    }, timeout=40)
    payload = json.loads(response.json()["result"])
    return payload


def keep(row):
    title = row.get("TITLE") or ""
    link = row.get("FILE_LINK") or ""
    if not link.endswith("_c.pdf"):
        return False
    if any(word in title for word in ("通知", "通函", "回條", "回条", "公告", "補充", "补充", "更正", "取消")):
        return False
    annual = ("年報" in title or "年报" in title) and "中期" not in title and "中報" not in title
    interim = "中期報告" in title or "中期报告" in title or "中報" in title or "中报" in title
    return annual or interim


def kind(title):
    if "中期" in title or "中報" in title or "中报" in title:
        return "中期报告"
    return "年度报告"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = session()
    found = {}
    for title in ("年報", "年报", "中期報告", "中期报告"):
        try:
            for row in search(client, title):
                if keep(row):
                    found[row["FILE_LINK"]] = row
        except Exception as exc:
            print("search error", title, exc)
        time.sleep(0.4)
    selected = []
    for row in found.values():
        link = row["FILE_LINK"]
        name = Path(link).name
        target = OUT_DIR / name
        item = {
            "title": row.get("TITLE"),
            "date": row.get("DATE_TIME"),
            "kind": kind(row.get("TITLE") or ""),
            "path": str(target.relative_to(ROOT)),
            "url": PREFIX + link,
        }
        if target.exists() and "--refresh" not in sys.argv:
            item["bytes"] = target.stat().st_size
            item["sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
            print("skip", name)
        else:
            try:
                content = client.get(PREFIX + link, timeout=120).content
                target.write_bytes(content)
                item["bytes"] = len(content)
                item["sha256"] = hashlib.sha256(content).hexdigest()
                print("saved", name, len(content))
                time.sleep(0.5)
            except Exception as exc:
                item["error"] = str(exc)
                print("download error", name, exc)
        text_path = target.with_suffix(".txt")
        if target.exists() and (not text_path.exists() or "--refresh" in sys.argv):
            try:
                reader = PdfReader(str(target))
                pages = []
                for index, page in enumerate(reader.pages, start=1):
                    pages.append(f"\n\n----- PAGE {index} -----\n\n{page.extract_text() or ''}")
                text_path.write_text("".join(pages))
                item["pages"] = len(reader.pages)
                print("text", name, item["pages"])
            except Exception as exc:
                item["text_error"] = str(exc)
                print("text error", name, exc)
        elif text_path.exists():
            item["pages"] = text_path.read_text(errors="ignore").count("----- PAGE ")
        selected.append(item)
    INDEX.write_text(json.dumps({
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "stock_id": 7578,
        "reports": selected,
    }, ensure_ascii=False, indent=2))
    print("reports", len(selected))


if __name__ == "__main__":
    main()
