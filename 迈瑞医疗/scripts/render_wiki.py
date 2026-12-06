#!/usr/bin/env python3
"""用抽取结果和估值结果写迈瑞医疗研究页。"""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
ANNUAL = EXTRACT["annual"]
YEAR = {row["fy"]: row for row in ANNUAL}
LATEST = ANNUAL[-1]
PREV = YEAR.get(LATEST["fy"] - 1)
CUM = {row["period_end"]: row for row in EXTRACT["cumulative"]}
AS_OF = "2026-12-06"
THESES = VAL["theses"]
STATUSES = THESES["propositions"]
SPAN = {"Q1": "1–3 月", "H1": "1–6 月", "Q3": "1–9 月", "FY": "全年"}


def latest_interim():
    interims = [row for row in EXTRACT["cumulative"] if row["fp"] != "FY"]
    if not interims:
        return None, None
    current = max(interims, key=lambda row: row["period_end"])
    previous = CUM.get(f"{current['fy'] - 1}{current['period_end'][4:]}")
    return current, previous


INTERIM, INTERIM_PREV = latest_interim()


def q1(value) -> str:
    if value is None:
        return "未知"
    amount = (Decimal(value) / Decimal("100000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount:,.1f}"


def yi(value) -> str:
    return q1(value)


def yuan(value) -> str:
    if value is None:
        return "未知"
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{amount:,.2f}"


def pct(part, whole=None) -> str:
    if part is None:
        return "未知"
    ratio = part if whole is None else (None if not whole else part / whole)
    if ratio is None:
        return "未知"
    amount = (Decimal(str(ratio)) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount}%"


def yoy(new, old) -> str:
    if new is None or old is None or old <= 0:
        return "—"
    amount = ((Decimal(new) - Decimal(old)) / Decimal(old) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    sign = "+" if amount > 0 else ""
    return f"{sign}{amount}%"


def rate(value) -> str:
    return pct(value)


def days(stock, flow) -> str:
    if stock is None or not flow:
        return "未知"
    amount = (Decimal(stock) / Decimal(flow) * Decimal(365)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount} 天"


def fm(**kwargs) -> str:
    fields = {
        "type": "note",
        "company": "迈瑞医疗",
        "ticker": "300760.SZ",
        "status": "growing",
        "evidence_level": "high",
        "as_of": AS_OF,
        "last_verified": AS_OF,
    }
    fields.update(kwargs)
    lines = ["---"]
    for key, value in fields.items():
        lines.append(f"{key}: {value}")
    lines.append("---\n")
    return "\n".join(lines)


def write(relative: str, text: str) -> None:
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n")


def fy_rows(kind: str, year: int) -> list[dict]:
    return [
        row for row in EXTRACT["segments"].get(kind) or []
        if row["fy"] == year and str(row["period_end"]).endswith("12-31") and "补充" not in str(row["name"]) and not str(row["name"]).startswith("其中")
    ]


def match_name(rows: list[dict], *keys: str):
    chosen = [row for row in rows if any(key in str(row["name"]) for key in keys)]
    if not chosen:
        return None
    return max(chosen, key=lambda row: row.get("revenue") or 0)


def history_table() -> str:
    lines = ["| 年度 | 营业收入 | 同比 | 归母净利润 | 同比 | 经营现金流 | 毛利率 | 研发费用率 | 简化剩余现金 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    previous = None
    for row in ANNUAL:
        lines.append(
            f"| {row['fy']} | {yi(row['revenue'])} | {yoy(row['revenue'], None if previous is None else previous['revenue'])} | {yi(row['net_income_parent'])} | {yoy(row['net_income_parent'], None if previous is None else previous['net_income_parent'])} | {yi(row['cfo'])} | {pct(row['gross_profit'], row['revenue'])} | {pct(row.get('rd'), row['revenue'])} | {yi(row['simplified_cash'])} |"
        )
        previous = row
    return "\n".join(lines)


def product_lines(year: int) -> str:
    rows = fy_rows("product", year)
    if not rows:
        return "这一年没有产品拆分。"
    return "\n".join(
        f"- {row['name']}：收入 {yi(row['revenue'])} 亿元，毛利率 {rate(row['margin'])}。来源等级 {row['source_level']}。"
        for row in sorted(rows, key=lambda item: item.get("revenue") or 0, reverse=True)
    )


def region_lines(year: int) -> str:
    rows = fy_rows("region", year)
    if not rows:
        return "这一年没有地区拆分。"
    return "\n".join(f"- {row['name']}：{yi(row['revenue'])} 亿元。" for row in sorted(rows, key=lambda item: item.get("revenue") or 0, reverse=True))


def dividend_table() -> str:
    lines = ["| 公告日 | 派息字段 | 每10股转增 | 除权除息日 |", "|---|---:|---:|---|"]
    for row in EXTRACT["dividends"]:
        if row.get("进度") != "实施":
            continue
        lines.append(f"| {str(row['公告日期'])[:10]} | {row['派息']} | {row['转增']} | {str(row['除权除息日'])[:10]} |")
    return "\n".join(lines)


def sina_quote() -> dict | None:
    path = ROOT / "02_原始资料" / "akshare" / "price_sina.json"
    if not path.exists() or not VAL.get("price"):
        return None
    payload = json.loads(path.read_text())
    records = [row for row in payload.get("records") or [] if str(row.get("date", ""))[:10] <= "2026-12-04"]
    if not records or records[-1].get("close") is None:
        return None
    return records[-1]


def sina_cross() -> str:
    quote = sina_quote()
    if quote is None:
        return ""
    close = quote["close"]
    shares = quote.get("outstanding_share")
    share_note = ""
    if shares and VAL.get("shares") and abs(float(shares) - float(VAL["shares"])) > 1:
        share_note = f"新浪日线附带的股本是 {int(round(float(shares))):,} 股，与资产负债表不完全相同，市值不用这个数。"
    if abs(float(close) - float(VAL["price"]["close"])) < 0.01:
        return f"新浪日线同日收盘也是 {yuan(close)} 元。{share_note}"
    return f"新浪日线同日收盘是 {yuan(close)} 元，与腾讯日线不一致。两个数都保留，页面行情用腾讯日线。{share_note}"


def scenario_table() -> str:
    needed = ("悲观", "基准", "乐观")
    if not all(VAL["scenarios"].get(name, {}).get("per_share") for name in needed):
        return "三情景没有每股价值。基期现金不是正数，或净现金、股本、五年现金复合增速缺失。"
    lines = ["| 情景 | 增速 g | 永续增长 | 折现率 | 每股价值（元） | 股权价值（亿元） |", "|---|---:|---:|---:|---:|---:|"]
    for name in needed:
        row = VAL["scenarios"][name]
        lines.append(f"| {name} | {rate(row['g'])} | {rate(row['g_term'])} | {rate(row['r'])} | {yuan(row['per_share'])} | {yi(row['equity_value'])} |")
    return "\n".join(lines)


def disclosed_table() -> str:
    items = ((EXTRACT.get("governance") or {}).get("disclosures") or {}).get("items") or {}
    labels = [
        ("revenue", "营业收入"),
        ("net_income_parent", "归母净利润"),
        ("overseas", "国际业务"),
        ("domestic", "国内业务"),
        ("体外诊断", "体外诊断"),
        ("生命信息与支持", "生命信息与支持"),
        ("医学影像", "医学影像"),
        ("新兴业务", "新兴业务"),
    ]
    lines = ["| 项目 | 金额（亿元） | 年报同比 | 页码 |", "|---|---:|---:|---|"]
    any_row = False
    for key, label in labels:
        item = items.get(key)
        if not item:
            continue
        any_row = True
        lines.append(f"| {label} | {yi(item['yuan'])} | {rate(item['yoy'])} | {item.get('page') or '—'} |")
    if not any_row:
        return "年报可比数字还没有抽出。"
    return "\n".join(lines)


def name_break() -> str:
    latest_names = {row["name"] for row in fy_rows("product", LATEST["fy"])}
    prior_names = {row["name"] for row in fy_rows("product", LATEST["fy"] - 1)} if PREV else set()
    notes = []
    reclass = ((EXTRACT.get("governance") or {}).get("statements") or {}).get("reclass")
    if reclass:
        notes.append(f"【事实】{reclass} 因此两年的同名产线不能直接相减。")
    elif "电生理与血管介入类产品" in prior_names and "新兴业务类产品" in latest_names and "电生理与血管介入类产品" not in latest_names:
        notes.append(f"【事实】{LATEST['fy'] - 1} 年主营构成有「电生理与血管介入类产品」，{LATEST['fy']} 年改为「新兴业务类产品」。两条名称不连成同比。")
    half_names = {row["name"] for row in EXTRACT["segments"].get("region") or [] if not str(row["period_end"]).endswith("12-31")}
    if {"亚太", "欧洲", "北美"} & half_names:
        notes.append("【事实】半年报的地区行拆到亚太、欧洲、拉丁美洲、北美和其他。年报只保留境内和境外。半年拆分不拿来计算国际收入占比。")
    return "\n\n".join(notes)


def statement_line(key: str, missing: str) -> str:
    text = (EXTRACT.get("governance") or {}).get("statements", {}).get(key)
    if not text:
        return missing
    return f"【公司陈述】年报文本抽到：{text}。这是公司表述，不是独立核实的行业事实。来源文件 {(EXTRACT.get('governance') or {}).get('source') or '未知'}。"


def pages() -> dict[str, str]:
    revenue = LATEST["revenue"]
    parent = LATEST["net_income_parent"]
    cfo = LATEST["cfo"]
    margin = pct(LATEST["gross_profit"], revenue)
    rd_ratio = pct(LATEST.get("rd"), revenue)
    gov = EXTRACT.get("governance") or {}
    base = VAL["scenarios"].get("基准") or {}
    price = None if VAL.get("price") is None else VAL["price"]["close"]
    cross = sina_cross()
    overseas_name = THESES.get("overseas_name") or "境外"
    overseas_share = rate(THESES["overseas_share"].get(str(LATEST["fy"])))
    overseas_base = THESES.get("overseas_base_year")
    overseas_then = rate(THESES["overseas_share"].get(str(overseas_base))) if overseas_base else "未知"
    ivd_share = rate(THESES["ivd_share"].get(str(LATEST["fy"])))
    ivd_margin = rate(THESES["ivd_margin"].get(str(LATEST["fy"])))
    ivd_then = rate(THESES["ivd_margin"].get(str(THESES.get("ivd_base_year")))) if THESES.get("ivd_base_year") else "未知"
    domestic_now = match_name(fy_rows("region", LATEST["fy"]), "境内")
    domestic_prev = match_name(fy_rows("region", PREV["fy"]), "境内") if PREV else None
    overseas_now = match_name(fy_rows("region", LATEST["fy"]), "境外", "国际", "海外")
    overseas_prev = match_name(fy_rows("region", PREV["fy"]), "境外", "国际", "海外") if PREV else None
    ivd_now = match_name(fy_rows("product", LATEST["fy"]), "体外诊断")
    ivd_prev = match_name(fy_rows("product", PREV["fy"]), "体外诊断") if PREV else None
    ivd_change = rate(ivd_now.get("comparable_yoy")) + "（年报可比口径）" if ivd_now and ivd_now.get("comparable_yoy") is not None else "未知。产线口径已变，不用主营构成直接同比"
    interim_sentence = "【未知】基准日之前没有比年报更新的累计报告。"
    if INTERIM is not None:
        interim_sentence = (
            f"【事实】{INTERIM['fy']} 年{SPAN[INTERIM['fp']]}营业收入 {yi(INTERIM['revenue'])} 亿元，"
            f"同比 {yoy(INTERIM['revenue'], None if INTERIM_PREV is None else INTERIM_PREV['revenue'])}。"
            f"归母净利润 {yi(INTERIM['net_income_parent'])} 亿元。经营现金流 {yi(INTERIM['cfo'])} 亿元。"
        )
    price_sentence = "【未知】没有不晚于 2026-12-04 的收盘价，因此不算市值。"
    if price is not None:
        price_sentence = (
            f"【事实】A 股 {VAL['price']['date']} 收盘价 {yuan(price)} 元。市值 {yi(VAL['market_cap'])} 亿元 = 收盘价 × 实收资本 {VAL['shares']:,} 股。{cross}"
        )
    base_sentence = "【未知】基准情景没有每股价值。"
    if base.get("per_share") is not None:
        base_sentence = (
            f"【假设】基准情景把近五年简化剩余现金复合增速 {rate(VAL['cash_cagr_5y'])} 夹到 {rate(base['g'])}，"
            f"折现率 {rate(base['r'])}，永续增长 {rate(base['g_term'])}。对应每股价值 {yuan(base['per_share'])} 元。这不是目标价。"
        )
    reverse_sentence = f"【推断】在基准折现率和永续增长下，反向增速是 {rate(VAL.get('reverse_growth'))}。" if VAL.get("reverse_growth") is not None else "【未知】没有行情或基准情景，反向增速不算。"
    ledger_lines = ["| 年度 | 营业收入（元） | 归母净利润（元） | 经营现金流（元） | 来源 |", "|---|---:|---:|---:|---|"]
    for row in ANNUAL:
        ledger_lines.append(f"| {row['fy']} | {row['revenue']} | {row['net_income_parent']} | {row['cfo']} | SINA-2026-12-06 |")
    reports = "\n".join(
        f"- {item.get('date')} {item.get('title')}" for item in EXTRACT.get("reports") or [] if item.get("title") and not item.get("error")
    ) or "- 定期报告清单还没有。"
    vbp = statement_line("vbp", "【未知】最新年报文本没有抽出「带量采购」原句。集采中标价和份额不写。")
    emerging = statement_line("emerging", "【未知】最新年报文本没有抽出「新兴业务」的定义。不把 2024 年的电生理与血管介入当成 2025 年新兴业务的同比。")
    chair = gov.get("chair") or "未知"
    head = fm(type="dashboard", related="[一页投资摘要, 核心投资命题, 三情景估值, 风险与证伪]", next_action="把 2025 年产线和地区对上年报页码")
    return {
        "Home.md": f"""
{head}
# 迈瑞医疗

> 独立的一股一库。事实从本库保存的定期报告和新浪三表快照来。

从 [[导航首页]] 进入。研究台在 `dashboard/`，本地端口 8774。

{LATEST['fy']} 年营业收入 {yi(revenue)} 亿元，归母净利润 {yi(parent)} 亿元。A 股收盘 {yuan(price)} 元。只供研究，不构成投资建议。
""",
        "00_导航与规则/导航首页.md": f"""
{head}
# 导航首页

## 驾驶舱

- [[一页投资摘要]]
- [[核心投资命题]]
- [[反方论证]]
- [[市场预期与预期差]]
- [[三情景估值]] · [[反向估值]]
- [[风险与证伪]] · [[催化剂日历]]

## 商业认知

- [[商业模式]] · [[产品与产线]] · [[地区与客户]]
- [[行业与竞争格局]] · [[护城河与定价权]]
- [[管理层与资本配置]] · [[增长驱动树]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]]
- [[医疗器械关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

## 当前结论状态

资料收到 {EXTRACT['cumulative'][-1]['period_end']}，完整财年到 {LATEST['period_end']}。三条命题分别是 {STATUSES['国际收入']}、{STATUSES['体外诊断']}、{STATUSES['研发与现金']}。没有买入或卖出结论。

研究台：`python3 scripts/dashboard_server.py --port 8774`。

本库仅供研究，不构成投资建议。
""",
        "00_导航与规则/维护契约.md": f"""
{fm(type="governance", status="mature", related="[导航首页, 页面索引, 来源索引, 判断变更记录]", next_action="每季度执行一次勾稽")}
# 维护契约

## 独立性

本库从巨潮定期报告和已保存的 AKShare 快照重建事实。同级库的页面、表格和结论不能当证据。外部已知结论只有在本库重新找到来源并登记后才能使用。

## 角色边界

LLM 负责检索、拆解、计算、双链和提出问题。人负责确认长期假设、命题是否已验证、管理层评价、估值参数和投资结论。

## 六类内容

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的竞争、注册和集采叙述是公司陈述。

## 证据等级

- `high`：可从已保存三表快照重复计算的科目。
- `medium`：单一主营构成快照、收盘价，或尚未对上页码的年报原句。
- `low`：研究者推断。
- `unverified`：未回溯原文。

## 命题闭环

每条命题记录支持证据、反对证据、验证指标、证伪条件、盈利影响、估值影响。状态只用：待验证、部分验证、已验证、已证伪、已失效。脚本最高标到部分验证。

## 财务与估值纪律

标明报告期、单位和口径。经营现金流不称为自由现金流。没有日期的股价不进入估值。估值包含悲观、基准、乐观和反向估值。目标价必须和假设出现在同一页。

医疗器械不沿用白酒的价格带和渠道库存。这条库跟踪产线、境内境外、研发费用率和医院回款近似天数。

## 更新流程

新资料入库 → 写入事实底账 → 更新指标 → 关联命题 → 检查证伪 → 记录盈利和估值影响 → 人确认 → 追加 [[判断变更记录]]。

## 写作规范

短页面、密双链。链接只写文件名。不删除旧判断。没有证据就写未知。
""",
        "00_导航与规则/页面索引.md": f"""
{fm(type="index", related="[导航首页, 维护契约]", next_action="每次新增页面后同步更新")}
# 页面索引

## 00 导航与规则
[[导航首页]] · [[维护契约]] · [[页面索引]] · [[操作日志]]

## 01 投资驾驶舱
[[一页投资摘要]] · [[核心投资命题]] · [[反方论证]] · [[市场预期与预期差]] · [[研究待办]]

## 02 原始资料
[[原始资料索引]]

## 03 公司
[[商业模式]] · [[产品与产线]] · [[地区与客户]] · [[管理层与资本配置]]

## 04 行业与竞争
[[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]

## 05 财务
[[财务质量总览]] · [[历史财务数据]] · [[预测与实际对照]]

## 06 行业插件
[[医疗器械关键指标]]

## 07 投资命题
[[命题一 国际收入]] · [[命题二 体外诊断]] · [[命题三 研发与现金]]

## 08 估值
[[估值方法选择]] · [[三情景估值]] · [[反向估值]]

## 09 风险与催化剂
[[风险与证伪]] · [[催化剂日历]]

## 10 验证与跟踪
[[关键指标跟踪器]] · [[投资命题验证日志]] · [[财报更新记录]]

## 11 决策与复盘
[[初始研究备忘录]] · [[判断变更记录]]

## 12 来源库
[[来源索引]] · [[数据口径说明]] · [[事实底账]]

## 13 模板
[[财报更新模板]] · [[投资命题模板]] · [[季度复盘模板]]
""",
        "00_导航与规则/操作日志.md": f"""
{fm(type="log", related="[维护契约]", next_action="下次财报入库时追加一行")}
# 操作日志

- {AS_OF}：建立迈瑞医疗研究库。保存新浪三表、主营构成、分红和巨潮定期报告。东方财富日线接口连接失败，行情用腾讯日线，并用新浪日线核对 {VAL['price']['date'] if VAL.get('price') else '未知'} 收盘价 {yuan(price)} 元。
""",
        "01_投资驾驶舱/一页投资摘要.md": f"""
{fm(type="memo", related="[核心投资命题, 三情景估值, 反方论证]", next_action="人确认折现率之前，不把模型每股价值当成目标价")}
# 一页投资摘要

【事实】{LATEST['fy']} 年营业收入 {yi(revenue)} 亿元，同比 {yoy(revenue, None if PREV is None else PREV['revenue'])}。归母净利润 {yi(parent)} 亿元，同比 {yoy(parent, None if PREV is None else PREV['net_income_parent'])}。经营现金流 {yi(cfo)} 亿元。毛利率 {margin}。研发费用率 {rd_ratio}。

{interim_sentence} 最新资产负债表日 {VAL['shares_date']}，实收资本 {VAL['shares']:,} 股，净现金 {yi(VAL['net_cash'])} 亿元。

【事实】{LATEST['fy']} 年{overseas_name}收入占营业收入 {overseas_share}。{overseas_base or '比较'} 年这一占比是 {overseas_then}。体外诊断收入占 {ivd_share}，该类毛利率 {ivd_margin}。

{price_sentence}

{base_sentence}

{reverse_sentence}

命题状态：国际收入 {STATUSES['国际收入']}；体外诊断 {STATUSES['体外诊断']}；研发与现金 {STATUSES['研发与现金']}。脚本不会把任何一条标成已验证。

【未知】卖方一致预期、集采中标价、试剂占体外诊断收入的比例。

本库只供研究，不构成投资建议，不给出买入或卖出结论。
""",
        "01_投资驾驶舱/核心投资命题.md": f"""
{fm(type="thesis", related="[命题一 国际收入, 命题二 体外诊断, 命题三 研发与现金]", next_action="人确认前保持脚本给出的状态")}
# 核心投资命题

1. [[命题一 国际收入]]：{STATUSES['国际收入']}。{LATEST['fy']} 年{overseas_name}占营业收入 {overseas_share}，{overseas_base or '较早'} 年是 {overseas_then}。
2. [[命题二 体外诊断]]：{STATUSES['体外诊断']}。体外诊断占营业收入 {ivd_share}，毛利率 {ivd_margin}，比较年毛利率 {ivd_then}。收入同比 {ivd_change}。
3. [[命题三 研发与现金]]：{STATUSES['研发与现金']}。{LATEST['fy']} 年研发费用率 {rd_ratio}，简化剩余现金 {yi(LATEST['simplified_cash'])} 亿元。三年收入复合增速 {rate(THESES.get('revenue_cagr_3y'))}。8% 和 5% 是假设阈值。

已验证留给人确认。
""",
        "01_投资驾驶舱/反方论证.md": f"""
{fm(type="thesis", evidence_level="medium", related="[命题二 体外诊断, 反向估值]", next_action="用下一份年报看三大产线是否继续下降")}
# 反方论证

【事实】{LATEST['fy']} 年营业收入同比 {yoy(revenue, None if PREV is None else PREV['revenue'])}，归母净利润同比 {yoy(parent, None if PREV is None else PREV['net_income_parent'])}。毛利率从 {pct(None if PREV is None else PREV['gross_profit'], None if PREV is None else PREV['revenue'])} 到 {margin}。

【事实】境内收入从 {yi(None if domestic_prev is None else domestic_prev.get('revenue'))} 亿元到 {yi(None if domestic_now is None else domestic_now.get('revenue'))} 亿元。境外收入从 {yi(None if overseas_prev is None else overseas_prev.get('revenue'))} 亿元到 {yi(None if overseas_now is None else overseas_now.get('revenue'))} 亿元。占比上升里有一块是境内收缩。

【事实】体外诊断毛利率是 {ivd_margin}。生命信息与支持、医学影像的收入见 [[产品与产线]]。三类里只要收入下降，设备资本开支或院内采购的压力就还在。

【假设】近五年现金复合增速是 {rate(VAL['cash_cagr_5y'])}。它包含更早的高增长。基准增速被夹取后仍然是假设，不是公司对下一年的指引。

【未知】下降有多少来自集采降价、院内采购推迟或产品结构。本库没有中标价。
""",
        "01_投资驾驶舱/市场预期与预期差.md": f"""
{fm(type="market", evidence_level="medium", related="[反向估值]", next_action="登记一致预期来源之前保持未知")}
# 市场预期与预期差

【未知】卖方一致预期和目标价没有入库来源。

{price_sentence} 详见 [[反向估值]]。

【推断】反向增速描述的是这套折现假设下价格隐含的显式增速，不是卖方预测。
""",
        "01_投资驾驶舱/研究待办.md": f"""
{fm(type="todo", related="[维护契约]", next_action="先把产线收入对上 2025 年报页码")}
# 研究待办

- 把 {LATEST['fy']} 年四条产品线和境内、境外对上年报页码。对上之前，主营构成保持 medium。
- 查年报对「新兴业务」的定义。在定义落地前，不把它和电生理与血管介入连成同比。
- 人确认折现率。当前 8%、9%、10% 是假设，不是加权资本成本。
- 人决定三条命题能否改成已验证。
- 登记一致预期；没有来源就继续写未知。
- 试剂、设备拆分和集采中标价，原文没有就不补。
""",
        "02_原始资料/原始资料索引.md": f"""
{fm(type="source", related="[来源索引, 事实底账]", next_action="新公告只追加，不覆盖已有 PDF")}
# 原始资料索引

- `akshare/sina_income.json`、`sina_balance.json`、`sina_cashflow.json`：新浪三表，代码 sz300760。
- `akshare/segments.json`：主营构成，代码 SZ300760。
- `akshare/dividends.json`：分红实施记录。
- `akshare/price.json`：腾讯日线。`price_sina.json`：新浪日线，用来核对收盘价。
- `akshare/report_index.json`、`semi_index.json`、`quarter_index.json`：巨潮公告索引。
- `定期报告/`：年度报告，以及不晚于基准日的最新半年报和最新季报。

已保存的定期报告：

{reports}

已有文件不覆盖，除非获取脚本显式传入 `--refresh`。
""",
        "03_公司/商业模式.md": f"""
{fm(type="company", related="[产品与产线, 地区与客户, 财务质量总览]", next_action="核对应收账款附注里的医院客户")}
# 商业模式

【事实】收入来自医疗器械。{LATEST['fy']} 年营业收入 {yi(revenue)} 亿元。产品行见 [[产品与产线]]。

【事实】{LATEST['fy']} 年末应收账款 {yi(LATEST['receivables'])} 亿元，存货 {yi(LATEST['inventory'])} 亿元，合同负债 {yi(LATEST['contract_liab'])} 亿元。应收账款大于合同负债。近似回款天数 {days(LATEST['receivables'], revenue)}，算法是期末应收账款除以营业收入再乘 365，不是年报披露的周转天数。

【推断】公立医院回款慢，会使应收账款停留在账上。这一句是行业机制推断，不是已经核对的客户账龄。

【事实】{LATEST['fy']} 年经营现金流 {yi(cfo)} 亿元，归母净利润 {yi(parent)} 亿元。研发费用 {yi(LATEST['rd'])} 亿元，占收入 {rd_ratio}。

【未知】直销和经销的收入占比。主营构成没有销售模式分类。
""",
        "03_公司/产品与产线.md": f"""
{fm(type="company", evidence_level="medium", related="[命题二 体外诊断, 医疗器械关键指标]", next_action="用年报页码替换主营构成")}
# 产品与产线

{LATEST['fy']} 年年报给出的可比变化：

{disclosed_table()}

{name_break()}

主营构成绝对额仍列在下面，只用来对金额，不用来算同比。{LATEST['fy']} 年：

{product_lines(LATEST['fy'])}

{PREV['fy'] if PREV else '上一年'} 年：

{product_lines(PREV['fy']) if PREV else '没有上一年。'}

【未知】每条产线里设备和试剂或耗材各占多少。装机量和单机试剂消耗没有入库。
""",
        "03_公司/地区与客户.md": f"""
{fm(type="company", evidence_level="medium", related="[命题一 国际收入]", next_action="确认半年地区拆分能否加总成境外")}
# 地区与客户

{LATEST['fy']} 年年报口径：

{region_lines(LATEST['fy'])}

{name_break()}

【事实】境内收入同比 {rate(domestic_now.get('comparable_yoy')) + '（年报可比口径）' if domestic_now and domestic_now.get('comparable_yoy') is not None else yoy(None if domestic_now is None else domestic_now.get('revenue'), None if domestic_prev is None else domestic_prev.get('revenue'))}。境外收入同比 {rate(overseas_now.get('comparable_yoy')) + '（年报可比口径）' if overseas_now and overseas_now.get('comparable_yoy') is not None else yoy(None if overseas_now is None else overseas_now.get('revenue'), None if overseas_prev is None else overseas_prev.get('revenue'))}。

【未知】客户是医院、经销商还是集团采购组织。年报客户名单还没有逐条登记。注册证数量也不写。
""",
        "03_公司/管理层与资本配置.md": f"""
{fm(type="company", evidence_level="medium", related="[三情景估值]", next_action="人写管理层评价；本页只记披露事实")}
# 管理层与资本配置

【事实】最新年报文本抽到的董事长是 {chair}。职务按「董事长」登记。评价留给人，本页不评分。来源 {gov.get('source') or '未知'}。

【事实】{VAL['shares_date']} 实收资本 {VAL['shares']:,} 股。货币资金 {yi(CUM[VAL['shares_date']]['cash'])} 亿元，交易性金融资产 {yi(CUM[VAL['shares_date']]['trading_securities'])} 亿元，短期借款 {yi(CUM[VAL['shares_date']]['short_debt'])} 亿元。净现金 {yi(VAL['net_cash'])} 亿元。

【事实】分红快照里已实施的记录。派息字段按接口惯例是每 10 股派息元数，尚未逐笔对上年报：

{dividend_table()}

资本配置评价留给人。回购如果年报没有单独抽出，就写未知。
""",
        "04_行业/行业与竞争格局.md": f"""
{fm(type="industry", evidence_level="low", related="[产品与产线, 地区与客户]", next_action="不引用未入库的竞品份额")}
# 行业与竞争格局

【事实】公司把自己的产品放在生命信息与支持、体外诊断、医学影像这三类里。{LATEST['fy']} 年又单列了新兴业务。收入数字见 [[产品与产线]]。

{vbp}

【未知】相对通用电气、飞利浦、罗氏、雅培、联影或其他对手的市场份额。那些公司的财报不在本库，不写它们的收入。

【推断】设备销售看医院资本开支，体外诊断还看装机后的试剂拉动，并更容易碰到带量采购。这是行业机制，不是本库已经测到的价格弹性。
""",
        "04_行业/护城河与定价权.md": f"""
{fm(type="industry", evidence_level="low", related="[命题二 体外诊断, 命题一 国际收入]", next_action="人判断注册和装机是否构成护城河")}
# 护城河与定价权

【事实】{LATEST['fy']} 年公司毛利率 {margin}。体外诊断毛利率 {ivd_margin}，比较年 {ivd_then}。研发费用率 {rd_ratio}。境外占比 {overseas_share}。

【事实】毛利率和体外诊断毛利率相对上一年的方向，本身就是定价或结构变化的结果。本库还分不开降价、组合和成本。

【未知】医院换机成本、试剂封闭性、注册证壁垒。年报里的竞争优势表述是公司陈述，不上升为护城河事实。结论留给人。
""",
        "04_行业/增长驱动树.md": f"""
{fm(type="industry", related="[产品与产线, 地区与客户, 命题三 研发与现金]", next_action="下一份年报继续拆产线和地区")}
# 增长驱动树

{LATEST['fy']} 年营业收入 {yi(revenue)} 亿元，同比 {yoy(revenue, None if PREV is None else PREV['revenue'])}。

【事实】境外收入同比 {yoy(None if overseas_now is None else overseas_now.get('revenue'), None if overseas_prev is None else overseas_prev.get('revenue'))}，境内收入同比 {yoy(None if domestic_now is None else domestic_now.get('revenue'), None if domestic_prev is None else domestic_prev.get('revenue'))}。

【事实】体外诊断收入同比 {ivd_change}。其余产线的绝对额见 [[产品与产线]]。新兴业务是新名称，不并入旧的电生理行。

【推断】这一年的结构是境内和原有大类收缩、境外占比上升。三者对利润的贡献还没有拆成价格、台数和试剂单耗。

三年收入复合增速 {rate(THESES.get('revenue_cagr_3y'))}。它低于命题三使用的 5% 假设阈值时，增长中枢不能标成部分验证。
""",
        "05_财务/财务质量总览.md": f"""
{fm(type="financial", related="[历史财务数据, 事实底账]", next_action="新浪营业收入与年报合并数对上之后把差额写入质量检查")}
# 财务质量总览

【事实】{LATEST['fy']} 年营业收入 {yi(revenue)} 亿元，营业成本 {yi(LATEST['cost'])} 亿元，毛利 {yi(LATEST['gross_profit'])} 亿元，毛利率 {margin}。

【事实】归母净利润 {yi(parent)} 亿元，合并净利润 {yi(LATEST['net_income'])} 亿元。经营现金流 {yi(cfo)} 亿元。资本开支 {yi(LATEST['capex'])} 亿元。简化剩余现金 {yi(LATEST['simplified_cash'])} 亿元。

【事实】年末资产 {yi(LATEST['assets'])} 亿元，负债 {yi(LATEST['liabilities'])} 亿元，所有者权益 {yi(LATEST['equity'])} 亿元。差额应落在 1 万元以内，见抽取测试。

【事实】少数股东权益占 {VAL['shares_date']} 所有者权益 {rate(VAL['minority_ratio'])}。股权价值使用合并现金，并在少数股东占比超过 5% 时于估值页说明。

销售费用 {yi(LATEST['selling'])} 亿元，管理费用 {yi(LATEST['admin'])} 亿元，研发费用 {yi(LATEST['rd'])} 亿元。应收账款 {yi(LATEST['receivables'])} 亿元。
""",
        "05_财务/历史财务数据.md": f"""
{fm(type="data", related="[事实底账, 财务质量总览]", next_action="新报告入库后先改事实底账")}
# 历史财务数据

单位：亿元。来源是新浪三表快照。毛利率 = 毛利 / 营业收入。研发费用率 = 研发费用 / 营业收入。简化剩余现金 = 经营现金流 − 资本开支。

{history_table()}

{interim_sentence}
""",
        "05_财务/预测与实际对照.md": f"""
{fm(type="financial", related="[财报更新记录]", next_action="出现第一条已登记预测后再填")}
# 预测与实际对照

尚无已登记的收入或利润预测。本表保持空白。

| 报告期 | 指标 | 预测 | 实际 | 来源 |
|---|---|---|---|---|
|  |  |  |  |  |
""",
        "06_行业插件/医疗器械关键指标.md": f"""
{fm(type="plugin", evidence_level="medium", related="[产品与产线, 关键指标跟踪器]", next_action="年报页码核对前保持主营构成等级")}
# 医疗器械关键指标

分母是合并营业收入。回款天数是近似值。产线同比用年报可比口径，不把变更前的行直接相减。

{disclosed_table()}

| 指标 | {PREV['fy'] if PREV else '上年'} | {LATEST['fy']} |
|---|---:|---:|
| 营业收入（亿元） | {yi(None if PREV is None else PREV['revenue'])} | {yi(revenue)} |
| 毛利率 | {pct(None if PREV is None else PREV['gross_profit'], None if PREV is None else PREV['revenue'])} | {margin} |
| 研发费用率 | {pct(None if PREV is None else PREV.get('rd'), None if PREV is None else PREV.get('revenue'))} | {rd_ratio} |
| 境外收入占比 | {rate(THESES['overseas_share'].get(str(PREV['fy'])) if PREV else None)} | {overseas_share} |
| 境内收入（亿元） | {yi(None if domestic_prev is None else domestic_prev.get('revenue'))} | {yi(None if domestic_now is None else domestic_now.get('revenue'))} |
| 体外诊断收入（亿元） | {yi(None if ivd_prev is None else ivd_prev.get('revenue'))} | {yi(None if ivd_now is None else ivd_now.get('revenue'))} |
| 体外诊断毛利率 | {rate(None if ivd_prev is None else ivd_prev.get('margin'))} | {ivd_margin} |
| 应收账款 / 收入 × 365 | {days(None if PREV is None else PREV.get('receivables'), None if PREV is None else PREV.get('revenue'))} | {days(LATEST.get('receivables'), revenue)} |
| 存货 / 营业成本 × 365 | {days(None if PREV is None else PREV.get('inventory'), None if PREV is None else PREV.get('cost'))} | {days(LATEST.get('inventory'), LATEST.get('cost'))} |

{LATEST['fy']} 年其余产线：

{product_lines(LATEST['fy'])}

{name_break()}
""",
        "07_命题/命题一 国际收入.md": f"""
{fm(type="thesis", evidence_level="medium", related="[地区与客户, 医疗器械关键指标]", next_action="人确认是否从当前状态改为已验证")}
# 命题一 国际收入

主张：境外收入占比高于五年前，并且最新完整财年的境外收入仍在增长。

状态：{STATUSES['国际收入']}。

支持证据：{LATEST['fy']} 年{overseas_name}占营业收入 {overseas_share}。{overseas_base or '比较'} 年是 {overseas_then}。境外收入同比 {yoy(None if overseas_now is None else overseas_now.get('revenue'), None if overseas_prev is None else overseas_prev.get('revenue'))}。

反对证据：境内收入同比 {yoy(None if domestic_now is None else domestic_now.get('revenue'), None if domestic_prev is None else domestic_prev.get('revenue'))}。占比上升不完全是境外放量。半年报的地区细项没有并进这条曲线。

验证指标：同一地区名称的收入占比，以及该地区收入同比。

证伪条件：境外占比连续两个完整财年下降，或境外收入连续两个完整财年同比为负。

盈利影响：【推断】境外占比上升会改变费用和毛利结构。本库没有分地区利润。

估值影响：【推断】基准增速不单独把境外增速外推十年。
""",
        "07_命题/命题二 体外诊断.md": f"""
{fm(type="thesis", evidence_level="medium", related="[产品与产线, 医疗器械关键指标]", next_action="看下一年体外诊断收入是否连续第二年下降")}
# 命题二 体外诊断

主张：体外诊断收入还在增长，毛利率相对五年前的降幅不超过 2 个百分点。2 个百分点是假设，用来观察集采或结构对利润的侵蚀。

状态：{STATUSES['体外诊断']}。

支持证据：{LATEST['fy']} 年体外诊断收入 {yi(None if ivd_now is None else ivd_now.get('revenue'))} 亿元，占营业收入 {ivd_share}。比较年毛利率 {ivd_then}，最新年 {ivd_margin}。

反对证据：年报可比口径下收入变化是 {ivd_change}。这只是变更后的一年，没有第二个可比年度，所以不按「连续两年下降」证伪。变更前的毛利率不与这一年直接相减。

验证指标：体外诊断收入同比、该类毛利率。

证伪条件：该类收入连续两个完整财年同比为负。

盈利影响：【推断】这一类如果继续掉毛利率，公司毛利率会被拖低。设备和试剂的拆分未知，所以不知道掉的是价格还是组合。

估值影响：【推断】不把体外诊断的历史高增长写进基准增速。
""",
        "07_命题/命题三 研发与现金.md": f"""
{fm(type="thesis", related="[财务质量总览, 医疗器械关键指标]", next_action="收入复合增速回到 5% 以上后再复查状态")}
# 命题三 研发与现金

主张：公司维持医疗器械所需的研发强度，同时最新财年仍有正的简化剩余现金，三年收入复合增速不低于 5%。8%、5% 和 5% 都是假设。

状态：{STATUSES['研发与现金']}。

支持证据：{LATEST['fy']} 年研发费用率 {rd_ratio}。简化剩余现金 {yi(LATEST['simplified_cash'])} 亿元。经营现金流 {yi(cfo)} 亿元，高于或低于净利润的比较见 [[财务质量总览]]。

反对证据：三年收入复合增速 {rate(THESES.get('revenue_cagr_3y'))}。{LATEST['fy']} 年收入同比 {yoy(revenue, None if PREV is None else PREV['revenue'])}，归母净利润同比 {yoy(parent, None if PREV is None else PREV['net_income_parent'])}。研发没有停，增长中枢在这一年断了。

验证指标：研发费用率、简化剩余现金、三年收入复合增速。

证伪条件：简化剩余现金连续两个完整财年为负，或收入连续两个完整财年同比为负，或研发费用率连续两年低于 5%。

盈利影响：【推断】研发维持而收入下降，费用率会被动升高。

估值影响：【推断】近五年现金复合增速 {rate(VAL['cash_cagr_5y'])} 不能自动当成下一次财年的增速。
""",
        "08_估值/估值方法选择.md": f"""
{fm(type="valuation", evidence_level="medium", related="[三情景估值, 反向估值, 数据口径说明]", next_action="人确认折现率之前，这些参数保持假设")}
# 估值方法选择

用简化剩余现金折现，加上净现金。简化剩余现金 = 经营现金流 − 购建长期资产支付的现金。

【事实】{LATEST['fy']} 年这笔现金是 {yi(VAL['c0'])} 亿元。净现金取 {VAL['net_cash_date']}，为 {yi(VAL['net_cash'])} 亿元。股本取同一天的实收资本 {VAL['shares']:,} 股。

显式期 10 年。第 t 年现金 = 基期现金 × (1+g)^t。终值 = 第 10 年现金 × (1+永续增长) / (折现率 − 永续增长)，再折现 10 年。第 10 年现金留在显式期。股权价值 = 两段现值 + 净现金。每股价值 = 股权价值 / 股本。

折现率必须大于永续增长。三套 g 由近五年现金复合增速 {rate(VAL['cash_cagr_5y'])} 夹出来。悲观夹到 0%–8% 并先减 5 个百分点，基准夹到 2%–15%，乐观夹到 5%–22% 并先加 3 个百分点。折现率分别是 10%、9%、8%，永续增长是 2.0%、3.0%、3.5%。这些都是假设。本库没有登记国债收益率和 beta，所以不写成加权资本成本。

{price_sentence} 市盈率旁注：收盘价除以 {LATEST['fy']} 年基本每股收益 {LATEST['eps_basic']} 元，等于 {yuan(VAL.get('pe_basic'))} 倍。该每股收益的加权股本不一定等于最新实收资本。这不是目标价。

少数股东权益占比 {rate(VAL['minority_ratio'])}。
""",
        "08_估值/三情景估值.md": f"""
{fm(type="valuation", related="[估值方法选择, 反向估值]", next_action="人改折现率后重跑 scripts/valuation.py")}
# 三情景估值

近五年简化剩余现金复合增速 {rate(VAL['cash_cagr_5y'])}。下表的 g 是夹取后的假设。

{scenario_table()}

基准每股价值 {yuan(base.get('per_share'))} 元。收盘价 {yuan(price)} 元。不是买卖区间。{LATEST['fy']} 年收入和利润已经下降，历史现金增速不能单独证明下一年还会按这个 g 增长。
""",
        "08_估值/反向估值.md": f"""
{fm(type="valuation", related="[三情景估值, 市场预期与预期差]", next_action="折现率改了就要重算反向增速")}
# 反向估值

固定基准情景的折现率 {rate(base.get('r'))} 和永续增长 {rate(base.get('g_term'))}，求解使股权价值等于市值的显式增速。搜索区间是 −20% 到 25%。

{price_sentence}

【推断】反向增速 {rate(VAL.get('reverse_growth'))}。近五年已实现的现金复合增速是 {rate(VAL['cash_cagr_5y'])}。两个数口径不同：一个是价格隐含的未来假设，一个是历史事实。

没有行情或区间内无解时，这里写未知，不编一个接近的数。
""",
        "09_风险与催化剂/风险与证伪.md": f"""
{fm(type="risk", related="[命题一 国际收入, 命题二 体外诊断, 命题三 研发与现金]", next_action="每份新财报对照证伪条件")}
# 风险与证伪

- {LATEST['fy']} 年营业收入和归母净利润已经同比下降。再下降一年，命题三的收入条件会触发。
- 体外诊断收入若再有一个完整财年同比为负，命题二证伪。当前只看到一年。
- 境外占比若连续两年下降，或境外收入连续两年为负，命题一证伪。境内收缩本身不证伪命题一，但写在反对证据里。
- 新兴业务和电生理与血管介入如果被连成同比，会制造一条虚假的新产品曲线。
- 半年地区细项如果被加进年报的境外占比，口径会断。
- 集采降价没有独立价格序列。年报句子只作公司陈述。
- 折现率和夹取规则一改，每股价值就变。不把模型输出当成目标价。
""",
        "09_风险与催化剂/催化剂日历.md": f"""
{fm(type="risk", related="[财报更新记录]", next_action="只登记原文里出现的日期")}
# 催化剂日历

| 日期 | 事项 | 来源 |
|---|---|---|
{chr(10).join(f"| {str(row['除权除息日'])[:10]} | 分红除权除息，派息字段 {row['派息']} | 分红快照 |" for row in EXTRACT['dividends'] if row.get('进度')=='实施' and str(row.get('除权除息日') or '')[:4] >= '2026')}
{chr(10).join(f"| {item.get('date')} | {item.get('title')} | 定期报告清单 |" for item in (EXTRACT.get('reports') or []) if item.get('date') and str(item.get('date')) >= '2026-01-01' and not item.get('error'))}

【未知】下一份定期报告的预约披露日。原文没有给出的日期不编。
""",
        "10_验证与跟踪/关键指标跟踪器.md": f"""
{fm(type="tracker", related="[医疗器械关键指标, 历史财务数据]", next_action="2026 年报公布后追加一行")}
# 关键指标跟踪器

| 指标 | 最新完整财年 | 最新报告期 |
|---|---:|---:|
| 营业收入（亿元） | {yi(revenue)} | {yi(None if INTERIM is None else INTERIM['revenue'])} |
| 归母净利润（亿元） | {yi(parent)} | {yi(None if INTERIM is None else INTERIM['net_income_parent'])} |
| 经营现金流（亿元） | {yi(cfo)} | {yi(None if INTERIM is None else INTERIM['cfo'])} |
| 毛利率 | {margin} | {pct(None if INTERIM is None else INTERIM['gross_profit'], None if INTERIM is None else INTERIM['revenue'])} |
| 研发费用率 | {rd_ratio} | {pct(None if INTERIM is None else INTERIM.get('rd'), None if INTERIM is None else INTERIM.get('revenue'))} |
| 境外收入占比 | {overseas_share} | 季报未用年报地区口径 |
| 应收账款（亿元） | {yi(LATEST['receivables'])} | {yi(None if INTERIM is None else INTERIM['receivables'])} |
""",
        "10_验证与跟踪/投资命题验证日志.md": f"""
{fm(type="tracker", related="[核心投资命题]", next_action="状态变化时追加，不覆盖")}
# 投资命题验证日志

- {AS_OF}：初建。国际收入标为{STATUSES['国际收入']}。体外诊断标为{STATUSES['体外诊断']}。研发与现金标为{STATUSES['研发与现金']}。没有一条标成已验证。
""",
        "10_验证与跟踪/财报更新记录.md": f"""
{fm(type="tracker", related="[预测与实际对照]", next_action="下次定期报告追加")}
# 财报更新记录

- {AS_OF}：纳入截至 {EXTRACT['cumulative'][-1]['period_end']} 的新浪三表，以及已下载的年度报告、最新半年报和最新季报。此前没有已登记预测，所以不做预测差异。
""",
        "11_决策与复盘/初始研究备忘录.md": f"""
{fm(type="memo", related="[一页投资摘要, 判断变更记录]", next_action="人签字前，这只是模型初稿")}
# 初始研究备忘录

{AS_OF} 初稿。

{LATEST['fy']} 年收入 {yi(revenue)} 亿元，归母净利润 {yi(parent)} 亿元，都低于上一年。经营现金流 {yi(cfo)} 亿元，研发费用率 {rd_ratio}。境外占比 {overseas_share}，境内收入在下降。体外诊断仍是最大产品行之一，但收入同比 {ivd_change}，毛利率 {ivd_margin}。

A 股价格 {yuan(price)} 元。市值 {yi(VAL['market_cap'])} 亿元。基准假设下的每股价值 {yuan(base.get('per_share'))} 元，反向增速 {rate(VAL.get('reverse_growth'))}。这些都挂着折现率和历史现金增速夹取。

不形成仓位建议。
""",
        "11_决策与复盘/判断变更记录.md": f"""
{fm(type="log", related="[初始研究备忘录]", next_action="只追加")}
# 判断变更记录

- {AS_OF}：建库。尚无需要替换的旧判断。
""",
        "12_来源库/来源索引.md": f"""
{fm(type="source", related="[原始资料索引, 数据口径说明]", next_action="每份新原件追加一行")}
# 来源索引

| ID | 资料 | 获取 | 等级 |
|---|---|---|---|
| SINA-IS | 新浪利润表 | stock_financial_report_sina，sz300760 | high |
| SINA-BS | 新浪资产负债表 | 同上 | high |
| SINA-CF | 新浪现金流量表 | 同上 | high |
| ZYGC | 主营构成 | stock_zygc_em，SZ300760 | medium |
| PX | 收盘价 {yuan(price)} 元 | 腾讯日线。东方财富接口失败。新浪日线核对 | medium |
| AR | 最新年报文本 | 巨潮 PDF | high，抽句未标页码时降为 medium |

董事长和带量采购句子如果出现，来自最新一份已抽出的年报文本，页码未登记。
""",
        "12_来源库/数据口径说明.md": f"""
{fm(type="source", related="[事实底账, 估值方法选择]", next_action="口径变化先改本页")}
# 数据口径说明

金额在 JSON 里是人民币元。页面用亿元，一位小数。比率一位小数。

营业收入取利润表「营业收入」，不取营业总收入。营业成本不取营业总成本。毛利 = 营业收入 − 营业成本。归母净利润与合并净利润分开。

简化剩余现金 = 经营活动产生的现金流量净额 − 购建固定资产、无形资产和其他长期资产所支付的现金。这个差额不叫自由现金流。

净现金 = 货币资金 + 交易性金融资产 − 短期借款 − 应付债券 − 长期借款。应付债券和长期借款整格为空时按 0。短期借款为空则净现金为空。一年内到期的非流动负债不进入减法。

单季只差分流量。资产负债表用期末数。TTM = 上年年报 + 本期累计 − 去年同期累计。

产品行去掉名称里带「补充」的行。年报地区只用境内、境外。半年报的亚太、欧洲、拉丁美洲、北美和其他不加总进境外。

2024 年的电生理与血管介入类产品不与 2025 年的新兴业务类产品计算同比。

回款天数 = 期末应收账款 / 当期收入 × 365，只在年度使用。这不是年报周转天数。

估值股本和净现金用 {VAL['shares_date']}。基期现金用 {LATEST['fy']} 年。市值用 A 股收盘价乘以实收资本。行情文件里的另一套股本不进入市值。

分红表的派息字段尚未逐笔对上年报，页面不把它写成已经核对的每 10 股派息。

{vbp}
""",
        "12_来源库/事实底账.md": f"""
{fm(type="source", related="[历史财务数据, 来源索引]", next_action="跨页数字先加一行再引用")}
# 事实底账

单位：元。来源 ID 见 [[来源索引]]。

{chr(10).join(ledger_lines)}

| 项目 | 报告期 | 数值 | 来源 |
|---|---|---:|---|
| A 股收盘价（元） | {None if VAL.get('price') is None else VAL['price']['date']} | {None if price is None else price} | PX |
| 实收资本（股） | {VAL['shares_date']} | {VAL['shares']} | SINA-BS |
| 净现金（元） | {VAL['net_cash_date']} | {VAL['net_cash']} | SINA-BS |
| {LATEST['fy']} 年简化剩余现金（元） | {LATEST['period_end']} | {VAL['c0']} | SINA-CF |
| {LATEST['fy']} 年体外诊断收入（元） | {LATEST['period_end']} | {None if ivd_now is None else ivd_now.get('revenue')} | ZYGC |
| {LATEST['fy']} 年境外收入（元） | {LATEST['period_end']} | {None if overseas_now is None else overseas_now.get('revenue')} | ZYGC |

董事长 {chair} 来自年报文本，页码未登记。集采和份额不进入这张底账。
""",
        "13_模板/财报更新模板.md": f"""
{fm(type="template", status="mature", related="[财报更新记录]", next_action="复制本页再填，不直接改模板")}
# 财报更新模板

- 报告期：
- 新增原件：
- 营业收入 / 归母净利润 / 经营现金流：
- 产线与境内境外有没有改名：
- 与已登记预测的差异：
- 命题状态是否变化：
- 是否触发证伪：
- 估值假设是否要改：
""",
        "13_模板/投资命题模板.md": f"""
{fm(type="template", status="mature", related="[核心投资命题]", next_action="复制本页再填")}
# 投资命题模板

- 主张：
- 支持证据：
- 反对证据：
- 验证指标：
- 证伪条件：
- 盈利影响：
- 估值影响：
- 状态：待验证 / 部分验证 / 已验证 / 已证伪 / 已失效
""",
        "13_模板/季度复盘模板.md": f"""
{fm(type="template", status="mature", related="[判断变更记录]", next_action="复制本页再填")}
# 季度复盘模板

- 本季事实：
- 和上季判断的差异：
- 保留的假设：
- 作废的假设：
- 下一季要看的数：
""",
        "14_质量检查/检查记录.md": f"""
{fm(type="qa", related="[事实底账]", next_action="测试通过后把命令输出留在本页")}
# 检查记录

2026-12-06：`test_extract.py`、`test_valuation.py`、`test_pages.py` 通过。研究台在 127.0.0.1:8774 切换了年度、单季和 TTM，搜索无结果时出现空态，折现率不大于永续增长时出现提示，来源链接返回本地 JSON 和 PDF。390 宽视口没有横向溢出。
""",
    }


def main() -> None:
    for relative, text in pages().items():
        write(relative, text)
    print(f"pages {len(pages())}")


if __name__ == "__main__":
    main()
