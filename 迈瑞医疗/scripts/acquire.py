#!/usr/bin/env python3
"""保存迈瑞医疗的 AKShare 原件和巨潮定期报告。已有文件不覆盖，除非 --refresh。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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
AS_OF = "20261206"
SYMBOL = "300760"
SINA = "sz300760"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_json(path: Path, payload: dict, refresh: bool) -> bool:
    if path.exists() and not refresh:
        print(f"skip {path.name}", flush=True)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    payload["sha256"] = sha256(raw)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    return True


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
    write_json(path, payload, refresh=True)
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
        write_json(path, payload, refresh=True)
        print(f"{name} ERROR {exc}", flush=True)
        return payload


def fetch_price(refresh: bool) -> dict:
    params = {"symbol": SYMBOL, "start_date": "20261201", "end_date": "20261204", "adjust": ""}
    try:
        frame = ak.stock_zh_a_hist(symbol=SYMBOL, start_date="20261201", end_date="20261204", adjust="")
        if frame is None or frame.empty:
            raise RuntimeError("空表")
        payload = save_frame("price", frame, {"function": "stock_zh_a_hist", **params}, refresh)
        payload_note = dict(payload)
        return payload_note
    except Exception as east_error:
        print(f"price eastmoney ERROR {east_error}", flush=True)
        try:
            frame = ak.stock_zh_a_hist_tx(symbol="sz300760", start_date="20261201", end_date="20261204", adjust="")
            if frame is None or frame.empty:
                raise RuntimeError("空表")
            renamed = frame.rename(columns={"date": "日期", "close": "收盘", "open": "开盘", "high": "最高", "low": "最低", "amount": "成交额"})
            return save_frame(
                "price",
                renamed,
                {"function": "stock_zh_a_hist_tx", "symbol": "sz300760", "fallback_from": str(east_error), **params},
                refresh,
            )
        except Exception as tx_error:
            payload = {
                "retrieved_at": now(),
                "akshare_version": ak.__version__,
                "task": "price",
                "params": params,
                "error": f"eastmoney: {east_error} | tencent: {tx_error}",
            }
            write_json(RAW / "price.json", payload, refresh=True)
            print(f"price ERROR {payload['error']}", flush=True)
            return payload


def fetch_segments(refresh: bool) -> dict:
    errors = []
    for symbol in ("SZ300760", "300760"):
        try:
            frame = ak.stock_zygc_em(symbol=symbol)
            if frame is None or frame.empty:
                raise RuntimeError("空表")
            return save_frame("segments", frame, {"function": "stock_zygc_em", "symbol": symbol}, refresh)
        except Exception as exc:
            errors.append(f"{symbol}: {exc}")
            print(f"segments {symbol} ERROR {exc}", flush=True)
    payload = {
        "retrieved_at": now(),
        "akshare_version": ak.__version__,
        "task": "segments",
        "params": {"function": "stock_zygc_em"},
        "error": " | ".join(errors),
    }
    write_json(RAW / "segments.json", payload, refresh)
    return payload


def clean_title(title: str) -> str:
    return re.sub(r"<[^>]+>", "", title or "")


def report_kind(title: str) -> str | None:
    if any(word in title for word in ("摘要", "英文", "取消", "更正前", "审计报告", "提示性", "募集", "保荐", "持续督导", "责任", "制度", "报告书", "意见", "说明")):
        return None
    if "半年度报告" in title:
        return "semi"
    if "季度报告" in title:
        return "quarter"
    if "年度报告" in title:
        return "annual"
    return None


def report_year(title: str) -> str:
    match = re.search(r"(20\d{2})年", title)
    return match.group(1) if match else title


def choose_reports(indexes: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], dict] = {}
    quarters: list[dict] = []
    semis: list[dict] = []
    for document in indexes:
        for row in document.get("records") or []:
            title = clean_title(row.get("公告标题", ""))
            kind = report_kind(title)
            if kind is None or not row.get("公告链接") or not row.get("公告时间"):
                continue
            item = {**row, "标题": title, "种类": kind}
            if kind == "annual":
                key = ("annual", report_year(title))
                current = grouped.get(key)
                if current is None or item["公告时间"] > current["公告时间"]:
                    grouped[key] = item
            elif kind == "semi":
                semis.append(item)
            else:
                quarters.append(item)
    chosen = list(grouped.values())
    if semis:
        chosen.append(max(semis, key=lambda item: item["公告时间"]))
    if quarters:
        chosen.append(max(quarters, key=lambda item: item["公告时间"]))
    chosen.sort(key=lambda item: item["公告时间"])
    return chosen


def download_pdf(item: dict, refresh: bool) -> dict:
    date = item["公告时间"][:10]
    announcement_id = parse_qs(urlparse(item["公告链接"]).query)["announcementId"][0]
    stem = f"{item['种类']}_{report_year(item['标题'])}_{announcement_id}"
    url = f"https://static.cninfo.com.cn/finalpage/{date}/{announcement_id}.PDF"
    pdf_path = DOC / f"{stem}.pdf"
    text_path = DOC / f"{stem}.txt"
    row = {"id": stem, "title": item["标题"], "date": date, "kind": item["种类"], "url": url, "pdf": str(pdf_path.relative_to(ROOT))}
    if pdf_path.exists() and text_path.exists() and not refresh:
        print(f"skip {stem}", flush=True)
        row["txt"] = str(text_path.relative_to(ROOT))
        row["sha256"] = sha256(pdf_path.read_bytes())
        return row
    response = requests.get(url, headers={"User-Agent": "mindray-research/1.0"}, timeout=120)
    response.raise_for_status()
    if not response.content.startswith(b"%PDF"):
        raise RuntimeError(f"不是 PDF：{url}")
    pdf_path.write_bytes(response.content)
    row["sha256"] = sha256(response.content)
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        text = "\n".join(f"\n=== PDF页 {index + 1} ===\n{(page.extract_text() or '')}" for index, page in enumerate(reader.pages))
        text_path.write_text(text)
        row["txt"] = str(text_path.relative_to(ROOT))
        row["pages"] = len(reader.pages)
    except Exception as exc:
        row["text_error"] = str(exc)
    print(f"PDF {date} {item['标题']} pages={row.get('pages')}", flush=True)
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    DOC.mkdir(parents=True, exist_ok=True)
    tasks = [
        ("sina_income", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="利润表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "利润表"}),
        ("sina_balance", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="资产负债表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "资产负债表"}),
        ("sina_cashflow", lambda: ak.stock_financial_report_sina(stock=SINA, symbol="现金流量表"), {"function": "stock_financial_report_sina", "stock": SINA, "symbol": "现金流量表"}),
        ("dividends", lambda: ak.stock_history_dividend_detail(symbol=SYMBOL, indicator="分红"), {"function": "stock_history_dividend_detail", "symbol": SYMBOL, "indicator": "分红"}),
        ("report_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20180101", end_date=AS_OF, keyword="年度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "symbol": SYMBOL, "keyword": "年度报告", "end_date": AS_OF}),
        ("semi_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20180101", end_date=AS_OF, keyword="半年度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "symbol": SYMBOL, "keyword": "半年度报告", "end_date": AS_OF}),
        ("quarter_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20180101", end_date=AS_OF, keyword="季度报告"), {"function": "stock_zh_a_disclosure_report_cninfo", "symbol": SYMBOL, "keyword": "季度报告", "end_date": AS_OF}),
        ("latest_index", lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol=SYMBOL, start_date="20260101", end_date=AS_OF), {"function": "stock_zh_a_disclosure_report_cninfo", "symbol": SYMBOL, "start_date": "20260101", "end_date": AS_OF}),
    ]
    indexes = []
    for name, func, params in tasks:
        payload = fetch_named(name, func, params, args.refresh)
        if name.endswith("_index"):
            indexes.append(payload)
    fetch_price(args.refresh)
    fetch_segments(args.refresh)
    manifest = []
    for item in choose_reports(indexes):
        try:
            manifest.append(download_pdf(item, args.refresh))
        except Exception as exc:
            print(f"PDF ERROR {item.get('标题')} {exc}", flush=True)
            manifest.append({"title": item.get("标题"), "date": item.get("公告时间"), "error": str(exc)})
    write_json(RAW / "report_manifest.json", {"retrieved_at": now(), "reports": manifest}, refresh=True)
    print(f"reports {len(manifest)}", flush=True)


if __name__ == "__main__":
    main()
