"""下载东财主营构成。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"


def main():
    import akshare as ak
    import requests
    original = requests.sessions.Session.request

    def timed(self, *args, **kwargs):
        kwargs.setdefault("timeout", 60)
        return original(self, *args, **kwargs)

    requests.sessions.Session.request = timed
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / "ak_segments.json"
    if path.exists() and "--refresh" not in sys.argv:
        print("ak_segments skip")
        return
    errors = []
    for symbol in ("SH688981", "688981"):
        try:
            frame = ak.stock_zygc_em(symbol=symbol)
            records = json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso"))
            payload = {
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "akshare_version": ak.__version__,
                "function": "stock_zygc_em",
                "symbol": symbol,
                "columns": list(frame.columns),
                "records": records,
            }
            path.write_text(json.dumps(payload, ensure_ascii=False))
            print("ak_segments", symbol, len(records), list(frame.columns))
            return
        except Exception as exc:
            errors.append(f"{symbol}: {exc}")
    (RAW / "ak_segments.error.json").write_text(json.dumps({
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "error": " | ".join(errors),
    }, ensure_ascii=False))
    print("ak_segments ERROR", errors[-1] if errors else "none")


if __name__ == "__main__":
    main()
