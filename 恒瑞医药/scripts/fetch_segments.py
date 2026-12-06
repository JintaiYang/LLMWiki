"""下载主营构成。先试 SH600276，失败再试 600276。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"


def main():
    import akshare as ak
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "ak_segments.json"
    if path.exists() and "--refresh" not in sys.argv:
        print("ak_segments skip")
        return
    errors = []
    for symbol in ("SH600276", "600276"):
        try:
            frame = ak.stock_zygc_em(symbol=symbol)
            records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
            payload = {
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "akshare_version": ak.__version__,
                "function": "stock_zygc_em",
                "symbol": symbol,
                "records": records,
            }
            path.write_text(json.dumps(payload, ensure_ascii=False))
            print("ak_segments", symbol, len(records))
            return
        except Exception as exc:
            errors.append(f"{symbol}: {exc}")
    (RAW / "ak_segments.error.json").write_text(json.dumps({
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "error": " | ".join(errors),
    }, ensure_ascii=False))
    print("ak_segments ERROR", errors[-1])


if __name__ == "__main__":
    main()
