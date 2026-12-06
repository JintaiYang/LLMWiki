"""下载中芯国际年报、半年报，以及 2025 年以来的一季报、三季报。"""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "02_原始资料" / "定期报告"


def kind_of(title):
    if any(word in title for word in ("摘要", "英文", "取消", "更正前", "审核问询", "独立董事")):
        return None
    if "半年度报告" in title and "季度" not in title:
        return "interim"
    if "第三季度报告" in title:
        return "q3"
    if "第一季度报告" in title:
        return "q1"
    if "年度报告" in title and "半年度" not in title:
        return "annual"
    return None


def select_filings(rows):
    grouped = {}
    for row in rows:
        kind = kind_of(row["title"])
        match = re.search(r"(20\d{2})", row["title"]) if kind else None
        if match is None:
            continue
        year = int(match.group(1))
        if kind in {"q1", "q3"} and year < 2025:
            continue
        if kind in {"annual", "interim"} and year < 2020:
            continue
        key = (kind, match.group(1))
        current = grouped.get(key)
        if current is None or row["date"] > current["date"]:
            grouped[key] = {**row, "kind": kind, "year": match.group(1)}
    return list(grouped.values())


def normalize(records):
    rows = []
    for record in records:
        title = re.sub(r"<[^>]+>", "", str(record.get("公告标题", "")))
        date = str(record.get("公告时间", ""))[:10]
        url = record.get("公告链接") or ""
        rows.append({"title": title, "date": date, "url": url})
    return rows


def pdf_url(row):
    query = parse_qs(urlparse(row["url"]).query)
    aid = query.get("announcementId", [""])[0]
    if not aid:
        return None, None
    return f"https://static.cninfo.com.cn/finalpage/{row['date']}/{aid}.PDF", "N" + aid


def write_text(pdf_path, txt_path):
    try:
        import subprocess
        result = subprocess.run(["pdftotext", "-layout", str(pdf_path), str(txt_path)], capture_output=True)
        if result.returncode == 0 and txt_path.exists() and txt_path.stat().st_size:
            raw = txt_path.read_text(errors="replace")
            pages = raw.split("\f")
            txt_path.write_text("".join(f"\n=== PDF页 {i} ===\n{page}" for i, page in enumerate(pages, start=1)))
            return True
    except OSError:
        pass
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        text = "".join(f"\n=== PDF页 {i} ===\n{(page.extract_text() or '')}" for i, page in enumerate(reader.pages, start=1))
        txt_path.write_text(text)
        return bool(text.strip())
    except Exception:
        txt_path.write_text("")
        return False


def main():
    import requests
    import akshare as ak
    original = requests.sessions.Session.request

    def timed(self, *args, **kwargs):
        kwargs.setdefault("timeout", 60)
        return original(self, *args, **kwargs)

    requests.sessions.Session.request = timed
    DOC.mkdir(parents=True, exist_ok=True)
    index_path = DOC / "cninfo_index.json"
    refresh = "--refresh" in sys.argv
    if index_path.exists() and not refresh:
        records = json.loads(index_path.read_text()).get("records", [])
    else:
        records = []
        for keyword in ("年度报告", "半年度报告", "第一季度报告", "第三季度报告"):
            frame = ak.stock_zh_a_disclosure_report_cninfo(
                symbol="688981", start_date="20200101", end_date="20261206", keyword=keyword,
            )
            records.extend(json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso")))
            print("index", keyword, len(frame))
        index_path.write_text(json.dumps({
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "function": "stock_zh_a_disclosure_report_cninfo",
            "symbol": "688981",
            "records": records,
        }, ensure_ascii=False))
    chosen = select_filings(normalize(records))
    manifest = []
    for row in sorted(chosen, key=lambda item: (item["date"], item["title"])):
        url, stem = pdf_url(row)
        if not stem:
            continue
        pdf_path = DOC / f"{stem}.pdf"
        txt_path = DOC / f"{stem}.txt"
        item = {"id": stem, "title": row["title"], "date": row["date"], "kind": row["kind"], "year": row["year"], "url": url}
        try:
            if not pdf_path.exists() or refresh:
                response = requests.get(url, timeout=60)
                response.raise_for_status()
                if not response.content.startswith(b"%PDF"):
                    raise RuntimeError("not a pdf")
                pdf_path.write_bytes(response.content)
            digest = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
            text_ok = txt_path.exists() and txt_path.stat().st_size > 0
            if not text_ok or refresh:
                text_ok = write_text(pdf_path, txt_path)
            pages = txt_path.read_text(errors="replace").count("=== PDF页")
            item.update(pdf=str(pdf_path.relative_to(ROOT)), txt=str(txt_path.relative_to(ROOT)), pages=pages, sha256=digest, text=text_ok)
            print(row["date"], row["title"], pages)
        except Exception as exc:
            item["error"] = str(exc)
            print("ERROR", row["title"], exc)
        manifest.append(item)
    (DOC / "reports.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print("reports", len(manifest), "errors", sum(1 for item in manifest if item.get("error")))


if __name__ == "__main__":
    main()
