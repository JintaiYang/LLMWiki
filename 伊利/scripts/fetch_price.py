"""下载伊利不复权日线，选出不晚于 2026-12-04 的收盘价。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
CUTOFF = "2026-12-04"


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


def main():
    import akshare as ak
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "a_history.json"
    if path.exists() and "--refresh" not in sys.argv:
        print("a_history skip")
        return
    try:
        frame = ak.stock_zh_a_hist(symbol="600887", start_date="20261101", end_date="20261205", adjust="")
        records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
        payload = {
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "akshare_version": ak.__version__,
            "function": "stock_zh_a_hist",
            "symbol": "600887",
            "adjust": "",
            "records": records,
            "selected": select_close(records),
        }
    except Exception as exc:
        payload = {"retrieved_at": datetime.now(timezone.utc).isoformat(), "error": str(exc), "selected": None}
        path = RAW / "a_history.error.json"
    path.write_text(json.dumps(payload, ensure_ascii=False))
    print(payload.get("selected") or payload.get("error"))


if __name__ == "__main__":
    main()
