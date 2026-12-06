#!/usr/bin/env python3
"""Page numbers match the extract after display rounding, and links resolve."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from display import yi_text

ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> None:
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    latest = extract["annual"][-1]
    summary = (ROOT / "01_投资驾驶舱" / "一页投资摘要.md").read_text()
    history = (ROOT / "05_财务" / "历史财务数据.md").read_text()
    dashboard = json.loads((ROOT / "dashboard" / "data.json").read_text())
    annual = dashboard["modes"]["annual"][-1]["values"]
    for label, raw in (("收入", latest["revenue"]), ("归母", latest["parent_net_income"]), ("现金流", latest["cfo"])):
        text = yi_text(raw)
        if text not in summary or text not in history:
            fail(f"{label} {text} 没有同时出现在摘要和历史财务")
        if yi_text(annual[{"收入": "revenue", "归母": "parent_net_income", "现金流": "cfo"}[label]]) != text:
            fail(f"研究台 {label} 与抽取不一致")
    names = {path.stem for path in ROOT.rglob("*.md")}
    missing = []
    for path in ROOT.rglob("*.md"):
        if "13_模板" in str(path):
            continue
        for link in re.findall(r"\[\[([^\]|#]+)\]\]", path.read_text()):
            if link not in names:
                missing.append(f"{path.name} -> {link}")
    if missing:
        fail("断链 " + "; ".join(missing[:12]))
    joined = "\n".join(path.read_text() for path in ROOT.rglob("*.md") if "13_模板" not in str(path))
    if "目标价" in joined:
        fail("页面出现了目标价")
    print("PASS pages")


if __name__ == "__main__":
    main()
