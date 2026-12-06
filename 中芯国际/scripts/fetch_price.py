"""保存不晚于 2026-12-04 的 A/H 不复权收盘，以及港元中间价。"""
import datetime as dt
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
OUT = ROOT / "02_原始资料" / "price.json"
CUTOFF = dt.date(2026, 12, 4)


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))


def fetch_tencent(symbol, name, refresh):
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


def bars(payload, symbol):
    data = payload["body"]["data"][symbol]
    return data.get("day") or data.get("qfqday") or []


def last_close(rows):
    chosen = None
    for row in rows:
        day = dt.date.fromisoformat(row[0])
        if day <= CUTOFF:
            chosen = row
    if chosen is None:
        return None
    return {"date": chosen[0], "open": float(chosen[1]), "close": float(chosen[2]), "high": float(chosen[3]), "low": float(chosen[4])}


def fetch_fx(refresh):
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


def parse_fx_day(value):
    if value is None:
        return None
    text = str(value)[:10].replace("/", "-").replace(".", "-")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def hkd_rate(payload):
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
        "source": "02_原始资料/AKShare/20261206/fx_hkd_safe.json",
    }


def main():
    refresh = "--refresh" in sys.argv
    RAW.mkdir(parents=True, exist_ok=True)
    a_raw = fetch_tencent("sh688981", "a_history_tencent", refresh)
    h_raw = fetch_tencent("hk00981", "hk_history_tencent", refresh)
    fx_raw = fetch_fx(refresh)
    price = {
        "as_of": "2026-12-06",
        "cutoff": CUTOFF.isoformat(),
        "rule": "不晚于 2026-12-04 的最后一条不复权收盘",
        "a": last_close(bars(a_raw, "sh688981")),
        "h": last_close(bars(h_raw, "hk00981")),
        "fx": hkd_rate(fx_raw),
    }
    if price["a"]:
        price["a"]["currency"] = "CNY"
        price["a"]["source"] = "02_原始资料/AKShare/20261206/a_history_tencent.json"
    if price["h"]:
        price["h"]["currency"] = "HKD"
        price["h"]["source"] = "02_原始资料/AKShare/20261206/hk_history_tencent.json"
    save_json(OUT, price)
    print(json.dumps({"a": price["a"], "h": price["h"], "fx": price["fx"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
