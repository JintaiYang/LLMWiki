#!/usr/bin/env python3
"""勾稽研究台数据。"""
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
subprocess.check_call([sys.executable, str(ROOT / "scripts" / "build_research.py")])
from build_research import dcf, solve_growth

data = json.loads((ROOT / "dashboard" / "data.json").read_text(encoding="utf-8"))


def close(left, right, tol=0.02):
    if left is None or right is None or abs(left - right) > tol:
        raise SystemExit(f"不一致: {left} vs {right}")


fy = {row["fy"]: row for row in data["cumulative"] if row["fp"] == "FY"}
close(fy[2025]["revenue"], 138.0025166395, 1e-6)
close(fy[2025]["parent_np"], 18.6930080565, 1e-6)
close(fy[2025]["cfo"], 26.7901884949, 1e-6)
close(fy[2025]["owner_cash"], 5.8583688428, 1e-4)
close(fy[2025]["net_cash"], 94.2600442929, 1e-4)
close(fy[2025]["assets"] - fy[2025]["liabilities"] - fy[2025]["total_equity"], 0, 0.02)
if fy[2025]["trading_fa"] is None or fy[2025]["trading_fa"] < 40:
    raise SystemExit("2025 交易性金融资产未被年报补上")

q4 = next(row for row in data["quarters"] if row["id"] == "2025Q4")
close(q4["revenue"], 49.4133527122, 0.02)
close(q4["cfo"], 25.7180558504, 0.05)
q3 = next(row for row in data["quarters"] if row["id"] == "2026Q3")
close(q3["revenue"], 35.2864743697, 0.02)

modality = data["segments"]["modality"][1]
total = sum(modality[key] for key in ("CT", "MR", "MI", "XR", "RT"))
close(total, 113.898465, 0.001)

valuation = data["valuation"]
if valuation["implied_status"] != "区间内无解":
    raise SystemExit(valuation["implied_status"])
base = valuation["scenarios"]["base"]
equity = dcf(valuation["c0_yuan"], base["g"], base["g_term"], base["r"], valuation["net_cash_yuan"])
close(equity / valuation["shares"], base["per_share"], 0.01)
if not (base["r"] > base["g_term"]):
    raise SystemExit("折现率没有高于永续增长")
# 终值不重复计算第 10 年现金：手算现值应与函数一致
manual = valuation["net_cash_yuan"]
cash = None
for year in range(1, 11):
    cash = valuation["c0_yuan"] * (1 + base["g"]) ** year
    manual += cash / (1 + base["r"]) ** year
manual += cash * (1 + base["g_term"]) / (base["r"] - base["g_term"]) / (1 + base["r"]) ** 10
close(manual, equity, 1)
if solve_growth(valuation["c0_yuan"], base["g_term"], base["r"], valuation["net_cash_yuan"], valuation["market_cap_yuan"]) is not None:
    raise SystemExit("反向估值不应在区间内有解")
high = dcf(valuation["c0_yuan"], 0.25, base["g_term"], base["r"], valuation["net_cash_yuan"])
if high >= valuation["market_cap_yuan"]:
    raise SystemExit("25% 增速已经覆盖市值，无解判断错误")

print("ok")
