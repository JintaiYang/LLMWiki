"""下载中芯国际新浪三表。已有文件默认不覆盖。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import akshare as ak
import requests

ROOT = Path(__file__).resolve().parents[1]


def install_timeout():
    original = requests.sessions.Session.request

    def timed(self, *args, **kwargs):
        kwargs.setdefault("timeout", 60)
        return original(self, *args, **kwargs)

    requests.sessions.Session.request = timed
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
STOCK = "sh688981"
TASKS = {
    "sina_income": lambda: ak.stock_financial_report_sina(stock=STOCK, symbol="利润表"),
    "sina_balance": lambda: ak.stock_financial_report_sina(stock=STOCK, symbol="资产负债表"),
    "sina_cashflow": lambda: ak.stock_financial_report_sina(stock=STOCK, symbol="现金流量表"),
}


def save(name, frame):
    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "akshare_version": ak.__version__,
        "function": "stock_financial_report_sina",
        "stock": STOCK,
        "task": name,
        "columns": list(frame.columns),
        "records": json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso")),
    }
    (RAW / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False))
    return len(payload["records"]), list(frame.columns)


def main():
    install_timeout()
    RAW.mkdir(parents=True, exist_ok=True)
    refresh = "--refresh" in sys.argv
    for name, call in TASKS.items():
        path = RAW / f"{name}.json"
        if path.exists() and not refresh:
            print(name, "skip", path.stat().st_size)
            continue
        try:
            rows, columns = save(name, call())
            print(name, "rows", rows, "cols", len(columns))
        except Exception as exc:
            (RAW / f"{name}.error.json").write_text(json.dumps({
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "task": name,
                "error": str(exc),
            }, ensure_ascii=False))
            print(name, "ERROR", exc)


if __name__ == "__main__":
    main()
