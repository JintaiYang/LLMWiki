#!/usr/bin/env python3
"""Download Apple SEC source files. Existing files are left untouched unless --refresh."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "02_原始资料" / "sec" / "raw"
CIK = "0000320193"
UA = "AppleLLMWiki/1.0 (personal research; contact: research@example.com)"
PAUSE = 0.2


def fetch(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urlopen(request, timeout=120) as response:
        return response.read()


def save(path: Path, payload: bytes, refresh: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not refresh:
        print(f"skip {path.relative_to(ROOT)}")
        return
    path.write_bytes(payload)
    print(f"wrote {path.relative_to(ROOT)} ({len(payload)} bytes)")
    time.sleep(PAUSE)


def submission_documents(refresh: bool) -> dict:
    primary = RAW / "submissions.json"
    save(primary, fetch(f"https://data.sec.gov/submissions/CIK{CIK}.json"), refresh)
    document = json.loads(primary.read_text())
    files = document.get("filings", {}).get("files", [])
    for item in files:
        name = item["name"]
        target = RAW / "submissions" / name
        save(target, fetch(f"https://data.sec.gov/submissions/{name}"), refresh)
    return document


def filing_rows(document: dict) -> list[dict]:
    rows = []

    def absorb(blob: dict) -> None:
        if "filings" in blob and "recent" in blob["filings"]:
            recent = blob["filings"]["recent"]
        elif "form" in blob:
            recent = blob
        else:
            return
        count = len(recent["form"])
        for index in range(count):
            rows.append({key: recent[key][index] for key in recent})

    absorb(document)
    for path in sorted((RAW / "submissions").glob("*.json")):
        absorb(json.loads(path.read_text()))
    return rows


def annual_reports(rows: list[dict]) -> list[dict]:
    chosen = {}
    for row in rows:
        if row.get("form") != "10-K":
            continue
        report_date = row.get("reportDate") or ""
        if len(report_date) < 10:
            continue
        year = int(report_date[:4])
        month = int(report_date[5:7])
        fiscal_year = year if month >= 6 else year - 1
        if fiscal_year < 2016:
            continue
        current = chosen.get(fiscal_year)
        if current is None or row.get("filingDate", "") > current["filingDate"]:
            chosen[fiscal_year] = {**row, "fiscal_year": fiscal_year}
    return [chosen[year] for year in sorted(chosen)]


def download_reports(reports: list[dict], refresh: bool) -> None:
    for report in reports:
        accession = report["accessionNumber"].replace("-", "")
        name = f"{report['fiscal_year']}-{report['accessionNumber']}.htm"
        url = f"https://www.sec.gov/Archives/edgar/data/{int(CIK)}/{accession}/{report['primaryDocument']}"
        save(RAW / "10k" / name, fetch(url), refresh)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    save(RAW / "companyfacts.json", fetch(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CIK}.json"), args.refresh)
    document = submission_documents(args.refresh)
    reports = annual_reports(filing_rows(document))
    (RAW / "10k-index.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2))
    print(f"10-K count: {len(reports)}")
    download_reports(reports, args.refresh)


if __name__ == "__main__":
    main()
