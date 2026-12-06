"""Collect issuer annual reports and locate the consolidated balance sheets."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode

from pypdf import PdfReader

import liquor_pipeline as pipeline

PDF_DIR = pipeline.ROOT / "02_原始资料" / "03_公司披露" / "2025年报"
AUDIT_DIR = pipeline.ROOT / "04_运维报告" / "dcf核验"


def request(url):
    return subprocess.run(["curl", "-fLsS", "--retry", "2", "--max-time", "40", url],
                          capture_output=True, check=True).stdout


def is_annual_report(title):
    compact = re.sub(r"\s+", "", title)
    return bool(re.search(r"2025年年度报告(?:全文|[（(](?:修订|更新|更正).*?[）)])?$", compact)) and not any(
        t in compact for t in ("摘要", "英文", "关于", "回复", "问询", "说明", "提示", "取消"))


def collect(code, name):
    metadata_path = PDF_DIR / f"{code}.json"
    pdf_path = PDF_DIR / f"{code}.pdf"
    metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else None
    if not (metadata and pdf_path.exists() and is_annual_report(metadata["title"])):
        selected = None
        for page in range(1, 6):
            params = {"sr": "-1", "page_size": "100", "page_index": str(page), "ann_type": "A", "stock_list": code,
                      "begin_time": "2026-01-01", "end_time": date.today().isoformat()}
            result = json.loads(request("https://np-anotice-stock.eastmoney.com/api/security/ann?" + urlencode(params)))
            records = result["data"]["list"]
            candidates = [r for r in records if is_annual_report(r["title"])]
            if candidates:
                selected = candidates[0]
                break
            if len(records) < 100:
                break
        if not selected:
            raise ValueError(f"{code} 未找到2025年报全文公告")
        if not any(item["stock_code"] == code for item in selected["codes"]):
            raise ValueError("公告公司不匹配")
        url = f"https://pdf.dfcfw.com/pdf/H2_{selected['art_code']}_1.pdf"
        content = request(url)
        if not content.startswith(b"%PDF"):
            raise ValueError("公告附件不是PDF")
        pdf_path.write_bytes(content)
        metadata = {"code": code, "name": name, "title": selected["title"], "source_date": selected["notice_date"][:10],
                    "url": url, "art_code": selected["art_code"], "file": str(pdf_path.relative_to(pipeline.ROOT)),
                    "sha256": hashlib.sha256(content).hexdigest()}
        pipeline.dump(metadata_path, metadata)
    reader = PdfReader(pdf_path)
    found = None
    for index in range(min(15, len(reader.pages)), min(180, len(reader.pages))):
        text = reader.pages[index].extract_text() or ""
        compact = re.sub(r"\s+", "", text)
        if "合并资产负债表" in compact:
            following = "".join(reader.pages[j].extract_text() or "" for j in range(index, min(index + 3, len(reader.pages))))
            if "货币资金" in re.sub(r"\s+", "", following):
                found = index
                break
    if found is None:
        raise ValueError(f"{code} 未定位合并资产负债表")
    pages = []
    for index in range(found, min(found + 4, len(reader.pages))):
        text = reader.pages[index].extract_text() or ""
        next_statement = re.search(r"母公司资产负债表|合并利润表", text)
        final = index > found and next_statement is not None
        if final:
            text = text[:next_statement.start()]
        pages.append({"page": index + 1, "text": text})
        if final:
            break
    text_file = AUDIT_DIR / f"{code}_balance.txt"
    text_file.write_text("\n\n".join(f"PDF PAGE {p['page']}\n{p['text']}" for p in pages), encoding="utf-8")
    labels = ["货币资金", "短期借款", "长期借款", "应付债券", "一年内到期的非流动负债", "租赁负债", "流动负债合计", "非流动负债合计"]
    matches = []
    for p in pages:
        for line in p["text"].splitlines():
            compact = re.sub(r"\s+", "", line)
            if any(label in compact for label in labels):
                matches.append({"page": p["page"], "line": line})
    result = {**metadata, "pdf_pages": len(reader.pages), "balance_pages": [p["page"] for p in pages], "lines": matches}
    pipeline.dump(AUDIT_DIR / f"{code}_report.json", result)
    return result


def main():
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    results, failures = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(collect, code, name): code for code, name in pipeline.COMPANIES.items()}
        for job in as_completed(jobs):
            code = jobs[job]
            try:
                result = job.result()
                results.append(result)
                print(json.dumps({"code": code, "name": result["name"], "balance_pages": result["balance_pages"], "lines": result["lines"]}, ensure_ascii=False), flush=True)
            except Exception as error:
                failures.append({"code": code, "error": str(error)})
                print(json.dumps(failures[-1], ensure_ascii=False), flush=True)
    pipeline.dump(AUDIT_DIR / "reports.json", {"reports": sorted(results, key=lambda r: r["code"]), "failures": failures})
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
