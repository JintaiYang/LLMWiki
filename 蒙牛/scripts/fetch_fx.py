"""下载中国货币网港币兑人民币中间价。已有成功文件默认不覆盖。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

import common

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
OUT = RAW / "fx_hkd.json"


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and "--refresh" not in sys.argv:
        current = json.loads(OUT.read_text())
        if current.get("selected"):
            print("fx skip", current.get("selected"))
            return
    cutoff = "2026-12-04"
    price_path = RAW / "a_history.json"
    if price_path.exists():
        selected_price = json.loads(price_path.read_text()).get("selected") or {}
        cutoff = selected_price.get("date") or cutoff
    response = requests.post(
        "https://www.chinamoney.com.cn/ags/ms/cm-u-bk-ccpr/CcprHisNew",
        data={"startDate": "2026-11-01", "endDate": cutoff, "currency": "HKD/CNY", "pageNum": 1, "pageSize": 50},
        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.chinamoney.com.cn/chinese/bkccpr/"},
        timeout=30,
    )
    response.raise_for_status()
    records = response.json().get("records") or []
    chosen = None
    for row in records:
        date = str(row.get("date") or "")
        values = row.get("values") or []
        rate = common.cny_per_hkd(values[0] if values else None)
        if date and date <= cutoff and rate is not None:
            if chosen is None or date > chosen["date"]:
                chosen = {
                    "date": date,
                    "cny_per_hkd": rate,
                    "pair": "HKD/CNY",
                    "source": "中国货币网人民币汇率中间价",
                }
    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "function": "chinamoney CcprHisNew",
        "cutoff": cutoff,
        "selected": chosen,
        "records": records,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False))
    print("fx", chosen, "rows", len(records))


if __name__ == "__main__":
    main()
