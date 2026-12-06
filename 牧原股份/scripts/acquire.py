#!/usr/bin/env python3
"""保存牧原股份的 AKShare 原件、巨潮定期报告、销售简报和生猪周期官方页面。已有文件不覆盖，除非 --refresh。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import akshare as ak
import requests

_original_request = requests.sessions.Session.request


def _timed_request(self, *args, **kwargs):
    kwargs.setdefault("timeout", 90)
    return _original_request(self, *args, **kwargs)


requests.sessions.Session.request = _timed_request

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "akshare"
DOC = ROOT / "02_原始资料" / "定期报告"
SALES = ROOT / "02_原始资料" / "销售简报"
OFFICIAL = ROOT / "02_原始资料" / "官方"
AS_OF = "20261206"
SYMBOL = "002714"
SINA = "sz002714"
HEADERS = {"User-Agent": "muyuan-research/1.0"}

OFFICIAL_PAGES = {
    "mara_2026_capacity_plan.html": "https://www.agri.cn/zx/hxgg/202605/t20260514_8836581.htm",
    "gov_20260514_3750.html": "https://www.gov.cn/lianbo/202605/content_7068843.htm",
    "nbs_2025_annual_livestock.html": "https://www.stats.gov.cn/sj/zxfbhjd/202601/t20260119_1962332.html",
    "nbs_2026h1_livestock.html": "https://www.stats.gov.cn/sj/zxfbhjd/202607/t20260716_1964140.html",
    "nbs_2026q3_livestock.html": "https://www.stats.gov.cn/xxgk/jd/sjjd2020/202610/t20261019_1965646.html",
    "mara_20260724_supply.html": "https://www.agri.cn/sj/scdt/202607/t20260727_8857809.htm",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    payload["sha256"] = sha256(raw)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def save_frame(name: str, frame, params: dict, refresh: bool) -> dict:
    path = RAW / f"{name}.json"
    if path.exists() and not refresh:
        print(f"skip {name}", flush=True)
        return json.loads(path.read_text())
    records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
    payload = {
        "retrieved_at": now(),
        "akshare_version": ak.__version__,
        "task": name,
        "params": params,
        "columns": list(frame.columns),
        "records": records,
    }
    write_json(path, payload)
    frame.to_csv(RAW / f"{name}.csv", index=False)
    print(f"{name} rows={len(records)} cols={len(frame.columns)}", flush=True)
    return payload


def fetch_named(name: str, func, params: dict, refresh: bool) -> dict:
    path = RAW / f"{name}.json"
    try:
        frame = func()
        if frame is None or getattr(frame, "empty", True):
            raise RuntimeError("空表")
        return save_frame(name, frame, params, refresh)
    except Exception as exc:
        if path.exists() and not refresh:
            print(f"skip {name}", flush=True)
            return json.loads(path.read_text())
        payload = {
            "retrieved_at": now(),
            "akshare_version": ak.__version__,
            "task": name,
            "params": params,
            "error": str(exc),
        }
        write_json(path, payload)
        print(f"{name} ERROR {exc}", flush=True)
        return payload


def fetch_segments(refresh: bool) -> None:
    errors = []
    for symbol in ("SZ002714", "002714"):
        try:
            frame = ak.stock_zygc_em(symbol=symbol)
            if frame is None or frame.empty:
                raise RuntimeError("空表")
            save_frame("segments", frame, {"function": "stock_zygc_em", "symbol": symbol}, refresh)
            return
        except Exception as exc:
            errors.append(f"{symbol}: {exc}")
            print(f"segments {symbol} ERROR {exc}", flush=True)
    write_json(
        RAW / "segments.json",
        {
            "retrieved_at": now(),
            "akshare_version": ak.__version__,
            "task": "segments",
            "params": {"function": "stock_zygc_em"},
            "error": " | ".join(errors),
        },
    )


def clean_title(title: str) -> str:
    return re.sub(r"<[^>]+>", "", title or "")


def report_kind(title: str) -> str | None:
    if any(word in title for word in ("摘要", "英文", "取消", "审计报告", "提示性", "募集", "保荐", "持续督导", "责任", "制度", "意见", "说明", "快报", "业绩预告")):
        return None
    if "销售简报" in title or "销售情况简报" in title:
        return "sales"
    if "半年度报告" in title:
        return "semi"
    if "季度报告" in title:
        return "quarter"
    if "年度报告" in title:
        return "annual"
    return None


def report_year(title: str) -> str:
    match = re.search(r"(20\d{2})年", title)
    return match.group(1) if match else ""


def period_key(title: str, kind: str) -> str:
    if "第一季度" in title:
        return "Q1"
    if "第三季度" in title:
        return "Q3"
    if kind == "semi":
        return "H1"
    if kind == "annual":
        return "FY"
    return title


def choose_reports(indexes: list[dict]) -> list[dict]:
    chosen: dict[tuple, dict] = {}
    for document in indexes:
        for row in document.get("records") or []:
            title = clean_title(row.get("公告标题", ""))
            kind = report_kind(title)
            if kind is None or not row.get("公告链接") or not row.get("公告时间"):
                continue
            year = report_year(title)
            if kind == "annual" and (not year or year < "2018"):
                continue
            if kind in {"semi", "quarter", "sales"} and row["公告时间"][:10] < "2024-01-01":
                continue
            item = {**row, "标题": title, "种类": kind}
            key = (kind, year, period_key(title, kind))
            current = chosen.get(key)
            if current is None or item["公告时间"] > current["公告时间"]:
                chosen[key] = item
    items = list(chosen.values())
    items.sort(key=lambda item: item["公告时间"])
    return items


def pdf_url(item: dict) -> str:
    link = item["公告链接"]
    announcement_id = parse_qs(urlparse(link).query).get("announcementId", [None])[0]
    if announcement_id:
        return f"https://static.cninfo.com.cn/finalpage/{item['公告时间'][:10]}/{announcement_id}.PDF"
    return link


def extract_text(pdf_path: Path, text_path: Path) -> int:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    parts = []
    for index, page in enumerate(reader.pages):
        parts.append(f"\n=== PDF页 {index + 1} ===\n{page.extract_text() or ''}")
    text_path.write_text("".join(parts))
    return len(reader.pages)


def download_pdf(item: dict, folder: Path, refresh: bool) -> dict:
    date = item["公告时间"][:10]
    url = pdf_url(item)
    announcement_id = Path(urlparse(url).path).stem
    stem = f"{item['种类']}_{report_year(item['标题']) or date}_{period_key(item['标题'], item['种类'])}_{announcement_id}"
    pdf_path = folder / f"{stem}.pdf"
    text_path = folder / f"{stem}.txt"
    row = {
        "id": stem,
        "title": item["标题"],
        "date": date,
        "kind": item["种类"],
        "url": url,
        "pdf": str(pdf_path.relative_to(ROOT)),
    }
    if pdf_path.exists() and text_path.exists() and not refresh:
        print(f"skip {stem}", flush=True)
        row["txt"] = str(text_path.relative_to(ROOT))
        row["sha256"] = sha256(pdf_path.read_bytes())
        return row
    response = requests.get(url, headers=HEADERS, timeout=120)
    response.raise_for_status()
    if not response.content.startswith(b"%PDF"):
        raise RuntimeError(f"不是 PDF：{url}")
    folder.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(response.content)
    row["sha256"] = sha256(response.content)
    try:
        row["pages"] = extract_text(pdf_path, text_path)
        row["txt"] = str(text_path.relative_to(ROOT))
    except Exception as exc:
        row["text_error"] = str(exc)
    print(f"PDF {date} {item['标题']} pages={row.get('pages')}", flush=True)
    time.sleep(0.4)
    return row


def download_official(refresh: bool) -> list[dict]:
    saved = []
    OFFICIAL.mkdir(parents=True, exist_ok=True)
    for name, url in OFFICIAL_PAGES.items():
        path = OFFICIAL / name
        if path.exists() and not refresh:
            print(f"skip {name}", flush=True)
            saved.append({"file": str(path.relative_to(ROOT)), "url": url, "sha256": sha256(path.read_bytes())})
            continue
        try:
            response = requests.get(url, headers=HEADERS, timeout=60)
            response.raise_for_status()
            path.write_bytes(response.content)
            print(f"official {name} bytes={len(response.content)}", flush=True)
            saved.append({"file": str(path.relative_to(ROOT)), "url": url, "sha256": sha256(response.content), "status": response.status_code})
        except Exception as exc:
            print(f"official ERROR {name} {exc}", flush=True)
            saved.append({"file": name, "url": url, "error": str(exc)})
    return saved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    tasks = [
        ("sina_income", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="利润表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "利润表"}),
        ("sina_balance", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="资产负债表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "资产负债表"}),
        ("sina_cashflow", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="现金流量表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "现金流量表"}),
        ("dividends", lambda: ak.stock_history_dividend_detail(symbol=SYMBOL, indicator="分红"), {"function": "stock_history_dividend_detail", "symbol": SYMBOL, "indicator": "分红"}),
        ("price", lambda: ak.stock_zh_a_hist(symbol=SYMBOL, period="daily", start_date="20180101", end_date="20261204", adjust=""), {"function": "stock_zh_a_hist", "symbol": SYMBOL, "start_date": "20180101", "end_date": "20261204", "adjust": ""}),
        ("report_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20180101", end_date=AS_OF, keyword="年度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "keyword": "年度报告"}),
        ("semi_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20240101", end_date=AS_OF, keyword="半年度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "keyword": "半年度报告"}),
        ("quarter_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20240101", end_date=AS_OF, keyword="季度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "keyword": "季度报告"}),
        ("sales_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20240101", end_date=AS_OF, keyword="销售简报"), {"function": "stock_zh_a_disclosure_report_cninfo", "keyword": "销售简报"}),
        ("hog_price_index", lambda: ak.index_hog_spot_price(), {"function": "index_hog_spot_price", "source": "行情宝"}),
        ("hog_out3", lambda: ak.futures_hog_core(symbol="外三元"), {"function": "futures_hog_core", "symbol": "外三元", "source": "玄田"}),
        ("hog_capacity", lambda: ak.futures_hog_supply(symbol="生猪产能"), {"function": "futures_hog_supply", "symbol": "生猪产能", "source": "玄田", "note": "序列停更，季度末以国家统计局页面为准"}),
        ("hog_ratio", lambda: ak.futures_hog_supply(symbol="猪粮比价"), {"function": "futures_hog_supply", "symbol": "猪粮比价", "source": "玄田"}),
        ("hog_corn", lambda: ak.futures_hog_cost(symbol="玉米"), {"function": "futures_hog_cost", "symbol": "玉米", "source": "玄田"}),
        ("hog_meal", lambda: ak.futures_hog_cost(symbol="豆粕"), {"function": "futures_hog_cost", "symbol": "豆粕", "source": "玄田"}),
        ("peer_wens_income", lambda: ak.stock_financial_report_sina(stock="sz300498", symbol="利润表"), {"function": "stock_financial_report_sina", "stock": "sz300498", "symbol": "利润表", "company": "温氏股份"}),
        ("peer_newhope_income", lambda: ak.stock_financial_report_sina(stock="sz000876", symbol="利润表"), {"function": "stock_financial_report_sina", "stock": "sz000876", "symbol": "利润表", "company": "新希望"}),
    ]
    indexes = []
    for name, func, params in tasks:
        payload = fetch_named(name, func, params, args.refresh)
        if name.endswith("_index"):
            indexes.append(payload)
        time.sleep(0.2)
    fetch_segments(args.refresh)
    official = download_official(args.refresh)
    manifest = []
    for item in choose_reports(indexes):
        folder = SALES if item["种类"] == "sales" else DOC
        try:
            manifest.append(download_pdf(item, folder, args.refresh))
        except Exception as exc:
            print(f"PDF ERROR {item.get('标题')} {exc}", flush=True)
            manifest.append({"title": item.get("标题"), "date": item.get("公告时间"), "error": str(exc)})
    write_json(
        RAW / "report_manifest.json",
        {"retrieved_at": now(), "akshare_version": ak.__version__, "reports": manifest, "official": official},
    )
    print(f"reports {len(manifest)}", flush=True)


if __name__ == "__main__":
    main()
