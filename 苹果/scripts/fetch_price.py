#!/usr/bin/env python3
"""Save a dated Nasdaq daily-price response. An existing file is kept unless --refresh."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "02_原始资料" / "sec" / "raw" / "nasdaq-aapl-20261120-20261205.json"
PRICE = ROOT / "02_原始资料" / "sec" / "price.json"
URL = "https://api.nasdaq.com/api/quote/AAPL/historical?assetclass=stocks&fromdate=2026-11-20&todate=2026-12-05&limit=20"
UA = "Mozilla/5.0 (compatible; AppleLLMWiki/1.0; research)"


def parse_close(payload: dict) -> dict | None:
    rows = payload.get("data", {}).get("tradesTable", {}).get("rows") or []
    chosen = None
    for row in rows:
        month, day, year = row["date"].split("/")
        iso = f"{year}-{int(month):02d}-{int(day):02d}"
        if iso <= "2026-12-04" and (chosen is None or iso > chosen["date"]):
            chosen = {
                "date": iso,
                "close": float(row["close"].replace("$", "").replace(",", "")),
                "source": "Nasdaq historical quote API",
                "raw_file": "02_原始资料/sec/raw/nasdaq-aapl-20261120-20261205.json",
            }
    return chosen


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if not OUT.exists() or args.refresh:
        request = Request(URL, headers={"User-Agent": UA, "Accept": "application/json"})
        with urlopen(request, timeout=60) as response:
            OUT.write_bytes(response.read())
        print(f"wrote {OUT.name}")
    else:
        print("skip raw price")
    payload = json.loads(OUT.read_text())
    price = parse_close(payload)
    PRICE.write_text(json.dumps(price, ensure_ascii=False, indent=2))
    print(price)


if __name__ == "__main__":
    main()
