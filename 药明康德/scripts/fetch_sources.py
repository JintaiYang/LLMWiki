#!/usr/bin/env python3
"""Save AKShare snapshots and selected cninfo filings for WuXi AppTec.

Existing files stay unless --refresh is passed. A failed task writes an error
record and does not invent numbers.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare"
DOC = ROOT / "02_原始资料" / "定期报告"
AS_OF = "20261206"
SYMBOL = "603259"
SINA = "sh603259"


def install_timeout() -> None:
    original = requests.sessions.Session.request

    def timed(self, *args, **kwargs):
        kwargs.setdefault("timeout", 90)
        return original(self, *args, **kwargs)

    requests.sessions.Session.request = timed


def save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))


def save_frame(name: str, frame, ak) -> dict:
    records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
    payload = {
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "akshare_version": ak.__version__,
        "task": name,
        "symbol": "603259.SH / 2359.HK",
        "columns": list(frame.columns),
        "records": records,
    }
    save_json(RAW / f"{name}.json", payload)
    frame.to_csv(RAW / f"{name}.csv", index=False)
    return {"task": name, "rows": len(records)}


def run_task(name: str, func, refresh: bool, ak) -> dict:
    target = RAW / f"{name}.json"
    if target.exists() and not refresh:
        return {"task": name, "skipped": True}
    try:
        return save_frame(name, func(), ak)
    except Exception as exc:
        save_json(RAW / f"{name}.error.json", {
            "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "task": name,
            "error": str(exc),
        })
        return {"task": name, "error": str(exc)}


def kind_of(title: str):
    if any(word in title for word in ("摘要", "英文", "取消", "更正", "审计报告")):
        return None
    if "半年度报告" in title:
        return "interim"
    if "第三季度报告" in title:
        return "q3"
    if "第一季度报告" in title:
        return "q1"
    if "年度报告" in title:
        return "annual"
    return None


def wanted(kind: str, year: str) -> bool:
    year_n = int(year)
    if kind == "annual":
        return year_n >= 2023
    if kind == "interim":
        return year_n >= 2025
    if kind in {"q1", "q3"}:
        return year_n >= 2026
    return False


def pdf_url(row: dict):
    query = parse_qs(urlparse(row["url"]).query)
    aid = query.get("announcementId", [""])[0]
    if not aid:
        return None, None
    return f"https://static.cninfo.com.cn/finalpage/{row['date']}/{aid}.PDF", aid


def extract_text(pdf_path: Path, txt_path: Path) -> bool:
    from pypdf import PdfReader
    reader = PdfReader(str(pdf_path))
    parts = []
    for index, page in enumerate(reader.pages, start=1):
        parts.append(f"\n=== PDF页 {index} ===\n{page.extract_text() or ''}")
    text = "".join(parts)
    txt_path.write_text(text)
    return bool(text.strip())


def download_filings(refresh: bool, ak) -> dict:
    index_path = DOC / "cninfo_index.json"
    DOC.mkdir(parents=True, exist_ok=True)
    if index_path.exists() and not refresh:
        records = json.loads(index_path.read_text()).get("records", [])
    else:
        records = []
        for keyword in ("年度报告", "半年度报告", "季度报告"):
            frame = ak.stock_zh_a_disclosure_report_cninfo(
                symbol=SYMBOL, start_date="20230101", end_date=AS_OF, keyword=keyword,
            )
            records.extend(json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso")))
        save_json(index_path, {
            "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "function": "stock_zh_a_disclosure_report_cninfo",
            "symbol": SYMBOL,
            "records": records,
        })
    grouped = {}
    for record in records:
        title = re.sub(r"<[^>]+>", "", str(record.get("公告标题", "")))
        kind = kind_of(title)
        match = re.search(r"(20\d{2})", title) if kind else None
        if match is None or not wanted(kind, match.group(1)):
            continue
        row = {
            "title": title,
            "date": str(record.get("公告时间", ""))[:10],
            "url": record.get("公告链接") or "",
            "kind": kind,
            "year": match.group(1),
        }
        key = (kind, row["year"])
        current = grouped.get(key)
        if current is None or row["date"] > current["date"]:
            grouped[key] = row
    manifest = []
    for row in sorted(grouped.values(), key=lambda item: (item["year"], item["kind"])):
        url, aid = pdf_url(row)
        if not aid:
            manifest.append({**row, "error": "no announcement id"})
            continue
        pdf_path = DOC / f"{row['kind']}_{row['year']}_{aid}.pdf"
        txt_path = DOC / f"{row['kind']}_{row['year']}_{aid}.txt"
        item = {**row, "file": str(pdf_path.relative_to(ROOT)), "announcement_id": aid, "pdf_url": url}
        try:
            if not pdf_path.exists() or refresh:
                response = requests.get(url, timeout=120)
                response.raise_for_status()
                if not response.content.startswith(b"%PDF"):
                    raise RuntimeError("response is not a pdf")
                pdf_path.write_bytes(response.content)
            if not txt_path.exists() or refresh or txt_path.stat().st_size == 0:
                item["text"] = extract_text(pdf_path, txt_path)
            else:
                item["text"] = True
            item["bytes"] = pdf_path.stat().st_size
        except Exception as exc:
            item["error"] = str(exc)
        manifest.append(item)
        print(json.dumps({"filing": item["title"], "bytes": item.get("bytes"), "error": item.get("error")}, ensure_ascii=False), flush=True)
    save_json(DOC / "manifest.json", {"filings": manifest})
    return {"filings": len(manifest)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--skip-pdf", action="store_true")
    args = parser.parse_args()
    install_timeout()
    import akshare as ak
    RAW.mkdir(parents=True, exist_ok=True)
    tasks = {
        "sina_income": lambda: ak.stock_financial_report_sina(stock=SINA, symbol="利润表"),
        "sina_balance": lambda: ak.stock_financial_report_sina(stock=SINA, symbol="资产负债表"),
        "sina_cashflow": lambda: ak.stock_financial_report_sina(stock=SINA, symbol="现金流量表"),
        "dividends": lambda: ak.stock_history_dividend_detail(symbol=SYMBOL, indicator="分红"),
        "segments": lambda: ak.stock_zygc_em(symbol="SH603259"),
        "profile": lambda: ak.stock_individual_info_em(symbol=SYMBOL),
    }
    for name, func in tasks.items():
        print(json.dumps(run_task(name, func, args.refresh, ak), ensure_ascii=False), flush=True)
    if not args.skip_pdf:
        print(json.dumps(download_filings(args.refresh, ak), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.exit(main())
