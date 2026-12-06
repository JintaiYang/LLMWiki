#!/usr/bin/env python3
"""Save AKShare snapshots for Midea. Existing files stay unless --refresh is passed."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import akshare as ak
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare"
AS_OF = "20261206"
MARKET_END = "20261204"
MARKET_START = "20261101"


def install_timeout() -> None:
    original = requests.sessions.Session.request

    def timed(self, *args, **kwargs):
        kwargs.setdefault("timeout", 60)
        return original(self, *args, **kwargs)

    requests.sessions.Session.request = timed


TASKS = {
    "sina_income": lambda: ak.stock_financial_report_sina(stock="sz000333", symbol="利润表"),
    "sina_balance": lambda: ak.stock_financial_report_sina(stock="sz000333", symbol="资产负债表"),
    "sina_cashflow": lambda: ak.stock_financial_report_sina(stock="sz000333", symbol="现金流量表"),
    "a_history": lambda: ak.stock_zh_a_hist(symbol="000333", start_date=MARKET_START, end_date=MARKET_END, adjust=""),
    "hk_history": lambda: ak.stock_hk_hist(symbol="00300", start_date=MARKET_START, end_date=MARKET_END, adjust=""),
    "fx_hkd": lambda: ak.currency_boc_sina(symbol="港币", start_date=MARKET_START, end_date=AS_OF),
    "dividends": lambda: ak.stock_history_dividend_detail(symbol="000333", indicator="分红"),
    "annual_index": lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol="000333", start_date="20160101", end_date=AS_OF, keyword="年度报告"),
    "latest_index": lambda: ak.stock_zh_a_disclosure_report_cninfo(symbol="000333", start_date="20260101", end_date=AS_OF),
    "segments": lambda: ak.stock_zygc_em(symbol="SZ000333"),
    "profile": lambda: ak.stock_individual_info_em(symbol="000333"),
}


def save_frame(name: str, frame) -> dict:
    records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
    payload = {
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "akshare_version": ak.__version__,
        "task": name,
        "symbol": "000333.SZ / 0300.HK",
        "columns": list(frame.columns),
        "records": records,
    }
    (RAW / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    frame.to_csv(RAW / f"{name}.csv", index=False)
    return {"task": name, "rows": len(records), "columns": list(frame.columns)}


def run(name: str, refresh: bool) -> dict:
    target = RAW / f"{name}.json"
    if target.exists() and not refresh:
        return {"task": name, "skipped": True, "file": str(target.relative_to(ROOT))}
    try:
        frame = TASKS[name]()
        return save_frame(name, frame)
    except Exception as exc:
        payload = {
            "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "task": name,
            "error": str(exc),
        }
        (RAW / f"{name}.error.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        return {"task": name, "error": str(exc)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="*")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    install_timeout()
    RAW.mkdir(parents=True, exist_ok=True)
    names = args.tasks or list(TASKS)
    unknown = [name for name in names if name not in TASKS]
    if unknown:
        raise SystemExit(f"未知任务: {unknown}")
    for name in names:
        print(json.dumps(run(name, args.refresh), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.exit(main())
