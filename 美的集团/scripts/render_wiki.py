#!/usr/bin/env python3
"""Write the Midea vault from extract, segments and valuation. Does not download data."""

from __future__ import annotations

import json
import re
from pathlib import Path

from display import pct_text, per_share_text, share_text, yi_text, yoy

ROOT = Path(__file__).resolve().parents[1]
AS_OF = "2026-12-06"


def load(path: Path):
    return json.loads(path.read_text())


def fm(type_: str, title: str, evidence: str, status: str, related: list[str], next_action: str, body: str) -> str:
    related_text = ", ".join(f'"{item}"' for item in related)
    return f"""---
type: {type_}
company: 美的集团
tickers: ["000333.SZ", "0300.HK"]
status: {status}
evidence_level: {evidence}
as_of: {AS_OF}
last_verified: {AS_OF}
related: [{related_text}]
next_action: "{next_action}"
---

# {title}

{body.strip()}
"""


def write(relative: str, text: str) -> None:
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = path.read_text()
        found = re.search(r"^人工确认：(.+)$", old, re.M)
        if found and found.group(1).strip() != "未确认":
            text = re.sub(r"^人工确认：未确认$", f"人工确认：{found.group(1).strip()}", text, count=1, flags=re.M)
    path.write_text(text.rstrip() + "\n")


def money(value) -> str:
    return yi_text(value)


def pct(value) -> str:
    return pct_text(value)


def main() -> None:
    extract = load(ROOT / "02_原始资料" / "extract.json")
    segments = load(ROOT / "02_原始资料" / "segments.json")
    valuation = load(ROOT / "08_估值" / "valuation.json")
    annual = {row["fy"]: row for row in extract["annual"]}
    cumulative = {row["period_end"]: row for row in extract["cumulative"]}
    latest = extract["annual"][-1]
    previous = annual[latest["fy"] - 1]
    region = {row["fy"]: row for row in segments["annual_region"]}
    propositions = valuation["propositions"]
    price = valuation["price"]
    q3 = cumulative.get("2026-09-30")
    q3_prev = cumulative.get("2025-09-30")
    products = [
        row for row in segments["rows"]
        if row["period_end"] == latest["period_end"] and row["dimension"] == "按产品分类" and not row["subtotal"]
    ]
    subs = [
        row for row in segments["rows"]
        if row["period_end"] == latest["period_end"] and row["dimension"] == "按产品分类" and row["subtotal"]
    ]

    def roe(year: int):
        row = annual.get(year)
        prior = annual.get(year - 1)
        if row is None or prior is None or not row.get("parent_equity") or not prior.get("parent_equity"):
            return None
        average = (row["parent_equity"] + prior["parent_equity"]) / 2
        if not average:
            return None
        return row["parent_net_income"] / average

    def scenario_line(name: str) -> str:
        item = valuation["scenarios"].get(name)
        if not item or not item.get("result"):
            return f"| {name} | 未知 | 未知 | 未知 | 未知 |"
        result = item["result"]
        return f"| {name} | {pct(item['g'])} | {pct(item['g_term'])} | {pct(item['r'])} | {per_share_text(result['per_share'])} |"

    def margin(per_share, market):
        if per_share is None or not market:
            return "未知"
        return pct(per_share / market - 1)

    base = (valuation["scenarios"].get("基准") or {}).get("result") or {}
    a_close = (price.get("a") or {}).get("close")
    h_close = (price.get("h") or {}).get("close")
    fx = (price.get("fx") or {}).get("hkd_cny")
    h_cny = None if h_close is None or fx is None else h_close * fx
    overseas_now = region.get(latest["fy"])
    overseas_five = region.get(latest["fy"] - 5)
    overseas_prev = region.get(latest["fy"] - 1)
    history_rows = []
    for row in extract["annual"]:
        history_rows.append(
            f"| {row['fy']} | {money(row['revenue'])} | {pct(row.get('revenue_yoy'))} | {money(row['parent_net_income'])} | {pct(row.get('parent_net_income_yoy'))} | {pct(row.get('gross_margin'))} | {money(row['cfo'])} | {money(row['capex'])} | {money(row['simplified_cash'])} | {share_text(row['shares_end'])} |"
        )
    dividend_rows = []
    for row in valuation["dividends_per_10"]:
        dividend_rows.append(
            f"| {row['announce_date']} | {row['cash_per_10_shares']} | {row['ex_date']} | {row['register_date']} |"
        )
    product_rows = []
    for row in products:
        product_rows.append(f"| {row['name']} | {money(row['revenue'])} | {pct(row['revenue_share'])} | {pct(row['margin'])} |")
    sub_rows = []
    for row in subs:
        sub_rows.append(f"| {row['name']} | {money(row['revenue'])} | {pct(row['margin'])} |")
    region_rows = []
    for row in segments["annual_region"]:
        region_rows.append(
            f"| {row['fy']} | {row['domestic_name']} | {money(row['domestic_revenue'])} | {row['overseas_name']} | {money(row['overseas_revenue'])} | {pct(row['overseas_share'])} |"
        )
    source_lines = []
    for relative in [
        "02_原始资料/AKShare/sina_income.json",
        "02_原始资料/AKShare/sina_balance.json",
        "02_原始资料/AKShare/sina_cashflow.json",
        "02_原始资料/AKShare/segments.json",
        "02_原始资料/AKShare/dividends.json",
        "02_原始资料/AKShare/a_history.error.json",
        "02_原始资料/AKShare/hk_history.error.json",
        "02_原始资料/AKShare/a_history_tencent.json",
        "02_原始资料/AKShare/hk_history_tencent.json",
        "02_原始资料/AKShare/fx_hkd_safe.json",
        "02_原始资料/extract.json",
        "02_原始资料/segments.json",
        "02_原始资料/price.json",
        "08_估值/valuation.json",
    ]:
        if (ROOT / relative).exists():
            source_lines.append(f"- `{relative}`")
    q3_text = "未知"
    if q3 and q3_prev:
        q3_text = f"{money(q3['revenue'])}，同比 {pct(yoy(q3['revenue'], q3_prev['revenue']))}"
    a_text = "未知" if not price.get("a") else f"{price['a']['date']} 收盘 {price['a']['close']} 元"
    h_text = "未知" if not price.get("h") else f"{price['h']['date']} 收盘 {price['h']['close']} 港元"
    fx_text = "未知" if not price.get("fx") else f"{price['fx']['date']} {price['fx']['hkd_cny']} 人民币/港元"
    share_jump = None
    if 2023 in annual and 2024 in annual:
        share_jump = yoy(annual[2024]["shares_end"], annual[2023]["shares_end"])
    domestic_delta = None
    overseas_delta = None
    if overseas_now and overseas_prev:
        domestic_delta = overseas_now["domestic_revenue"] - overseas_prev["domestic_revenue"]
        overseas_delta = overseas_now["overseas_revenue"] - overseas_prev["overseas_revenue"]
    terminal = pct(base.get("terminal_weight"))
    statuses = "、".join(f"{name}{item['status']}" for name, item in propositions.items())

    write("Home.md", f"""---
type: dashboard
company: 美的集团
tickers: ["000333.SZ", "0300.HK"]
status: growing
evidence_level: medium
as_of: {AS_OF}
last_verified: {AS_OF}
related: ["导航首页", "一页投资摘要"]
next_action: "回链 2025 年报页码，并补现金分红总额"
---

# 美的集团

研究库从 [[导航首页]] 进入。本地研究台在 `美的集团/` 目录运行 `python3 scripts/dashboard_server.py --port 8772`，打开 http://127.0.0.1:8772/ 。

本库只供研究，不构成投资建议。
""")

    write("00_导航与规则/导航首页.md", fm(
        "dashboard", "美的集团", "medium", "growing",
        ["一页投资摘要", "核心投资命题", "三情景估值", "风险与证伪"],
        "回链 2025 年报页码，并补现金分红总额",
        f"""
> 一股一库：事实、命题、估值和证伪连在同一套双链里。数字来自本库已保存的原始文件。

研究基准日 {AS_OF}。最新完整财年 {latest['fy']}，最新已归档累计报告 2026-09-30。

## 驾驶舱

- [[一页投资摘要]] — 当前计算状态和未知项
- [[核心投资命题]] — 三条命题
- [[反方论证]] — 本库证据里最强的保留意见
- [[市场预期与预期差]] — 已登记价格和反向增速；一致预期未知
- [[三情景估值]] · [[反向估值]]
- [[风险与证伪]] · [[催化剂日历]]

## 商业认知

- [[商业模式]] · [[产品与业务]] · [[地区与渠道]]
- [[行业与竞争格局]] · [[护城河与定价权]]
- [[管理层与资本配置]] · [[增长驱动树]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]]
- [[家电与工业解决方案关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]] · [[数据口径说明]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

## 当前计算状态

{statuses}。基准每股价值 {per_share_text(base.get('per_share'))}。A 股 {a_text}。H 股 {h_text}。人工确认仍为未确认。

研究台：`python3 scripts/dashboard_server.py --port 8772`，然后打开 http://127.0.0.1:8772/ 。

> 本库仅供研究，不构成投资建议。
""",
    ))

    write("00_导航与规则/维护契约.md", fm(
        "governance", "维护契约", "high", "mature",
        ["导航首页", "页面索引", "来源索引", "判断变更记录"],
        "每季度执行一次勾稽",
        """
## 独立性

本库从已保存的定期报告口径和行情原件重建事实。不把同级其他库的页面、表格或结论当作证据。外部已知结论只有在本库重新找到来源并登记后才能使用。

## 角色边界

模型负责检索、拆解、计算、双链和提出问题。人负责确认长期假设、命题状态、管理层评价、估值参数和投资结论。

## 六类内容

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的品牌和竞争叙述是公司陈述，不是独立事实。

## 证据等级

- `high`：已与定期报告页码核对，并可重复计算
- `medium`：单一 AKShare 快照，或尚未与页码核对的收盘价
- `low`：研究者推断
- `unverified`：未回溯原文

## 命题闭环

每条命题记录支持证据、反对证据、验证指标、证伪条件、盈利影响和估值影响。自动状态只有待验证、部分验证、已证伪。已验证只由人工确认写入。重建页面时保留已经写上的人工确认。

## 财务与估值纪律

- 标明报告期、单位和口径。
- 经营现金流减资本开支称为合并简化剩余现金。
- 股价和估值倍数带日期。
- 估值包含悲观、基准、乐观和 A/H 两个反向结果。
- 每股价值和假设写在同一页。

## 更新流程

新资料入库 → 提取事实 → 更新指标 → 关联命题 → 检查证伪 → 判断盈利和估值影响 → 人工确认 → 追加 [[判断变更记录]]。

## 写作规范

短页面、密双链。链接只写文件名。不删除旧判断。未来事件写预期时间和来源。没有证据就写未知。
""",
    ))

    write("00_导航与规则/页面索引.md", fm(
        "index", "页面索引", "high", "growing",
        ["导航首页", "维护契约"],
        "每次新增页面后同步更新",
        """
## 00 导航与规则
[[导航首页]] · [[维护契约]] · [[页面索引]] · [[操作日志]]

## 01 投资驾驶舱
[[一页投资摘要]] · [[核心投资命题]] · [[反方论证]] · [[市场预期与预期差]] · [[研究待办]]

## 02 原始资料
[[原始资料索引]]

## 03 公司
[[商业模式]] · [[产品与业务]] · [[地区与渠道]] · [[管理层与资本配置]]

## 04 行业
[[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]

## 05 财务
[[财务质量总览]] · [[历史财务数据]] · [[预测与实际对照]]

## 06 行业插件
[[家电与工业解决方案关键指标]]

## 07 命题
[[命题一 海外收入]] · [[命题二 股东现金回报]] · [[命题三 增长中枢]]

## 08 估值
[[估值方法选择]] · [[三情景估值]] · [[反向估值]]

## 09 风险与催化剂
[[风险与证伪]] · [[催化剂日历]]

## 10 验证与跟踪
[[关键指标跟踪器]] · [[投资命题验证日志]] · [[财报更新记录]]

## 11 决策与复盘
[[初始研究备忘录]] · [[判断变更记录]]

## 12 来源库
[[来源索引]] · [[数据口径说明]]

## 13 模板
[[财报更新模板]] · [[投资命题模板]] · [[季度复盘模板]]
""",
    ))

    write("00_导航与规则/操作日志.md", fm(
        "log", "操作日志", "high", "growing",
        ["维护契约", "来源索引"],
        "下次更新时在表尾追加",
        f"""
| 日期 | 动作 | 结果 |
|---|---|---|
| {AS_OF} | 建立美的集团研究库 | 保存新浪三表、东财主营构成、分红明细。AKShare 日线失败，收盘价改存腾讯不复权日线。港元汇率来自 AKShare `currency_boc_safe`。页面由 `scripts/render_wiki.py` 生成。 |
""",
    ))

    write("01_投资驾驶舱/一页投资摘要.md", fm(
        "dashboard", "一页投资摘要", "medium", "growing",
        ["核心投资命题", "反方论证", "三情景估值", "风险与证伪"],
        "人工确认三条命题，并回链年报页码",
        f"""
> 研究摘要。交易建议不在本页。关键未知项见文末。

## 公司画像

- 证券：美的集团，000333.SZ，0300.HK
- {latest['fy']} 年营业收入：{money(latest['revenue'])}，同比 {pct(latest.get('revenue_yoy'))}。事实，medium，新浪合并利润表。
- {latest['fy']} 年归母净利润：{money(latest['parent_net_income'])}，同比 {pct(latest.get('parent_net_income_yoy'))}。事实，medium。
- {latest['fy']} 年经营现金流：{money(latest['cfo'])}。事实，medium。这不是自由现金流。
- 2026 年前三季度累计营业收入：{q3_text}。事实，medium。
- 期末总股本：{share_text(latest['shares_end'])}，日期 {latest['period_end']}。
- A 股：{a_text}。H 股：{h_text}。汇率：{fx_text}。

## 三条命题的计算状态

| 命题 | 计算状态 | 人工确认 |
|---|---|---|
| [[命题一 海外收入]] | {propositions['海外收入']['status']} | 未确认 |
| [[命题二 股东现金回报]] | {propositions['股东现金回报']['status']} | 未确认 |
| [[命题三 增长中枢]] | {propositions['增长中枢']['status']} | 未确认 |

## 估值

基准每股价值 {per_share_text(base.get('per_share'))}。相对 A 股收盘价的安全边际 {margin(base.get('per_share'), a_close)}。相对 H 股人民币价格的安全边际 {margin(base.get('per_share'), h_cny)}。终值占基准股权价值 {terminal}。假设和公式见 [[三情景估值]]。

## 未知项

1. 现金分红总额。分红明细只有每 10 股派息。
2. 2025 年报页码尚未回链，三表证据仍是 medium。
3. 一致预期、卖方给出的价格、第三方市场份额。
4. 2023 年到 2024 年股本增加对应的发行文件。
""",
    ))

    write("01_投资驾驶舱/核心投资命题.md", fm(
        "thesis", "核心投资命题", "medium", "growing",
        ["命题一 海外收入", "命题二 股东现金回报", "命题三 增长中枢"],
        "人工确认计算状态",
        f"""
三条命题只记录可从本库原件计算的问题。影响写推断，价格结论留在估值页并和假设放在一起。

| 命题 | 问题 | 计算状态 |
|---|---|---|
| [[命题一 海外收入]] | 海外或国外收入占比是否高于五年前，且最近一年仍在增长 | {propositions['海外收入']['status']} |
| [[命题二 股东现金回报]] | 现金分红比例和合并简化剩余现金是否同时过阈值 | {propositions['股东现金回报']['status']} |
| [[命题三 增长中枢]] | 最近三个完整财年的收入和归母净利润复合增速是否还在阈值上 | {propositions['增长中枢']['status']} |

40%、20% 和 5% 是研究阈值，属于假设。人可以改阈值，改完记入 [[判断变更记录]]。
""",
    ))

    write("01_投资驾驶舱/反方论证.md", fm(
        "thesis", "反方论证", "medium", "growing",
        ["命题一 海外收入", "命题二 股东现金回报", "三情景估值"],
        "年报页码核对后再决定是否加重这些保留意见",
        f"""
这些保留意见都来自本库已经算出的数。

1. 事实：{overseas_five['fy'] if overseas_five else '五年前'} 年海外口径占比 {pct(None if not overseas_five else overseas_five['overseas_share'])}，{latest['fy']} 年为 {pct(None if not overseas_now else overseas_now['overseas_share'])}。占比上升很窄。推断：地区结构没有出现一次跃迁。
2. 事实：{latest['fy']} 年商业及工业解决方案毛利率低于智能家居，见 [[产品与业务]]。推断：第二曲线还没有把集团毛利率抬上去。
3. 事实：现金分红总额未知，所以 [[命题二 股东现金回报]] 停在待验证。每 10 股派息很高，不能单独当成总额已经过 40%。
4. 推断：基准情景终值占比 {terminal}。显式期十年之后的假设权重大。
5. 事实：2024 年末股本相对 2023 年末变化 {pct(share_jump)}。原因尚未回链到发行或回购公告。
""",
    ))

    write("01_投资驾驶舱/市场预期与预期差.md", fm(
        "market", "市场预期与预期差", "medium", "growing",
        ["反向估值", "三情景估值"],
        "有一致预期原件后再填预期差",
        f"""
一致预期、卖方给出的价格没有入库来源，写未知。

已登记价格：

- A 股：{a_text}。来源见 [[来源索引]]。
- H 股：{h_text}。
- 港元中间价：{fx_text}。比较的是税前价格，不是换汇成交价。

在基准折现率和永续增长下，A 股收盘价隐含的显式增速是 {pct(valuation['reverse_growth'].get('a'))}，H 股对应 {pct(valuation['reverse_growth'].get('h'))}。这是模型输出，不是市场调查。无解或缺少输入时这里就是未知。详见 [[反向估值]]。
""",
    ))

    write("01_投资驾驶舱/研究待办.md", fm(
        "todo", "研究待办", "medium", "growing",
        ["来源索引", "命题二 股东现金回报"],
        "下载 2025 年报并核对三表",
        """
1. 用 2025 年年度报告页码核对营业收入、归母净利润、经营现金流。对上之后，相关行可以从 medium 改为 high。
2. 从分红实施公告取出现金分红总额，再重算 [[命题二 股东现金回报]]。
3. 回链 2024 年股本增加对应的发行文件。
4. 一致预期仍未知。没有原件就不填。
5. 2026 年报发布后，把最新完整财年从 2025 年往后滚。
""",
    ))

    write("02_原始资料/原始资料索引.md", fm(
        "source", "原始资料索引", "medium", "growing",
        ["来源索引", "数据口径说明"],
        "补上 2025 年年度报告 PDF",
        "已保存文件：\n\n" + "\n".join(source_lines),
    ))

    write("03_公司/商业模式.md", fm(
        "company", "商业模式", "medium", "growing",
        ["产品与业务", "地区与渠道", "财务质量总览"],
        "用年报正文核对分部名称",
        f"""
事实，medium：{latest['fy']} 年合并营业收入 {money(latest['revenue'])}，营业成本之后的毛利率 {pct(latest.get('gross_margin'))}，归母净利润 {money(latest['parent_net_income'])}。来源是新浪合并利润表快照。

事实，medium：同一年东财主营构成把收入分成智能家居业务、商业及工业解决方案和其他。名称以快照原文为准，见 [[产品与业务]]。

事实，medium：地区构成分成国内和{overseas_now['overseas_name'] if overseas_now else '海外'}。见 [[地区与渠道]]。

未知：经销、工程、电商各自的收入。快照里没有这组渠道。

公司陈述：年报里的品牌和战略表述还没有逐页登记，本页不引用。
""",
    ))

    write("03_公司/产品与业务.md", fm(
        "company", "产品与业务", "medium", "growing",
        ["商业模式", "家电与工业解决方案关键指标"],
        "与 2025 年报分部表核对",
        f"""
口径是 {latest['period_end']} 的累计主营构成，不是单季。证据等级 medium。其中项是商业及工业解决方案内部的拆分，不重复加进合计。

| 构成 | 收入 | 占比 | 毛利率 |
|---|---:|---:|---:|
{chr(10).join(product_rows)}

| 其中项 | 收入 | 毛利率 |
|---|---:|---:|
{chr(10).join(sub_rows)}

推断：智能家居仍是收入主体。商业及工业解决方案的毛利率低于智能家居。这个差距是快照里的毛利率字段，不是研究员另算的。
""",
    ))

    write("03_公司/地区与渠道.md", fm(
        "company", "地区与渠道", "medium", "growing",
        ["命题一 海外收入", "增长驱动树"],
        "核对国外与海外是否为同一地区口径",
        f"""
年度地区收入。2019 年这张快照没有 12 月 31 日的地区行，表中留空，不插值。2024 年起原文用「海外」，此前用「国外」。两边都是「国内」之外的那一行。

| 年份 | 国内名称 | 国内收入 | 境外名称 | 境外收入 | 境外占比 |
|---|---|---:|---|---:|---:|
{chr(10).join(region_rows)}

渠道：线上、线下、工程的拆分未知。

{latest['fy']} 年相对上一年，国内收入变化 {money(domestic_delta)}，境外收入变化 {money(overseas_delta)}。这是两年期末累计收入相减，单位仍是亿元口径下的差额。
""",
    ))

    write("03_公司/管理层与资本配置.md", fm(
        "company", "管理层与资本配置", "medium", "growing",
        ["命题二 股东现金回报", "历史财务数据"],
        "回链股本变动公告",
        f"""
管理层姓名、任期和薪酬未知。东财个股资料这次没有取到，错误记录在 `profile.error.json`。

事实，medium：期末股本 {share_text(annual[2023]['shares_end'])}（2023-12-31）、{share_text(annual[2024]['shares_end'])}（2024-12-31）、{share_text(latest['shares_end'])}（{latest['period_end']}）。2024 年相对 2023 年变化 {pct(share_jump)}。原因未知。

事实，medium：分红明细的单位是人民币元/10 股，进度都是实施。现金分红总额未知，因为没有登记日股本。

| 公告日 | 每10股派息 | 除权除息日 | 股权登记日 |
|---|---:|---|---|
{chr(10).join(dividend_rows)}

{latest['fy']} 年购建长期资产支付的现金 {money(latest['capex'])}，经营现金流 {money(latest['cfo'])}，合并简化剩余现金 {money(latest['simplified_cash'])}。
""",
    ))

    write("04_行业/行业与竞争格局.md", fm(
        "industry", "行业与竞争格局", "medium", "growing",
        ["产品与业务", "护城河与定价权"],
        "有独立来源后再写份额",
        f"""
第三方市场份额、竞争对手收入和价格带未知。

本库目前看得到的结构是公司自己的分部。{latest['fy']} 年智能家居、商业及工业解决方案和其他的收入见 [[产品与业务]]。国内与境外见 [[地区与渠道]]。

这些比例描述的是美的集团的收入结构，不是行业份额。
""",
    ))

    write("04_行业/护城河与定价权.md", fm(
        "industry", "护城河与定价权", "low", "growing",
        ["财务质量总览", "产品与业务"],
        "人工确认是否把毛利率和 ROE 写成护城河",
        f"""
可以计算的事实：

- {latest['fy']} 年毛利率 {pct(latest.get('gross_margin'))}。计算：毛利 / 营业收入。
- {latest['fy']} 年归母净利润 / 平均归母权益 {pct(roe(latest['fy']))}。平均权益用 {latest['fy'] - 1} 与 {latest['fy']} 年末归母权益。

未知：提价幅度、成本转嫁和品牌溢价的独立证据。

护城河判断留给人工确认。本页不从其他公司库搬结论。
""",
    ))

    write("04_行业/增长驱动树.md", fm(
        "industry", "增长驱动树", "medium", "growing",
        ["地区与渠道", "命题三 增长中枢"],
        "有量价拆分后再往下分",
        f"""
{latest['fy']} 年营业收入同比 {pct(latest.get('revenue_yoy'))}。事实，medium。

同一年地区差额：国内 {money(domestic_delta)}，境外 {money(overseas_delta)}。两年的地区收入都来自东财主营构成。

未知：销量、均价、品类内部的贡献。快照没有这三列。

利润侧见 [[命题三 增长中枢]]。归母净利润同比 {pct(latest.get('parent_net_income_yoy'))}。
""",
    ))

    conversion = None if not latest.get("parent_net_income") else latest["cfo"] / latest["parent_net_income"]
    write("05_财务/财务质量总览.md", fm(
        "financial", "财务质量总览", "medium", "growing",
        ["历史财务数据", "数据口径说明"],
        "用年报页码把 2025 年三表升到 high",
        f"""
最新完整财年 {latest['period_end']}。金额是合并报表人民币。

| 项目 | 数值 | 标签 |
|---|---:|---|
| 营业收入 | {money(latest['revenue'])} | 事实 |
| 毛利率 | {pct(latest.get('gross_margin'))} | 计算 |
| 营业利润 | {money(latest['operating_income'])} | 事实 |
| 归母净利润 | {money(latest['parent_net_income'])} | 事实 |
| 经营现金流 | {money(latest['cfo'])} | 事实 |
| 资本开支 | {money(latest['capex'])} | 事实 |
| 合并简化剩余现金 | {money(latest['simplified_cash'])} | 计算 |
| 经营现金流 / 归母净利润 | {pct(conversion)} | 计算 |
| 归母净利润 / 平均归母权益 | {pct(roe(latest['fy']))} | 计算 |
| 净现金 | {money(latest['net_cash'])} | 计算 |
| 资产负债勾稽差 | {money(latest['balance_gap'])} | 计算 |

净现金 = 货币资金 + 交易性金融资产 − 短期借款 − 一年内到期的非流动负债 − 长期借款 − 应付债券。2021 和 2020 年应付债券为空，那两年净现金保持为空。

2026 年前三季度累计收入 {q3_text}。累计数不是单季。
""",
    ))

    write("05_财务/历史财务数据.md", fm(
        "financial", "历史财务数据", "medium", "growing",
        ["财务质量总览", "数据口径说明"],
        "新财年归档后追加一行",
        f"""
单位见各列。同比在上一年不是正数时为空。合并简化剩余现金 = 经营现金流 − 购建长期资产支付的现金。

| 年份 | 营业收入 | 同比 | 归母净利润 | 同比 | 毛利率 | 经营现金流 | 资本开支 | 合并简化剩余现金 | 期末股本 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(history_rows)}

{latest['fy']} 年营业收入 {money(latest['revenue'])}，归母净利润 {money(latest['parent_net_income'])}，经营现金流 {money(latest['cfo'])}。
""",
    ))

    write("05_财务/预测与实际对照.md", fm(
        "financial", "预测与实际对照", "medium", "growing",
        ["财报更新记录", "研究待办"],
        "登记第一条预测后再填实际",
        """
尚无已登记预测。本表保持空白，不用事后数字倒填当初的预测。

| 预测日 | 报告期 | 指标 | 预测 | 实际 | 来源 |
|---|---|---|---|---|---|
|  |  |  |  |  |  |
""",
    ))

    write("06_行业插件/家电与工业解决方案关键指标.md", fm(
        "plugin", "家电与工业解决方案关键指标", "medium", "growing",
        ["产品与业务", "关键指标跟踪器"],
        "半年报和年报各留一行",
        f"""
指标用公司披露的分部名，不另造品类。

| 指标 | {latest['fy']} | 来源 |
|---|---:|---|
| 智能家居收入 | {money(next(row['revenue'] for row in products if row['name'] == '智能家居业务'))} | 主营构成 |
| 智能家居毛利率 | {pct(next(row['margin'] for row in products if row['name'] == '智能家居业务'))} | 主营构成 |
| 商业及工业解决方案收入 | {money(next(row['revenue'] for row in products if row['name'] == '商业及工业解决方案'))} | 主营构成 |
| 商业及工业解决方案毛利率 | {pct(next(row['margin'] for row in products if row['name'] == '商业及工业解决方案'))} | 主营构成 |
| 境外收入占比 | {pct(overseas_now['overseas_share'])} | 主营构成，名称是{overseas_now['overseas_name']} |

产能、销量和均价未知。
""",
    ))

    overseas = propositions["海外收入"]
    write("07_命题/命题一 海外收入.md", fm(
        "thesis", "命题一 海外收入", "medium", "growing",
        ["地区与渠道", "核心投资命题"],
        "人工确认计算状态",
        f"""
## 主张

境外收入占比高于五年前，并且最近一个完整财年的境外收入仍同比增长。

## 计算状态

{overseas['status']}

人工确认：未确认

## 支持证据

事实：{overseas['latest_fy']} 年原文名称「{overseas['latest_label']}」，占比 {pct(overseas['share_latest'])}，收入同比 {pct(overseas['revenue_yoy'])}。五年前原文名称「{overseas['five_year_label']}」，占比 {pct(overseas['share_five_years_prior'])}。

## 反对证据

推断：占比上升很窄，见 [[反方论证]]。2019 年地区行缺失，五年比较用的是 {overseas['latest_fy'] - 5} 年，不是插值。

## 验证指标

年度境外收入、境外占比、占比的五年差、最近一年收入同比。

## 证伪条件

占比连续两个完整财年下降，或最近一年境外收入同比为负。

## 盈利与估值影响

推断：境外收入若转负，[[命题三 增长中枢]] 的收入复合会下调。价格结论只出现在 [[三情景估值]]。
""",
    ))

    payout = propositions["股东现金回报"]
    write("07_命题/命题二 股东现金回报.md", fm(
        "thesis", "命题二 股东现金回报", "medium", "growing",
        ["管理层与资本配置", "核心投资命题"],
        "补现金分红总额后重算",
        f"""
## 主张

最近三个完整财年，每年现金分红占归母净利润都不低于 40%，且三年合并简化剩余现金都为正。40% 和证伪用的 20% 是假设。

## 计算状态

{payout['status']}

人工确认：未确认

## 支持证据

事实：{latest['fy']}、{latest['fy'] - 1}、{latest['fy'] - 2} 年合并简化剩余现金分别为 {money(annual[latest['fy']]['simplified_cash'])}、{money(annual[latest['fy'] - 1]['simplified_cash'])}、{money(annual[latest['fy'] - 2]['simplified_cash'])}。每 10 股派息见 [[管理层与资本配置]]。

## 反对证据

事实：{payout['reason']}。因此分红比例无法计算，本命题不能标成部分验证。

## 验证指标

现金分红总额、归母净利润、分红比例、合并简化剩余现金。

## 证伪条件

最近两个完整财年分红比例都低于 20%，或合并简化剩余现金连续两年为负。后一条现在没有触发。

## 盈利与估值影响

推断：分红总额若显著低于 40%，股东回报的现金部分要改写。估值模型用的是合并简化剩余现金，不直接用分红。
""",
    ))

    growth = propositions["增长中枢"]
    write("07_命题/命题三 增长中枢.md", fm(
        "thesis", "命题三 增长中枢", "medium", "growing",
        ["增长驱动树", "核心投资命题"],
        "人工确认计算状态",
        f"""
## 主张

最近三个完整财年的收入复合增速不低于 5%，且同期归母净利润复合增速不低于 0。5% 是假设。

## 计算状态

{growth['status']}

人工确认：未确认

## 支持证据

事实加计算：{growth['latest_fy']} 相对 {growth['latest_fy'] - 2}，收入复合 {pct(growth['revenue_cagr_3y'])}，归母净利润复合 {pct(growth['parent_net_income_cagr_3y'])}。复合用两年间隔，对应三个完整财年的端点。

## 反对证据

推断：复合增速没有说明增长来自国内还是境外。地区差额见 [[增长驱动树]]。

## 验证指标

三个完整财年的收入复合、归母净利润复合、最近两年的收入同比。

## 证伪条件

最近两个完整财年营业收入同比都为负。

## 盈利与估值影响

推断：收入复合若跌破 5%，基准情景里由历史现金增速夹出来的 g 也会更低。价格结论只出现在 [[三情景估值]]。
""",
    ))

    scenario_table = "\n".join(scenario_line(name) for name in ("悲观", "基准", "乐观"))
    write("08_估值/估值方法选择.md", fm(
        "valuation", "估值方法选择", "medium", "growing",
        ["三情景估值", "数据口径说明"],
        "人工确认折现率和永续增长",
        f"""
主方法是 10 年显式期的股权现金流模型。基期 C0 是 {latest['fy']} 年合并简化剩余现金 {money(valuation['c0'])}，不是自由现金流这个名称。

股权价值 = 显式期现值 + 终值现值 + 净现金。净现金 {money(valuation['net_cash'])}。每股价值的分母是 {latest['period_end']} 总股本 {share_text(valuation['shares_end'])}。

折现率是研究要求，属于假设，不是已核验的加权平均资本成本。最近五个完整财年的四年现金复合增速是 {pct(valuation['cash_cagr_5y'])}。情景增速由这个复合按既定夹紧规则得出。

A 股和 H 股共用这一每股价值，再各自和本币价格比较。
""",
    ))

    write("08_估值/三情景估值.md", fm(
        "valuation", "三情景估值", "medium", "growing",
        ["估值方法选择", "反向估值"],
        "人工确认三组假设",
        f"""
C0、净现金和股本见 [[估值方法选择]]。下表的增速、永续增长和折现率都是假设。

| 情景 | 显式增速 | 永续增长 | 折现率 | 每股价值 |
|---|---:|---:|---:|---:|
{scenario_table}

基准终值占比 {terminal}。A 股安全边际 {margin(base.get('per_share'), a_close)}，价格 {a_text}。H 股安全边际 {margin(base.get('per_share'), h_cny)}，H 股人民币价格由 {h_text} 乘以 {fx_text} 得到。

安全边际 = 每股价值 / 价格 − 1。价格缺失时为未知。
""",
    ))

    write("08_估值/反向估值.md", fm(
        "valuation", "反向估值", "medium", "growing",
        ["市场预期与预期差", "三情景估值"],
        "行情更新后重跑反向估值",
        f"""
反向估值固定基准情景的折现率和永续增长，在显式增速 −20% 到 25% 之间求解，使股权价值等于对应市值。

A 股市值 = {a_text} × {share_text(valuation['shares_end'])}。隐含显式增速 {pct(valuation['reverse_growth'].get('a'))}。

H 股比较用全股本乘以 H 股人民币价格。隐含显式增速 {pct(valuation['reverse_growth'].get('h'))}。这是在问：如果整个公司都按 H 股价格计价，模型要什么样的增速。它不是只给 H 股股本定价。

区间内无解或输入缺失时，结果写未知。
""",
    ))

    write("09_风险与催化剂/风险与证伪.md", fm(
        "risk", "风险与证伪", "medium", "growing",
        ["命题一 海外收入", "命题二 股东现金回报", "命题三 增长中枢"],
        "新财报归档时逐条重算",
        f"""
| 风险 | 会碰到的命题 | 现在的证据 |
|---|---|---|
| 境外收入同比转负，或占比连降两年 | [[命题一 海外收入]] | 最近一年同比 {pct(overseas['revenue_yoy'])}，尚未触发 |
| 分红比例两年低于 20%，或简化剩余现金两年为负 | [[命题二 股东现金回报]] | 总额未知；现金连续两年为负尚未触发 |
| 收入同比连续两年为负 | [[命题三 增长中枢]] | {latest['fy']} 年收入同比 {pct(latest.get('revenue_yoy'))} |
| 终值权重过高 | [[三情景估值]] | 基准终值占比 {terminal} |
| 页码未核对 | 全部财务页 | 证据等级仍是 medium |

第三方竞争失利没有独立来源，不写成已经发生的事实。
""",
    ))

    catalysts = []
    for row in valuation["dividends_per_10"][:4]:
        catalysts.append(f"| {row['ex_date']} | 除权除息，每10股 {row['cash_per_10_shares']} 元 | 已发生 | dividends.json |")
    write("09_风险与催化剂/催化剂日历.md", fm(
        "calendar", "催化剂日历", "medium", "growing",
        ["财报更新记录", "研究待办"],
        "下一次财报日期有公告后再登记",
        f"""
下一次定期报告的发布时间未知。下表只登记已经出现在原件里的日期。

| 日期 | 事项 | 状态 | 来源 |
|---|---|---|---|
| 2026-03-31 | 2025 年年度报告公告 | 已发生 | annual_index.json |
| 2026-04-30 | 2026 年一季度报告公告 | 已发生 | latest_index.json |
| 2026-08-29 | 2026 年半年度报告公告 | 已发生 | latest_index.json |
| 2026-10-30 | 2026 年三季度报告公告 | 已发生 | latest_index.json |
{chr(10).join(catalysts)}
""",
    ))

    write("10_验证与跟踪/关键指标跟踪器.md", fm(
        "tracker", "关键指标跟踪器", "medium", "growing",
        ["家电与工业解决方案关键指标", "投资命题验证日志"],
        "2026 年报发布后追加一列",
        f"""
| 指标 | 最新值 | 日期 | 服务的命题 |
|---|---:|---|---|
| 境外收入占比 | {pct(overseas['share_latest'])} | {overseas['latest_fy']}-12-31 | [[命题一 海外收入]] |
| 境外收入同比 | {pct(overseas['revenue_yoy'])} | {overseas['latest_fy']} | [[命题一 海外收入]] |
| 合并简化剩余现金 | {money(latest['simplified_cash'])} | {latest['period_end']} | [[命题二 股东现金回报]] |
| 现金分红总额 | 未知 |  | [[命题二 股东现金回报]] |
| 收入三年复合 | {pct(growth['revenue_cagr_3y'])} | {growth['latest_fy']} | [[命题三 增长中枢]] |
| 归母净利润三年复合 | {pct(growth['parent_net_income_cagr_3y'])} | {growth['latest_fy']} | [[命题三 增长中枢]] |
""",
    ))

    write("10_验证与跟踪/投资命题验证日志.md", fm(
        "log", "投资命题验证日志", "medium", "growing",
        ["核心投资命题", "判断变更记录"],
        "人工确认后追加一行",
        f"""
| 日期 | 命题 | 计算状态 | 说明 |
|---|---|---|---|
| {AS_OF} | 海外收入 | {overseas['status']} | 占比高于五年前且收入同比为正 |
| {AS_OF} | 股东现金回报 | {payout['status']} | 现金分红总额未知 |
| {AS_OF} | 增长中枢 | {growth['status']} | 收入复合与归母净利润复合过阈值 |
""",
    ))

    write("10_验证与跟踪/财报更新记录.md", fm(
        "log", "财报更新记录", "medium", "growing",
        ["历史财务数据", "预测与实际对照"],
        "下次定期报告入库时追加",
        f"""
| 日期 | 纳入的报告 | 动作 |
|---|---|---|
| {AS_OF} | 2016 至 {latest['fy']} 年报，以及截至 2026-09-30 的累计季报 | 从新浪三表快照抽取。最新完整财年为 {latest['fy']}。2026 年年报尚未归档。 |
""",
    ))

    write("11_决策与复盘/初始研究备忘录.md", fm(
        "memo", "初始研究备忘录", "medium", "growing",
        ["一页投资摘要", "判断变更记录"],
        "人工确认后再改状态",
        f"""
日期 {AS_OF}。这是建库时的计算底稿，不是交易结论。

计算状态：海外收入 {overseas['status']}，股东现金回报 {payout['status']}，增长中枢 {growth['status']}。

基准每股价值 {per_share_text(base.get('per_share'))}。A 股安全边际 {margin(base.get('per_share'), a_close)}，H 股安全边际 {margin(base.get('per_share'), h_cny)}。

人工确认：未确认

未知项沿用 [[研究待办]]。
""",
    ))

    write("11_决策与复盘/判断变更记录.md", fm(
        "log", "判断变更记录", "high", "growing",
        ["初始研究备忘录", "投资命题验证日志"],
        "第一次人工改判时追加",
        f"""
旧判断不删除。建库日 {AS_OF} 尚无人工改判。

| 日期 | 页面 | 原判断 | 新判断 | 原因 |
|---|---|---|---|---|
| {AS_OF} | [[初始研究备忘录]] | 无 | 建立计算底稿 | 首次入库 |
""",
    ))

    write("12_来源库/来源索引.md", fm(
        "source", "来源索引", "medium", "growing",
        ["原始资料索引", "数据口径说明"],
        "补年报 PDF 页码",
        f"""
| 编号 | 文件 | 用途 | 证据 |
|---|---|---|---|
| FS-IS | `02_原始资料/AKShare/sina_income.json` | 合并利润表 | medium |
| FS-BS | `02_原始资料/AKShare/sina_balance.json` | 合并资产负债表 | medium |
| FS-CF | `02_原始资料/AKShare/sina_cashflow.json` | 合并现金流量表 | medium |
| SEG | `02_原始资料/AKShare/segments.json` | 主营构成 | medium |
| DIV | `02_原始资料/AKShare/dividends.json` | 每10股派息 | medium |
| PX-A-ERR | `02_原始资料/AKShare/a_history.error.json` | AKShare A 股日线失败记录 | 失败记录 |
| PX-H-ERR | `02_原始资料/AKShare/hk_history.error.json` | AKShare H 股日线失败记录 | 失败记录 |
| PX-A | `02_原始资料/AKShare/a_history_tencent.json` | A 股不复权收盘，{a_text} | medium |
| PX-H | `02_原始资料/AKShare/hk_history_tencent.json` | H 股不复权收盘，{h_text} | medium |
| FX | `02_原始资料/AKShare/fx_hkd_safe.json` | 港元牌价，{fx_text} | medium |

公告索引在 `annual_index.json` 和 `latest_index.json`。定期报告 PDF 尚未下载。
""",
    ))

    write("12_来源库/数据口径说明.md", fm(
        "methodology", "数据口径说明", "high", "mature",
        ["来源索引", "财务质量总览", "三情景估值"],
        "新增口径时追加，不改旧定义",
        """
- 金额默认亿元人民币。抽取文件里的原始单位是人民币元。每股用人民币元。H 股价格另标港元。
- 年度取报告日 12 月 31 日，自 2016 年至最新完整财年。单季由累计差分。资产负债表用期末余额。
- TTM = 上年年报 + 本期累计 − 去年同期，只加总流量。
- 缺失保持为空。值为明确 0 才按 0。负的对比基数不算普通同比。
- 毛利 = 营业收入 − 营业成本。
- 合并简化剩余现金 = 经营现金流 − 购建固定资产、无形资产和其他长期资产支付的现金的绝对值。不称为自由现金流。
- 净现金 = 货币资金 + 交易性金融资产 − 短期借款 − 一年内到期的非流动负债 − 长期借款 − 应付债券。任一减项或交易性金融资产缺失，则净现金为空。其他流动资产和长期股权投资不计入。
- 每股价值使用期末总股本，字段是「实收资本(或股本)」。不预支回购注销。
- 主营构成的季报日期按累计披露使用，不减成单季。
- 「国外」和「海外」都记为境外收入，并保留原文名称。
- 每 10 股派息不乘股本去估算分红总额。
- 行情取不晚于 2026-12-04 的最后一条不复权收盘。港元牌价若大于 10，视为每 100 港元的报价并除以 100。
- A 股反向市值 = A 股收盘价 × 总股本。H 股反向市值 = H 股收盘价 × 人民币/港元 × 总股本。
- 折现率必须大于永续增长，否则该情景无输出。
""",
    ))

    write("13_模板/财报更新模板.md", fm(
        "template", "财报更新模板", "high", "mature",
        ["财报更新记录", "维护契约"],
        "下次财报沿此模板追加",
        """
1. 把新的原始响应存进 `02_原始资料/AKShare/`，已有文件不覆盖。
2. 重跑抽取、估值和页面。
3. 在 [[财报更新记录]] 追加一行。
4. 重算三条命题。状态变化写入 [[投资命题验证日志]] 和 [[判断变更记录]]。
5. 没有页码核对的数字保持 medium。
""",
    ))

    write("13_模板/投资命题模板.md", fm(
        "template", "投资命题模板", "high", "mature",
        ["核心投资命题", "维护契约"],
        "新命题按此八段写",
        """
## 主张

## 计算状态

人工确认：未确认

## 支持证据

## 反对证据

## 验证指标

## 证伪条件

## 盈利与估值影响

影响写推断。价格结论和假设写在同一页。
""",
    ))

    write("13_模板/季度复盘模板.md", fm(
        "template", "季度复盘模板", "high", "mature",
        ["财报更新模板", "判断变更记录"],
        "下一季复盘时复制",
        """
- 报告期：
- 收入、归母净利润、经营现金流相对上一年同期：
- 三条命题哪一条被碰到：
- 证伪条件是否触发：
- 估值假设是否改动：
- 仍未知：
""",
    ))
    print("wiki pages written")


if __name__ == "__main__":
    main()
