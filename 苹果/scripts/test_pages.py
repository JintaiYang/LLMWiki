#!/usr/bin/env python3
"""Check that the summary, history page, and dashboard use the extract."""

from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_dashboard import build_ttm, pack


def yi(value: int) -> str:
    amount = (Decimal(value) / Decimal("100000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount:,.1f}"


def main() -> None:
    extract = json.loads((ROOT / "02_原始资料" / "sec" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    latest = extract["annual"][-1]
    summary = (ROOT / "01_投资驾驶舱" / "一页投资摘要.md").read_text()
    history = (ROOT / "05_财务" / "历史财务数据.md").read_text()
    revenue = yi(latest["revenue"])
    net_income = yi(latest["net_income"])
    cash = yi(latest["cfo"])
    for label, text in (("摘要", summary), ("历史财务", history)):
        if revenue not in text or net_income not in text:
            raise SystemExit(f"{label} 缺少 {revenue} 或 {net_income}")
    if cash not in summary and cash not in history:
        raise SystemExit("经营现金流没有出现在摘要或历史页")
    if "345.87" not in summary:
        raise SystemExit("摘要没有收盘价")
    if "建议买入" in summary or "建议卖出" in summary:
        raise SystemExit("摘要出现了买卖指令")
    data = json.loads((ROOT / "dashboard" / "data.json").read_text())
    annual = data["modes"]["annual"][-1]
    if annual["values"]["revenue"] != latest["revenue"] or annual["values"]["net_income"] != latest["net_income"] or annual["values"]["cfo"] != latest["cfo"]:
        raise SystemExit("研究台与 extract 的收入、净利润或经营现金流不一致")
    quarters = [pack(row) for row in extract["quarters"]]
    ttm = build_ttm(quarters)
    latest_ttm = next(row for row in ttm if row["period_end"] == latest["period_end"])
    if latest_ttm["values"]["revenue"] != latest["revenue"]:
        raise SystemExit("年末 TTM 收入不等于全年收入")
    q4 = [row for row in extract["quarters"] if row["fy"] == 2026 and row["fp"] == "Q4"][0]
    three = [row for row in extract["quarters"] if row["fy"] == 2026 and row["fp"] in {"Q1", "Q2", "Q3"}]
    if q4["revenue"] + sum(row["revenue"] for row in three) != latest["revenue"]:
        raise SystemExit("2026 四季收入加总不等于全年")
    per_share = f"{Decimal(str(valuation['scenarios']['基准']['per_share'])).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}"
    if per_share not in (ROOT / "08_估值" / "三情景估值.md").read_text():
        raise SystemExit(f"三情景页缺少基准每股 {per_share}")
    print("PASS page and dashboard consistency")


if __name__ == "__main__":
    main()
