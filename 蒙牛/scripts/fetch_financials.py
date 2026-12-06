"""下载蒙牛港股三表。已有文件默认不覆盖。python3 scripts/fetch_financials.py [--refresh]"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import akshare as ak
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
TASKS = {
    "em_income": "利润表",
    "em_balance": "资产负债表",
    "em_cashflow": "现金流量表",
}


def save_frame(name, frame):
    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "akshare_version": ak.__version__,
        "function": "stock_financial_hk_report_em",
        "stock": "02319",
        "symbol": TASKS[name],
        "indicator": "报告期",
        "records": json.loads(frame.to_json(orient="records", force_ascii=False, date_format="iso")),
    }
    (RAW / f"{name}.json").write_text(json.dumps(payload, ensure_ascii=False))
    return len(payload["records"])


def save_meta():
    url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
    params = {
        "reportName": "RPT_CUSTOM_HKSK_APPFN_CASHFLOW_SUMMARY",
        "columns": "SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,REPORT_DATE,FISCAL_YEAR,CURRENCY,ACCOUNT_STANDARD,REPORT_TYPE",
        "filter": '(SECUCODE="02319.HK")',
        "source": "F10",
        "client": "PC",
    }
    data = requests.get(url, params=params, timeout=30).json()["result"]["data"][0]["REPORT_LIST"]
    currencies = sorted({row.get("CURRENCY") for row in data})
    standards = sorted({row.get("ACCOUNT_STANDARD") for row in data})
    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "currency": currencies[0] if len(currencies) == 1 else None,
        "currencies": currencies,
        "accounting": standards[0] if len(standards) == 1 else None,
        "reports": data,
    }
    (RAW / "em_meta.json").write_text(json.dumps(payload, ensure_ascii=False))
    print("meta", payload["currency"], payload["accounting"])


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    refresh = "--refresh" in sys.argv
    for name, symbol in TASKS.items():
        path = RAW / f"{name}.json"
        if path.exists() and not refresh:
            print(name, "skip", path.stat().st_size)
            continue
        try:
            frame = ak.stock_financial_hk_report_em(stock="02319", symbol=symbol, indicator="报告期")
            print(name, "rows", save_frame(name, frame))
        except Exception as exc:
            (RAW / f"{name}.error.json").write_text(json.dumps({
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "task": name,
                "error": str(exc),
            }, ensure_ascii=False))
            print(name, "ERROR", exc)
    if (not (RAW / "em_meta.json").exists()) or refresh:
        try:
            save_meta()
        except Exception as exc:
            (RAW / "em_meta.error.json").write_text(json.dumps({"error": str(exc)}, ensure_ascii=False))
            print("meta ERROR", exc)


if __name__ == "__main__":
    main()
