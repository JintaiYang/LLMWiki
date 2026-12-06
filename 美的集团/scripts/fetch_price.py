#!/usr/bin/env python3
"""Save a dated A-share close, H-share close and HKD middle rate.

AKShare daily history is tried first. When that call has already failed, the Tencent
unadjusted daily response is saved as the price source. Existing files stay unless --refresh.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare"
OUT = ROOT / "02_原始资料" / "price.json"
CUTOFF = dt.date(2026, 12, 4)


def save_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))


def fetch_tencent(symbol: str, name: str, refresh: bool) -> dict:
    path = RAW / f"{name}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    url = f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={symbol},day,2026-11-01,2026-12-04,80,"
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}, timeout=30)
    response.raise_for_status()
    payload = {
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": "tencent_unadjusted_daily",
        "url": url,
        "symbol": symbol,
        "body": response.json(),
    }
    save_json(path, payload)
    return payload


def bars(payload: dict, symbol: str) -> list[list]:
    data = payload["body"]["data"][symbol]
    return data.get("day") or data.get("qfqday") or []


def last_close(rows: list[list]) -> dict | None:
    chosen = None
    for row in rows:
        day = dt.date.fromisoformat(row[0])
        if day <= CUTOFF:
            chosen = row
    if chosen is None:
        return None
    return {"date": chosen[0], "open": float(chosen[1]), "close": float(chosen[2]), "high": float(chosen[3]), "low": float(chosen[4])}


def fetch_fx(refresh: bool) -> dict:
    path = RAW / "fx_hkd_safe.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    import akshare as ak
    frame = ak.currency_boc_safe()
    records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
    payload = {
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "akshare_version": ak.__version__,
        "task": "currency_boc_safe",
        "columns": list(frame.columns),
        "records": records,
    }
    save_json(path, payload)
    return payload


def parse_fx_day(value) -> dt.date | None:
    if value is None:
        return None
    text = str(value)[:10].replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def hkd_rate(payload: dict) -> dict | None:
    chosen = None
    for row in payload.get("records", []):
        day = parse_fx_day(row.get("日期"))
        rate = row.get("港元")
        if day is None or rate is None or day > CUTOFF:
            continue
        if chosen is None or day > chosen[0]:
            chosen = (day, float(rate))
    if chosen is None:
        return None
    raw = chosen[1]
    per_hkd = raw / 100 if raw > 10 else raw
    return {
        "date": chosen[0].isoformat(),
        "raw_hkd_quote": raw,
        "hkd_cny": per_hkd,
        "quote_unit": "人民币/100港元，已换算为人民币/港元" if raw > 10 else "人民币/港元",
        "source": "02_原始资料/AKShare/fx_hkd_safe.json",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    a_raw = fetch_tencent("sz000333", "a_history_tencent", args.refresh)
    h_raw = fetch_tencent("hk00300", "hk_history_tencent", args.refresh)
    fx_raw = fetch_fx(args.refresh)
    price = {
        "as_of": "2026-12-06",
        "cutoff": CUTOFF.isoformat(),
        "rule": "不晚于 2026-12-04 的最后一条不复权收盘",
        "akshare_a_error": "02_原始资料/AKShare/a_history.error.json",
        "akshare_h_error": "02_原始资料/AKShare/hk_history.error.json",
        "a": last_close(bars(a_raw, "sz000333")),
        "h": last_close(bars(h_raw, "hk00300")),
        "fx": hkd_rate(fx_raw),
    }
    if price["a"]:
        price["a"]["currency"] = "CNY"
        price["a"]["source"] = "02_原始资料/AKShare/a_history_tencent.json"
    if price["h"]:
        price["h"]["currency"] = "HKD"
        price["h"]["source"] = "02_原始资料/AKShare/hk_history_tencent.json"
    save_json(OUT, price)
    print(json.dumps({"a": price["a"], "h": price["h"], "fx": price["fx"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
