"""下载恒瑞医药不复权日线，选出不晚于 2026-12-04 的收盘价。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
CUTOFF = "2026-12-04"
SYMBOL = "600276"


def select_close(rows, cutoff=CUTOFF):
    best = None
    for row in rows:
        date = str(row.get("日期", ""))[:10]
        close = row.get("收盘")
        if not date or date > cutoff or close is None:
            continue
        if best is None or date > best["date"]:
            best = {"date": date, "close": float(close)}
    return best


def tencent_rows():
    import requests
    url = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600276,day,2026-11-01,2026-12-04,80,"
    response = requests.get(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}, timeout=30)
    response.raise_for_status()
    body = response.json()
    bars = body.get("data", {}).get("sh600276", {}).get("day") or []
    rows = [{"日期": bar[0], "收盘": float(bar[2])} for bar in bars if len(bar) >= 3]
    return url, body, rows


def main():
    import akshare as ak
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "a_history.json"
    if path.exists() and "--refresh" not in sys.argv:
        print("a_history skip")
        return
    try:
        frame = ak.stock_zh_a_hist(symbol=SYMBOL, start_date="20261101", end_date="20261205", adjust="")
        records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
        payload = {
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "function": "stock_zh_a_hist",
            "symbol": SYMBOL,
            "adjust": "",
            "records": records,
            "selected": select_close(records),
        }
    except Exception as exc:
        try:
            url, body, rows = tencent_rows()
            payload = {
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "function": "tencent_unadjusted_daily",
                "url": url,
                "symbol": "sh600276",
                "adjust": "",
                "error_primary": str(exc),
                "records": rows,
                "raw_bars": body,
                "selected": select_close(rows),
            }
        except Exception as second:
            payload = {
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "error": f"{exc} | {second}",
                "selected": None,
            }
            path = RAW / "a_history.error.json"
    path.write_text(json.dumps(payload, ensure_ascii=False))
    print(payload.get("selected") or payload.get("error"))


if __name__ == "__main__":
    main()
