"""下载恒瑞医药新浪三表。已有文件默认不覆盖。python3 scripts/fetch_financials.py [--refresh]"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import akshare as ak

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
STOCK = "sh600276"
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
        "unit_assumption": "元",
        "records": json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso")),
    }
    (RAW / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False))
    return len(payload["records"])


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    refresh = "--refresh" in sys.argv
    for name, call in TASKS.items():
        path = RAW / f"{name}.json"
        if path.exists() and not refresh:
            print(name, "skip", path.stat().st_size)
            continue
        try:
            rows = save(name, call())
            print(name, "rows", rows)
        except Exception as exc:
            (RAW / f"{name}.error.json").write_text(json.dumps({
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "task": name,
                "error": str(exc),
            }, ensure_ascii=False))
            print(name, "ERROR", exc)


if __name__ == "__main__":
    main()
