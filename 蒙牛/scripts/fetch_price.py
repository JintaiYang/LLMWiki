"""下载蒙牛不复权日线和行情日总股本。已有成功文件默认不覆盖。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "AKShare" / "20261206"
OUT = RAW / "a_history.json"
CUTOFF = "2026-12-04"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"}


def kline():
    """腾讯单次大约返回 800 根，从截止日期往回取。分四段拼到 2016 年。"""
    merged = {}
    for end in ("2026-12-04", "2023-06-30", "2020-06-30", "2017-06-30"):
        response = requests.get(
            "https://web.ifzq.gtimg.cn/appstock/app/kline/kline",
            params={"param": f"hk02319,day,2016-01-01,{end},800,"},
            headers=HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 0:
            raise RuntimeError(payload.get("msg") or "kline failed")
        for item in payload["data"]["hk02319"]["day"]:
            merged[item[0]] = item
    return [merged[key] for key in sorted(merged)]


def quote_fields():
    response = requests.get("https://qt.gtimg.cn/q=r_hk02319", headers=HEADERS, timeout=20)
    response.encoding = "gbk"
    text = response.text
    start = text.find("\"")
    end = text.rfind("\"")
    return text[start + 1:end].split("~")


def issued_shares(close, fields):
    numbers = []
    for field in fields:
        try:
            numbers.append(float(field))
        except ValueError:
            continue
    candidates = [number for number in numbers if number >= 1_000_000_000]
    for number in candidates:
        cap_yi = close * number / 100_000_000
        if any(abs(cap_yi - other) < 0.02 for other in numbers if other < 100_000):
            return number
    return None


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and "--refresh" not in sys.argv:
        current = json.loads(OUT.read_text())
        if current.get("selected"):
            print("price skip", current.get("selected"))
            return
    rows = []
    selected = None
    errors = []
    try:
        for item in kline():
            date = item[0]
            if date < "2016-01-01" or date > "2026-12-06":
                continue
            row = {
                "date": date,
                "open": float(item[1]),
                "close": float(item[2]),
                "high": float(item[3]),
                "low": float(item[4]),
                "volume": float(item[5]),
            }
            rows.append(row)
            if date <= CUTOFF:
                selected = {"date": date, "close": row["close"], "currency": "HKD", "adjust": "", "source": "腾讯日线 hk02319"}
    except Exception as exc:
        errors.append(str(exc))
    if selected:
        try:
            fields = quote_fields()
            shares = issued_shares(selected["close"], fields)
            selected["issued_shares"] = shares
            selected["issued_shares_source"] = "腾讯行情同一时点总股本" if shares else None
            selected["quote_raw"] = "~".join(fields)
        except Exception as exc:
            errors.append(str(exc))
            selected["issued_shares"] = None
    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "symbol": "hk02319",
        "adjust": "",
        "errors": errors,
        "selected": selected,
        "records": rows,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False))
    if selected is None:
        (RAW / "a_history.error.json").write_text(json.dumps({"errors": errors}, ensure_ascii=False))
    print("price", {key: selected.get(key) for key in ("date", "close", "issued_shares")} if selected else None, "rows", len(rows))


if __name__ == "__main__":
    main()
