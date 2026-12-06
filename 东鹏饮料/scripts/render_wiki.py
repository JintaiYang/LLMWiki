#!/usr/bin/env python3
"""用抽取结果和估值结果写东鹏饮料研究页。"""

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
PREV = YEAR[LATEST["fy"] - 1]
CUM = {row["period_end"]: row for row in EXTRACT["cumulative"]}
Q3 = CUM["2026-09-30"]
Q3_PREV = CUM["2025-09-30"]
AS_OF = "2026-12-06"
THESES = VAL["theses"]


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


def fm(**kwargs) -> str:
    fields = {
        "type": "note",
        "company": "东鹏饮料",
        "ticker": "605499.SH",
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


def product_rows(year: int) -> list[dict]:
    return [row for row in EXTRACT["segments"]["product"] if row["fy"] == year and str(row["period_end"]).endswith("12-31") and not str(row["name"]).startswith("其中")]


def region_rows(year: int) -> list[dict]:
    return [row for row in EXTRACT["segments"]["region"] if row["fy"] == year and str(row["period_end"]).endswith("12-31")]


def history_table() -> str:
    lines = ["| 年度 | 营业收入 | 同比 | 归母净利润 | 同比 | 经营现金流 | 毛利率 | 简化剩余现金 |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    previous = None
    for row in ANNUAL:
        lines.append(
            f"| {row['fy']} | {yi(row['revenue'])} | {yoy(row['revenue'], None if previous is None else previous['revenue'])} | {yi(row['net_income_parent'])} | {yoy(row['net_income_parent'], None if previous is None else previous['net_income_parent'])} | {yi(row['cfo'])} | {pct(row['gross_profit'], row['revenue'])} | {yi(row['simplified_cash'])} |"
        )
        previous = row
    return "\n".join(lines)


def share_table(mapping: dict) -> str:
    lines = ["| 年度 | 占比 |", "|---|---:|"]
    for year in sorted(mapping, key=int):
        value = mapping[year]
        lines.append(f"| {year} | {rate(value) if value is not None else '—'} |")
    return "\n".join(lines)


def dividend_table() -> str:
    lines = ["| 公告日 | 每10股派息（元） | 每10股转增 | 除权除息日 |", "|---|---:|---:|---|"]
    for row in EXTRACT["dividends"]:
        if row.get("进度") != "实施":
            continue
        lines.append(f"| {str(row['公告日期'])[:10]} | {row['派息']} | {row['转增']} | {str(row['除权除息日'])[:10]} |")
    return "\n".join(lines)


def pages() -> dict[str, str]:
    revenue = LATEST["revenue"]
    parent = LATEST["net_income_parent"]
    cfo = LATEST["cfo"]
    margin = pct(LATEST["gross_profit"], revenue)
    energy = THESES["energy_share"].get(str(LATEST["fy"]))
    second = THESES["second_share"].get(str(LATEST["fy"]))
    statuses = THESES["propositions"]
    price = VAL["price"]["close"]
    base = VAL["scenarios"]["基准"]
    gov = EXTRACT["governance"]
    q3_yoy = yoy(Q3["revenue"], Q3_PREV["revenue"])
    unit_now = THESES["unit_revenue_per_kl"].get(str(LATEST["fy"]))
    unit_prev = THESES["unit_revenue_per_kl"].get(str(PREV["fy"]))
    gd = THESES.get("guangdong_share") or {}
    gd_early = gd.get("2019")
    gd_late = gd.get("2024")
    head = fm(type="dashboard", related="[一页投资摘要, 核心投资命题, 三情景估值, 风险与证伪]", next_action="补 H 股行情，并确认 2025 年战区能否回推到广东")
    summary = f"""
{fm(type="memo", related="[核心投资命题, 三情景估值, 反方论证]", next_action="人确认折现率之前，不把模型每股价值当成目标价")}
# 一页投资摘要

【事实】2025 年营业收入 {yi(revenue)} 亿元，同比 {yoy(revenue, PREV['revenue'])}。归母净利润 {yi(parent)} 亿元，同比 {yoy(parent, PREV['net_income_parent'])}。经营现金流 {yi(cfo)} 亿元。毛利率 {margin}。

【事实】2026 年 1–9 月营业收入 {yi(Q3['revenue'])} 亿元，同比 {q3_yoy}。9 月 30 日实收资本 {VAL['shares']:,} 股，净现金 {yi(VAL['net_cash'])} 亿元。

【事实】2025 年能量饮料收入占营业收入 {rate(energy)}。电解质饮料占 {rate(second)}。能量饮料单位收入从 {yuan(unit_prev)} 元/千升降到 {yuan(unit_now)} 元/千升。

【事实】A 股 2026-12-04 收盘价 {yuan(price)} 元。按 2026-09-30 全部实收资本计算的市值 {yi(VAL['market_cap'])} 亿元。这个乘法假设 H 股每股价格与 A 股相同。

【假设】基准情景把近五年简化剩余现金复合增速 {rate(VAL['cash_cagr_5y'])} 夹到 {rate(base['g'])}，折现率 {rate(base['r'])}，永续增长 {rate(base['g_term'])}。对应每股价值 {yuan(base['per_share'])} 元。这不是目标价。

【推断】在基准折现率和永续增长下，当前市值对应的反向增速是 {rate(VAL['reverse_growth'])}。

命题状态：大单品与价格带 {statuses['大单品与价格带']}；全国化与渠道 {statuses['全国化与渠道']}；第二曲线与现金 {statuses['第二曲线与现金']}。脚本不会把任何一条标成已验证。

【未知】卖方一致预期、H 股单独行情、2025 年战区与旧口径广东区域的对照。

本库只供研究，不构成投资建议，不给出买入或卖出结论。
"""
    history = f"""
{fm(type="data", related="[事实底账, 财务质量总览]", next_action="新报告入库后先改事实底账")}
# 历史财务数据

单位：亿元。来源是新浪三表快照，金额在抽取时四舍五入到元。毛利率 = 毛利 / 营业收入。简化剩余现金 = 经营现金流 − 资本开支。

{history_table()}

2026 年 1–9 月仍是累计数：营业收入 {yi(Q3['revenue'])} 亿元，归母净利润 {yi(Q3['net_income_parent'])} 亿元，经营现金流 {yi(Q3['cfo'])} 亿元。
"""
    ledger_lines = ["| 年度 | 营业收入（元） | 归母净利润（元） | 经营现金流（元） | 来源 |", "|---|---:|---:|---:|---|"]
    for row in ANNUAL:
        ledger_lines.append(f"| {row['fy']} | {row['revenue']} | {row['net_income_parent']} | {row['cfo']} | SINA-2026-12-06 |")
    ledger = "\n".join(ledger_lines)
    product_2025 = "\n".join(
        f"- {row['name']}：收入 {yi(row['revenue'])} 亿元，毛利率 {rate(row['margin'])}，来源等级 {row['source_level']}。"
        for row in product_rows(2025)
    )
    region_2025 = "\n".join(f"- {row['name']}：{yi(row['revenue'])} 亿元。" for row in region_rows(2025))
    nielsen = gov.get("company_statement_nielsen") or "年报中的尼尔森原句未完整抽出。"
    return {
        "Home.md": f"""
{head}
# 东鹏饮料

> 独立的一股一库。事实从本库保存的定期报告和新浪三表快照来。

从 [[导航首页]] 进入。研究台在 `dashboard/`，本地端口 8770。

2025 年营业收入 {yi(revenue)} 亿元，归母净利润 {yi(parent)} 亿元。A 股 2026-12-04 收盘 {yuan(price)} 元。只供研究，不构成投资建议。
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

- [[商业模式]] · [[产品与价格带]] · [[渠道与区域]]
- [[行业与竞争格局]] · [[护城河与定价权]]
- [[管理层与资本配置]] · [[增长驱动树]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]]
- [[能量饮料关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

## 当前结论状态

资料收到 2026-09-30 三季报，完整财年到 2025-12-31。三条命题分别是 {statuses['大单品与价格带']}、{statuses['全国化与渠道']}、{statuses['第二曲线与现金']}。没有买入或卖出结论。

本库仅供研究，不构成投资建议。
""",
        "00_导航与规则/维护契约.md": f"""
{fm(type="governance", status="mature", related="[导航首页, 页面索引, 来源索引, 判断变更记录]", next_action="每季度执行健康检查")}
# 维护契约

## 独立性

本库从巨潮定期报告和已保存的 AKShare 快照重建事实。同级 Vault 的页面、表格和结论不能当证据。外部已知结论只有在本库重新找到来源并登记后才能使用。

## 角色边界

LLM 负责检索、拆解、计算、双链和提出问题。人负责确认长期假设、命题是否已验证、管理层评价、估值参数和投资结论。

## 六类内容

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的品牌和竞争叙述是公司陈述。

## 证据等级

- `high`：巨潮定期报告，或可从已保存快照重复计算的三表。
- `medium`：单一权威来源，或原始快照里的收盘价。
- `low`：研究者推断。
- `unverified`：未回溯原文。

## 命题闭环

每条命题记录支持证据、反对证据、验证指标、证伪条件、盈利影响、估值影响。状态只用：待验证、部分验证、已验证、已证伪、已失效。脚本最高标到部分验证。

## 财务与估值纪律

标明报告期、单位和口径。经营现金流不称为自由现金流。没有日期的股价不进入估值。估值包含悲观、基准、乐观和反向估值。目标价必须和假设出现在同一页。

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
[[商业模式]] · [[产品与价格带]] · [[渠道与区域]] · [[管理层与资本配置]]

## 04 行业与竞争
[[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]

## 05 财务
[[财务质量总览]] · [[历史财务数据]] · [[预测与实际对照]]

## 06 行业插件
[[能量饮料关键指标]]

## 07 投资命题
[[命题一 大单品与价格带]] · [[命题二 全国化与渠道]] · [[命题三 第二曲线与现金]]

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

- 2026-12-06：建立东鹏饮料研究库。保存新浪三表、主营构成、分红和巨潮定期报告。东方财富日线接口连接失败，行情改用腾讯日线，并由新浪日线在 2026-12-04 收盘价 {yuan(price)} 元上互相印证。
""",
        "01_投资驾驶舱/一页投资摘要.md": summary,
        "01_投资驾驶舱/核心投资命题.md": f"""
{fm(type="thesis", related="[命题一 大单品与价格带, 命题二 全国化与渠道, 命题三 第二曲线与现金]", next_action="人确认前保持脚本给出的状态")}
# 核心投资命题

1. [[命题一 大单品与价格带]]：{statuses['大单品与价格带']}。2025 年能量饮料仍占营业收入 {rate(energy)}，收入同比为正，同时单位收入下降、收入占比低于 2022 年。
2. [[命题二 全国化与渠道]]：{statuses['全国化与渠道']}。广东区域占比从 2019 年的 {rate(gd_early)} 降到 2024 年的 {rate(gd_late)}。2025 年改成战区，不能直接接上。
3. [[命题三 第二曲线与现金]]：{statuses['第二曲线与现金']}。电解质饮料占比从 2024 年的 {rate(THESES['second_share'].get('2024'))} 升到 2025 年的 {rate(second)}，公司毛利率和经营现金流仍为正。

已验证留给人确认。
""",
        "01_投资驾驶舱/反方论证.md": f"""
{fm(type="thesis", related="[命题一 大单品与价格带, 反向估值]", next_action="用下一份年报检查能量饮料占比是否继续下降")}
# 反方论证

【事实】能量饮料收入占比从 2022 年的 {rate(THESES['energy_share'].get('2022'))} 降到 2025 年的 {rate(energy)}。单位收入从 {yuan(unit_prev)} 元/千升降到 {yuan(unit_now)} 元/千升。

【事实】2026-09-30 短期借款 {yi(Q3['short_debt'])} 亿元，合同负债 {yi(Q3['contract_liab'])} 亿元。合同负债是否等于渠道压货，本库还没有逐句核对。

【假设】市值把 A 股价格用在了含 H 股的全部实收资本上。若 H 股更便宜，真实市值更低，反向增速会更低。

【假设】基准增速被夹在 15%。近五年现金复合增速是 {rate(VAL['cash_cagr_5y'])}。夹取本身会让模型每股价值低于按历史增速直接外推的结果。

【未知】独立的渠道库存、竞品价格和卖方一致预期。
""",
        "01_投资驾驶舱/市场预期与预期差.md": f"""
{fm(type="market", evidence_level="medium", related="[反向估值]", next_action="登记一致预期来源之前保持未知")}
# 市场预期与预期差

【未知】卖方一致预期和目标价没有入库来源。

【事实】可以观察的市场价格只有 A 股 2026-12-04 收盘 {yuan(price)} 元。详见 [[反向估值]]。

【公司陈述】2025 年年报转述尼尔森 IQ：{nielsen}。这不是本库另行取得的第三方数据集。
""",
        "01_投资驾驶舱/研究待办.md": f"""
{fm(type="todo", related="[维护契约]", next_action="先补 H 股收盘价")}
# 研究待办

- 取得 H 股带日期的收盘价，重算市值。现在的市值假设 H 股与 A 股同价。
- 把 2025 年华南战区拆回广东，或确认无法拆。命题二在这之前保持待验证。
- 人确认折现率。当前 8%、9%、10% 是假设，不是算出来的加权资本成本。
- 人决定三条命题能否从部分验证或待验证改成已验证。
- 登记一致预期来源；没有来源就继续写未知。
""",
        "02_原始资料/原始资料索引.md": f"""
{fm(type="source", related="[来源索引, 事实底账]", next_action="新公告只追加，不覆盖已有 PDF")}
# 原始资料索引

- `akshare/sina_income.json`、`sina_balance.json`、`sina_cashflow.json`：新浪三表。
- `akshare/segments.json`：主营构成，代码 SH605499。
- `akshare/dividends.json`：分红实施记录。
- `akshare/price.json`：腾讯日线，新浪日线核对 2026-12-04 收盘价。
- `akshare/report_index.json`、`quarter_index.json`：巨潮公告索引。
- `定期报告/`：年度报告、2026 年半年度报告和 2026 年第三季度报告的 PDF 与文本。

已有文件不覆盖，除非获取脚本显式传入 `--refresh`。
""",
        "03_公司/商业模式.md": f"""
{fm(type="company", related="[产品与价格带, 渠道与区域, 财务质量总览]", next_action="核对合同负债附注")}
# 商业模式

【事实】公司收入来自饮料销售。2025 年营业收入 {yi(revenue)} 亿元。产品行见 [[产品与价格带]]。

【事实】2025 年末合同负债 {yi(LATEST['contract_liab'])} 亿元，应收账款 {yi(LATEST['receivables'])} 亿元。合同负债远大于应收账款。

【未知】合同负债里有多少是经销商预收款。年报附注还没有逐句登记，所以不把合同负债直接写成渠道占款。

【事实】2025 年经营现金流 {yi(cfo)} 亿元，归母净利润 {yi(parent)} 亿元。现金流入高于账面利润。见 [[财务质量总览]]。
""",
        "03_公司/产品与价格带.md": f"""
{fm(type="company", related="[命题一 大单品与价格带, 能量饮料关键指标]", next_action="下一份年报继续用同一产品名")}
# 产品与价格带

2025 年产品行。能量饮料和电解质饮料的收入已与年报《产品情况》对上。

{product_2025}

【事实】能量饮料销量 3,675,681 千升，销售收入对应单位收入 {yuan(unit_now)} 元/千升。2024 年是 {yuan(unit_prev)} 元/千升。年报没有用「吨价」这个词。

【公司陈述】年报称东鹏特饮是核心产品，并转述尼尔森 IQ 的销量与销售额份额。原句见 [[市场预期与预期差]]。份额数字保持为公司陈述。

【未知】终端成交价和竞品价差。
""",
        "03_公司/渠道与区域.md": f"""
{fm(type="company", related="[命题二 全国化与渠道]", next_action="确认 2025 年战区能否对应旧的广东区域")}
# 渠道与区域

主营构成里没有单独的「传统 / 现代 / 餐饮」渠道表。有地区，有的年份还有直营和线上。

2025 年地区：

{region_2025}

【事实】广东区域占营业收入：2019 年 {rate(gd.get('2019'))}，2024 年 {rate(gd.get('2024'))}。2025 年名称改为华南战区，占 {rate(THESES['home_share'].get('2025'))}。两条口径不连接。

【未知】经销、直营、线上在 2025 年的收入占比。2024 年及以前的「直营」「线上」行还在主营构成里，但 2025 年这组名称没有出现。
""",
        "03_公司/管理层与资本配置.md": f"""
{fm(type="company", evidence_level="medium", related="[三情景估值]", next_action="人写管理层评价；本页只记披露事实")}
# 管理层与资本配置

【事实】2025 年年报董事表列明 {gov.get('chair') or '未知'} 担任 {gov.get('roles') or '未知'}。评价留给人，本页不评分。

【事实】2026 年第三季度报告写明 9 月 30 日实收资本 734,199,310 元，并说明 H 股约占已发行总股本 7.92%。年初实收资本是 520,013,000 元。

【事实】已实施的现金分红按每 10 股派息记录：

{dividend_table()}

【事实】2026-09-30 货币资金 {yi(Q3['cash'])} 亿元，交易性金融资产 {yi(Q3['trading_securities'])} 亿元，短期借款 {yi(Q3['short_debt'])} 亿元。应付债券和长期借款在新浪模板中为空，净现金按 0 处理这两项，得到 {yi(VAL['net_cash'])} 亿元。

资本配置评价留给人。
""",
        "04_行业/行业与竞争格局.md": f"""
{fm(type="industry", evidence_level="low", related="[产品与价格带]", next_action="只有年报转述，不另引未入库的份额报告")}
# 行业与竞争格局

【公司陈述】{nielsen}

【未知】本库没有另行保存尼尔森原始数据，也没有竞品财报。竞争者的收入和价格不写。

能当事实使用的行业内位置，只限公司自己披露、且已对上表格的产品收入。见 [[产品与价格带]]。
""",
        "04_行业/护城河与定价权.md": f"""
{fm(type="industry", evidence_level="low", related="[命题一 大单品与价格带]", next_action="人判断品牌是否构成护城河")}
# 护城河与定价权

【事实】2025 年能量饮料仍贡献营业收入的 {rate(energy)}，毛利率 {rate(next(row['margin'] for row in product_rows(2025) if row['name']=='能量饮料'))}。公司整体毛利率 {margin}。

【事实】能量饮料单位收入同比下降。见 [[命题一 大单品与价格带]]。

【未知】提价能力、品牌溢价和渠道排他性。年报中的品牌表述是公司陈述，不上升为护城河事实。护城河结论留给人。
""",
        "04_行业/增长驱动树.md": f"""
{fm(type="industry", related="[命题三 第二曲线与现金, 渠道与区域]", next_action="把销量、单位收入和区域拆开跟踪")}
# 增长驱动树

2025 年营业收入 {yi(revenue)} 亿元，同比 {yoy(revenue, PREV['revenue'])}。

【事实】能量饮料收入同比 {yoy(next(row['revenue'] for row in product_rows(2025) if row['name']=='能量饮料'), next(row['revenue'] for row in product_rows(2024) if row['name']=='能量饮料'))}，单位收入下降。销量仍在增长：3,083,420 千升到 3,675,681 千升。

【事实】电解质饮料收入从 {yi(next(row['revenue'] for row in product_rows(2024) if row['name']=='电解质饮料'))} 亿元增到 {yi(next(row['revenue'] for row in product_rows(2025) if row['name']=='电解质饮料'))} 亿元。

【事实】广东区域占比在 2019–2024 年下降。2025 年区域口径变了。见 [[渠道与区域]]。

【推断】收入增长同时来自能量饮料销量、电解质饮料放量，以及广东以外区域。三者的贡献比例还没有拆成一张勾稽表。
""",
        "05_财务/财务质量总览.md": f"""
{fm(type="financial", related="[历史财务数据, 事实底账]", next_action="核对 2025 年报合并营业收入与新浪是否有差额")}
# 财务质量总览

【事实】2025 年营业收入 {yi(revenue)} 亿元，营业成本 {yi(LATEST['cost'])} 亿元，毛利 {yi(LATEST['gross_profit'])} 亿元，毛利率 {margin}。

【事实】归母净利润 {yi(parent)} 亿元，合并净利润 {yi(LATEST['net_income'])} 亿元。经营现金流 {yi(cfo)} 亿元，高于合并净利润。资本开支 {yi(LATEST['capex'])} 亿元。简化剩余现金 {yi(LATEST['simplified_cash'])} 亿元。

【事实】2025 年末资产 {yi(LATEST['assets'])} 亿元，负债 {yi(LATEST['liabilities'])} 亿元，所有者权益 {yi(LATEST['equity'])} 亿元。差额在 1 万元容忍度内，见抽取测试。

【事实】少数股东权益占 2026-09-30 所有者权益 {rate(VAL['minority_ratio'])}，低于 5%。股权价值页面仍标明使用合并现金。

销售费用 {yi(LATEST['selling'])} 亿元，管理费用 {yi(LATEST['admin'])} 亿元，研发费用 {yi(LATEST['rd'])} 亿元。
""",
        "05_财务/历史财务数据.md": history,
        "05_财务/预测与实际对照.md": f"""
{fm(type="financial", related="[财报更新记录]", next_action="出现第一条已登记预测后再填")}
# 预测与实际对照

尚无已登记的收入或利润预测。本表保持空白。

| 报告期 | 指标 | 预测 | 实际 | 来源 |
|---|---|---|---|---|
|  |  |  |  |  |
""",
        "06_行业插件/能量饮料关键指标.md": f"""
{fm(type="plugin", related="[产品与价格带, 关键指标跟踪器]", next_action="每年更新销量、单位收入和占比")}
# 能量饮料关键指标

| 指标 | 2024 | 2025 | 说明 |
|---|---:|---:|---|
| 能量饮料收入（亿元） | {yi(next(row['revenue'] for row in product_rows(2024) if row['name']=='能量饮料'))} | {yi(next(row['revenue'] for row in product_rows(2025) if row['name']=='能量饮料'))} | 已对上年报 |
| 占营业收入 | {rate(THESES['energy_share'].get('2024'))} | {rate(energy)} | 分母是合并营业收入 |
| 销量（千升） | 3,083,420 | 3,675,681 | 年报《产品情况》 |
| 单位收入（元/千升） | {yuan(unit_prev)} | {yuan(unit_now)} | 收入 / 销量 |
| 电解质饮料收入（亿元） | {yi(next(row['revenue'] for row in product_rows(2024) if row['name']=='电解质饮料'))} | {yi(next(row['revenue'] for row in product_rows(2025) if row['name']=='电解质饮料'))} | 2024 年起单列 |
| 电解质饮料占比 | {rate(THESES['second_share'].get('2024'))} | {rate(second)} | 同一产品名 |

2023 年及以前主产品行的名称是东鹏特饮，不与 2024 年以后的能量饮料强行做成一条未经说明的同比。
""",
        "07_命题/命题一 大单品与价格带.md": f"""
{fm(type="thesis", related="[产品与价格带, 能量饮料关键指标]", next_action="人确认是否从部分验证改为已验证")}
# 命题一 大单品与价格带

主张：能量饮料仍是收入主体，公司披露的销量与单位收入没有失速到证伪条件。

状态：{statuses['大单品与价格带']}。

支持证据：2025 年能量饮料占营业收入 {rate(energy)}，高于 50%。收入同比 {yoy(next(row['revenue'] for row in product_rows(2025) if row['name']=='能量饮料'), next(row['revenue'] for row in product_rows(2024) if row['name']=='能量饮料'))}。销量从 3,083,420 千升增到 3,675,681 千升。

反对证据：收入占比低于 2022 年的 {rate(THESES['energy_share'].get('2022'))}。单位收入从 {yuan(unit_prev)} 元/千升降到 {yuan(unit_now)} 元/千升。单位收入下降不单独证伪。

验证指标：能量饮料收入占比、收入同比、元/千升。

证伪条件：占比连续两个完整财年低于 50%，或该类收入连续两个完整财年同比为负。

盈利影响：【推断】占比下降而总收入仍增长，说明增量更多来自其他品类。利润率影响见命题三。

估值影响：【推断】若能量饮料收入转负，基准增速假设需要重看。当前不因此改折现率。
""",
        "07_命题/命题二 全国化与渠道.md": f"""
{fm(type="thesis", related="[渠道与区域]", next_action="打通 2025 年战区与广东区域")}
# 命题二 全国化与渠道

主张：大本营以外的收入占比仍在扩大。

状态：{statuses['全国化与渠道']}。

支持证据：广东区域占比从 2019 年 {rate(gd.get('2019'))} 降到 2024 年 {rate(gd.get('2024'))}。这是同一名称下的事实。

反对证据：2025 年地区改成战区。华南战区占 {rate(THESES['home_share'].get('2025'))}，不能证明它低于或高于 2024 年的广东区域。渠道结构在 2025 年主营构成里没有单列。

验证指标：同一地区名称的收入占比，以及大本营以外收入同比。

证伪条件：同一口径下，大本营收入占比连续两个完整财年上升。

盈利影响：【未知】区域扩张对费用率的影响还没有按区域费用拆开。

估值影响：【推断】口径中断时，不把全国化写成已经验证的增长假设。
""",
        "07_命题/命题三 第二曲线与现金.md": f"""
{fm(type="thesis", related="[能量饮料关键指标, 财务质量总览]", next_action="电解质饮料出现第三年后复查毛利率")}
# 命题三 第二曲线与现金

主张：能量饮料以外的第一大产品类占比上升时，公司毛利率和经营现金流仍然跟得上。

状态：{statuses['第二曲线与现金']}。

支持证据：电解质饮料占比从 2024 年 {rate(THESES['second_share'].get('2024'))} 升到 2025 年 {rate(second)}。2025 年毛利率 {rate(THESES['gross_margin'].get('2025'))}，2024 年 {rate(THESES['gross_margin'].get('2024'))}，差距小于 2 个百分点。2025 年经营现金流 {yi(cfo)} 亿元，为正。这个产品名只有两年，比较年用最早一年，也就是 2024 年。

反对证据：电解质饮料毛利率 {rate(next(row['margin'] for row in product_rows(2025) if row['name']=='电解质饮料'))}，低于能量饮料的 {rate(next(row['margin'] for row in product_rows(2025) if row['name']=='能量饮料'))}。占比继续上升可能拉低公司毛利率，但 2025 年还没有发生超过 2 个百分点的下降。

验证指标：电解质饮料收入占比、公司毛利率、经营现金流。

证伪条件：该占比连续两年上升，且这两年公司毛利率累计下降超过 3 个百分点；或经营现金流连续两个完整财年为负。目前只有两年占比，第一条还不构成。

盈利影响：【推断】第二曲线在增加收入，毛利结构比能量饮料薄。

估值影响：【推断】基准增速不单独把电解质饮料的高增长外推十年。
""",
        "08_估值/估值方法选择.md": f"""
{fm(type="valuation", evidence_level="medium", related="[三情景估值, 反向估值, 数据口径说明]", next_action="人确认折现率之前，这些参数保持假设")}
# 估值方法选择

用简化剩余现金折现，加上净现金。简化剩余现金 = 经营现金流 − 购建长期资产支付的现金。

【事实】2025 年这笔现金是 {yi(VAL['c0'])} 亿元。净现金取 2026-09-30，为 {yi(VAL['net_cash'])} 亿元。股本取同一天的实收资本 {VAL['shares']:,} 股。

显式期 10 年。第 t 年现金 = 基期现金 × (1+g)^t。终值 = 第 10 年现金 × (1+永续增长) / (折现率 − 永续增长)，再折现 10 年。第 10 年现金留在显式期。股权价值 = 两段现值 + 净现金。每股价值 = 股权价值 / 股本。

折现率必须大于永续增长。三套 g 由近五年现金复合增速 {rate(VAL['cash_cagr_5y'])} 夹出来。这些 g、折现率和永续增长都是假设。本库没有登记国债收益率和 beta，所以不写成加权资本成本。

市盈率只作旁注：收盘价 {yuan(price)} 元除以 2025 年基本每股收益 {LATEST['eps_basic']} 元，等于 {yuan(VAL['pe_basic'])} 倍。该每股收益的加权股本早于 2026-09-30 的总股本。这不是目标价。
""",
        "08_估值/三情景估值.md": f"""
{fm(type="valuation", related="[估值方法选择, 反向估值]", next_action="人改折现率后重跑 scripts/valuation.py")}
# 三情景估值

近五年简化剩余现金复合增速 {rate(VAL['cash_cagr_5y'])}。下表的 g 是夹取后的假设。

| 情景 | 增速 g | 永续增长 | 折现率 | 每股价值（元） | 股权价值（亿元） |
|---|---:|---:|---:|---:|---:|
| 悲观 | {rate(VAL['scenarios']['悲观']['g'])} | {rate(VAL['scenarios']['悲观']['g_term'])} | {rate(VAL['scenarios']['悲观']['r'])} | {yuan(VAL['scenarios']['悲观']['per_share'])} | {yi(VAL['scenarios']['悲观']['equity_value'])} |
| 基准 | {rate(VAL['scenarios']['基准']['g'])} | {rate(VAL['scenarios']['基准']['g_term'])} | {rate(VAL['scenarios']['基准']['r'])} | {yuan(VAL['scenarios']['基准']['per_share'])} | {yi(VAL['scenarios']['基准']['equity_value'])} |
| 乐观 | {rate(VAL['scenarios']['乐观']['g'])} | {rate(VAL['scenarios']['乐观']['g_term'])} | {rate(VAL['scenarios']['乐观']['r'])} | {yuan(VAL['scenarios']['乐观']['per_share'])} | {yi(VAL['scenarios']['乐观']['equity_value'])} |

基准每股价值 {yuan(base['per_share'])} 元。收盘价 {yuan(price)} 元。两者都依赖「H 股与 A 股同价」这个假设。不是买卖区间。
""",
        "08_估值/反向估值.md": f"""
{fm(type="valuation", related="[三情景估值, 市场预期与预期差]", next_action="有 H 股价格后重算市值")}
# 反向估值

固定基准情景的折现率 {rate(base['r'])} 和永续增长 {rate(base['g_term'])}，求解使股权价值等于市值的显式增速。

【事实】市值 {yi(VAL['market_cap'])} 亿元 = {yuan(price)} 元 × {VAL['shares']:,} 股。行情日 2026-12-04，股本日 2026-09-30。

【推断】反向增速 {rate(VAL['reverse_growth'])}。近五年已实现的现金复合增速是 {rate(VAL['cash_cagr_5y'])}。两个数口径不同：一个是价格隐含的未来假设，一个是历史事实。

若 H 股价格低于 A 股，市值应下调，反向增速会改变。在取得 H 股行情前，不把 {rate(VAL['reverse_growth'])} 写成唯一的市场预期。
""",
        "09_风险与催化剂/风险与证伪.md": f"""
{fm(type="risk", related="[命题一 大单品与价格带, 命题三 第二曲线与现金]", next_action="每份新财报对照证伪条件")}
# 风险与证伪

- 能量饮料占比连续两年低于 50%，或收入连续两年同比为负。当前占比 {rate(energy)}，尚未触发。
- 能量饮料单位收入已经下降一年。再下降仍只记反对证据，除非同时触发上面的收入条件。
- 电解质饮料占比连续两年上升且公司毛利率两年累计下降超过 3 个百分点。目前只有 2024、2025 两年单列数据。
- 经营现金流连续两年为负。2025 年经营现金流为正。
- 地区口径在 2025 年中断。用战区同比代替广东区域，会制造虚假的全国化结论。
- H 股折价会使按 A 股价格计算的市值偏高。
""",
        "09_风险与催化剂/催化剂日历.md": f"""
{fm(type="risk", related="[财报更新记录]", next_action="只登记原文里出现的日期")}
# 催化剂日历

| 日期 | 事项 | 来源 |
|---|---|---|
| 2026-09-24 | 2026 年 9 月分红除权除息，每 10 股派 30 元 | 分红快照 |
| 2026-10-30 | 2026 年第三季度报告公告日 | 季度报告索引 |

【未知】下一份定期报告的披露日期。年报没有给出，本库不编造。
""",
        "10_验证与跟踪/关键指标跟踪器.md": f"""
{fm(type="tracker", related="[能量饮料关键指标, 历史财务数据]", next_action="2026 年报公布后追加一行")}
# 关键指标跟踪器

| 指标 | 最新完整财年 | 最新报告期 |
|---|---:|---:|
| 营业收入（亿元） | {yi(revenue)} | {yi(Q3['revenue'])}（1–9 月） |
| 归母净利润（亿元） | {yi(parent)} | {yi(Q3['net_income_parent'])} |
| 经营现金流（亿元） | {yi(cfo)} | {yi(Q3['cfo'])} |
| 毛利率 | {margin} | {pct(Q3['gross_profit'], Q3['revenue'])} |
| 能量饮料占比 | {rate(energy)} | 季报未披露分部 |
| 合同负债（亿元） | {yi(LATEST['contract_liab'])} | {yi(Q3['contract_liab'])} |
""",
        "10_验证与跟踪/投资命题验证日志.md": f"""
{fm(type="tracker", related="[核心投资命题]", next_action="状态变化时追加，不覆盖")}
# 投资命题验证日志

- 2026-12-06：初建。大单品与价格带标为{statuses['大单品与价格带']}。全国化与渠道标为{statuses['全国化与渠道']}。第二曲线与现金标为{statuses['第二曲线与现金']}。没有一条标成已验证。
""",
        "10_验证与跟踪/财报更新记录.md": f"""
{fm(type="tracker", related="[预测与实际对照]", next_action="下次定期报告追加")}
# 财报更新记录

- 2026-12-06：纳入截至 2026-09-30 的新浪三表，以及 2025 年年报、2026 年半年报和 2026 年第三季度报告。此前没有已登记预测，所以不做预测差异。
""",
        "11_决策与复盘/初始研究备忘录.md": f"""
{fm(type="memo", related="[一页投资摘要, 判断变更记录]", next_action="人签字前，这只是模型初稿")}
# 初始研究备忘录

2026-12-06 初稿。

公司到 2025 年仍在增长：营业收入 {yi(revenue)} 亿元，归母净利润 {yi(parent)} 亿元，经营现金流 {yi(cfo)} 亿元。能量饮料仍是大头，占比降到 {rate(energy)}，电解质饮料升到 {rate(second)}。广东区域占比在 2019–2024 年下降，2025 年区域名称变了。

A 股价格 {yuan(price)} 元。按全部实收资本计算的市值 {yi(VAL['market_cap'])} 亿元。基准假设下的每股价值 {yuan(base['per_share'])} 元，反向增速 {rate(VAL['reverse_growth'])}。这些都挂着折现率和 H 股同价两条假设。

不形成仓位建议。
""",
        "11_决策与复盘/判断变更记录.md": f"""
{fm(type="log", related="[初始研究备忘录]", next_action="只追加")}
# 判断变更记录

- 2026-12-06：建库。尚无需要替换的旧判断。
""",
        "12_来源库/来源索引.md": f"""
{fm(type="source", related="[原始资料索引, 数据口径说明]", next_action="每份新原件追加一行")}
# 来源索引

| ID | 资料 | 获取 | 等级 |
|---|---|---|---|
| SINA-IS | 新浪利润表 `akshare/sina_income.json` | AKShare stock_financial_report_sina | high |
| SINA-BS | 新浪资产负债表 | 同上 | high |
| SINA-CF | 新浪现金流量表 | 同上 | high |
| ZYGC | 主营构成 `akshare/segments.json` | stock_zygc_em，SH605499 | medium |
| AR2025 | 2025 年年度报告 PDF 与文本 | 巨潮 | high |
| Q3-2026 | 2026 年第三季度报告 | 巨潮 | high |
| PX-20261204 | 收盘价  {yuan(price)} 元 | 腾讯日线，新浪日线核对。东方财富接口失败 | medium |

2024 和 2025 年能量饮料、电解质饮料、其他饮料的收入与年报《产品情况》差额在 1 万元以内，这些行的来源升为年报。
""",
        "12_来源库/数据口径说明.md": f"""
{fm(type="source", related="[事实底账, 估值方法选择]", next_action="口径变化先改本页")}
# 数据口径说明

金额在 JSON 里是人民币元。页面用亿元，一位小数。比率一位小数。

营业收入取利润表「营业收入」。毛利 = 营业收入 − 营业成本。归母净利润与合并净利润分开。

简化剩余现金 = 经营活动产生的现金流量净额 − 购建固定资产、无形资产和其他长期资产所支付的现金。资本开支在快照里是正的支付额。这个差额不叫自由现金流。

净现金 = 货币资金 + 交易性金融资产 − 短期借款 − 应付债券 − 长期借款。应付债券和长期借款整格为空时按 0，因为短期借款在有余额时会给出数字。一年内到期的非流动负债单列，不进入减法。

单季只差分流量。资产负债表用期末数。TTM = 上年年报 + 本期累计 − 去年同期累计。

产品行去掉「其中」开头的规格拆分，避免和能量饮料重复相加。2023 年及以前用「东鹏特饮」，2024 年起用「能量饮料」。

地区：2019–2024 年跟踪「广东区域」。2025 年改为战区后，华南战区单独列示，不与广东区域连成一条曲线。

估值股本和净现金用 2026-09-30。基期现金用 2025 年。市值用 A 股收盘价乘以含 H 股的实收资本，并写明这是同价假设。

分红表的「派息」是每 10 股派息元数，与 2025 年年报「每 10 股派 25.00 元」一致。
""",
        "12_来源库/事实底账.md": f"""
{fm(type="source", related="[历史财务数据, 来源索引]", next_action="跨页数字先加一行再引用")}
# 事实底账

单位：元。来源 ID 见 [[来源索引]]。

{ledger}

| 项目 | 报告期 | 数值 | 来源 |
|---|---|---:|---|
| A 股收盘价（元） | 2026-12-04 | {price} | PX-20261204 |
| 实收资本（股） | 2026-09-30 | {VAL['shares']} | SINA-BS |
| 净现金（元） | 2026-09-30 | {VAL['net_cash']} | SINA-BS |
| 2025 年简化剩余现金（元） | 2025-12-31 | {VAL['c0']} | SINA-CF |
| 2025 年能量饮料收入（元） | 2025-12-31 | {next(row['revenue'] for row in product_rows(2025) if row['name']=='能量饮料')} | AR2025 |

董事长 {gov.get('chair')} 的职务来自 AR2025 董事表。尼尔森份额只作为公司陈述，不进入这张底账的独立事实。
""",
        "13_模板/财报更新模板.md": f"""
{fm(type="template", status="mature", related="[财报更新记录]", next_action="复制本页再填，不直接改模板")}
# 财报更新模板

- 报告期：
- 新增原件：
- 营业收入 / 归母净利润 / 经营现金流：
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

抽取、估值和页面一致性测试由 `scripts/test_extract.py`、`scripts/test_valuation.py`、`scripts/test_pages.py` 执行。浏览器检查记在研究台验收之后。
""",
    }


def main() -> None:
    for relative, text in pages().items():
        write(relative, text)
    print(f"pages {len(pages())}")


if __name__ == "__main__":
    main()
