#!/usr/bin/env python3
"""摘要、历史页和研究台使用同一套抽取数字。"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_dashboard import build_ttm
from render_wiki import yi, yuan


def main() -> None:
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    latest = extract["annual"][-1]
    summary = (ROOT / "01_投资驾驶舱" / "一页投资摘要.md").read_text()
    history = (ROOT / "05_财务" / "历史财务数据.md").read_text()
    revenue, parent, cash = yi(latest["revenue"]), yi(latest["net_income_parent"]), yi(latest["cfo"])
    for label, text in (("摘要", summary), ("历史财务", history)):
        if revenue not in text or parent not in text:
            raise SystemExit(f"{label} 缺少 {revenue} 或 {parent}")
    if cash not in summary and cash not in history:
        raise SystemExit("经营现金流没有出现在摘要或历史页")
    if valuation.get("price") and yuan(valuation["price"]["close"]) not in summary:
        raise SystemExit("摘要没有收盘价")
    if "建议买入" in summary or "建议卖出" in summary:
        raise SystemExit("摘要出现了买卖指令")
    data = json.loads((ROOT / "dashboard" / "data.json").read_text())
    annual = data["modes"]["annual"][-1]
    if annual["values"]["revenue"] != latest["revenue"] or annual["values"]["net_income_parent"] != latest["net_income_parent"] or annual["values"]["cfo"] != latest["cfo"]:
        raise SystemExit("研究台与 extract 的收入、归母净利润或经营现金流不一致")
    ttm = build_ttm(extract["cumulative"])
    latest_ttm = next(row for row in ttm if row["period_end"] == latest["period_end"])
    if latest_ttm["values"]["revenue"] != latest["revenue"]:
        raise SystemExit("年末 TTM 收入不等于全年收入")
    per_share = yuan(valuation["scenarios"]["基准"]["per_share"])
    if per_share not in (ROOT / "08_估值" / "三情景估值.md").read_text():
        raise SystemExit(f"三情景页缺少基准每股 {per_share}")
    index = (ROOT / "00_导航与规则" / "页面索引.md").read_text()
    missing = []
    for name in re.findall(r"\[\[([^\]]+)\]\]", index):
        if not list(ROOT.rglob(f"{name}.md")):
            missing.append(name)
    if missing:
        raise SystemExit(f"页面索引缺文件：{missing}")
    plugin = (ROOT / "06_行业插件" / "医疗器械关键指标.md").read_text()
    if "体外诊断" not in plugin or "境外" not in plugin:
        raise SystemExit("行业插件缺少产线或境外")
    print("PASS page and dashboard consistency")


if __name__ == "__main__":
    main()
