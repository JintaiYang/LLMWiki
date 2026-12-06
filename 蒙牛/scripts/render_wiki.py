"""用 extract 和 valuation 写页面。叙述只引用已入库年报页码。"""
from pathlib import Path
import json

import common
import propositions

ROOT = Path(__file__).resolve().parents[1]
COMPANY = common.COMPANY
TICKER = common.TICKER
AS_OF = "2026-12-06"


def load():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    return extract, valuation, propositions.proposition_status(extract)


def yi(value):
    text = common.yuan_to_yi(value)
    return "—" if text is None else text


def money(value):
    text = yi(value)
    return text if text == "—" else f"{text} 亿元"


def pct(value):
    text = common.pct(value)
    return "—" if text is None else f"{text}%"


def ratio(part, whole):
    if part is None or whole is None or whole <= 0:
        return None
    return part / whole


def shares_yi(value):
    if value is None:
        return "—"
    quant = (common.Decimal(str(value)) / common.Decimal("100000000")).quantize(common.Decimal("0.01"), rounding=common.ROUND_HALF_UP)
    return format(quant, "f")


def page(kind, body, related, nxt, status="growing", evidence="high"):
    related_text = ", ".join(related)
    return f"""---
type: {kind}
company: {COMPANY}
ticker: {TICKER}
status: {status}
evidence_level: {evidence}
as_of: {AS_OF}
last_verified: {AS_OF}
related: [{related_text}]
next_action: "{nxt}"
---

{body.rstrip()}
"""


def write(relative, text):
    path = ROOT / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n")


def row(extract, period):
    return extract["annual"].get(period) or {}


def seg_line(extract, period, name):
    for line in (extract.get("segments") or {}).get(period, {}).get("lines") or []:
        if line["name"] == name:
            return line
    return None


def annual_table(extract):
    lines = ["| 年份 | 营业额 | 毛利率 | 销售费用率 | 股东应占溢利 | 应占联营 | 经营现金流 | 简化股东现金 | 已付股息 |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for period in sorted(extract["annual"]):
        item = extract["annual"][period]
        lines.append("| {year} | {rev} | {gm} | {sell} | {parent} | {assoc} | {cfo} | {cash} | {div} |".format(
            year=period[:4],
            rev=yi(item.get("revenue")),
            gm=pct(ratio(item.get("gross_profit"), item.get("revenue"))),
            sell=pct(ratio(item.get("selling"), item.get("revenue"))),
            parent=yi(item.get("net_income_parent")),
            assoc=yi(item.get("associate")),
            cfo=yi(item.get("cfo")),
            cash=yi(item.get("owner_cash")),
            div=yi(item.get("dividend")),
        ))
    return "\n".join(lines)


def render():
    extract, valuation, status = load()
    latest = extract["latest_annual"]
    current = row(extract, latest)
    prior = row(extract, "20241231")
    y2023 = row(extract, "20231231")
    y2022 = row(extract, "20221231")
    price = extract.get("price") or {}
    fx = extract.get("fx") or {}
    close = price.get("close")
    fx_rate = fx.get("cny_per_hkd")
    price_cny = None if close is None or fx_rate is None else close * fx_rate
    base = valuation["scenarios"]["base"]
    bear = valuation["scenarios"]["pessimistic"]
    bull = valuation["scenarios"]["optimistic"]
    milk_2025 = seg_line(extract, "20251231", "液态奶")
    milk_2024 = seg_line(extract, "20241231", "液态奶")
    milk_2023 = seg_line(extract, "20231231", "液态奶")

    def scenario_row(label, item):
        return f"| {label} | {pct(item['g'])} | {pct(item['g_term'])} | {pct(item['r'])} | {common.yuan_per_share(item['per_share']) or '—'} | {common.yuan_per_share(item['pe_value']) or '—'} | {pct(item['margin'])} |"

    write("Home.md", page("dashboard", f"""
# 蒙牛乳业

研究台：在 `蒙牛/` 目录运行 `python3 scripts/dashboard_server.py --port 8775`，打开 http://127.0.0.1:8775/ 。

入口见 [[导航首页]]。本库仅供研究，不写买入、卖出或仓位。
""", ["导航首页"], "打开研究台核对 2025 年收入"))

    write("00_导航与规则/导航首页.md", page("dashboard", f"""
# 蒙牛乳业

> 港股乳业，一股一库。三表来自本库东方财富快照，分部收入来自已入库年报附注。记账货币是人民币，股价是港币。

## 驾驶舱

- [[一页投资摘要]]
- [[核心投资命题]]
- [[反方论证]]
- [[市场预期与预期差]]
- [[三情景估值]] · [[反向估值]]
- [[风险与证伪]] · [[催化剂日历]]

## 商业认知

- [[商业模式]] · [[产品与价格带]] · [[渠道结构]]
- [[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]
- [[管理层与资本配置]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]] · [[事实底账]]
- [[乳业关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]] · [[数据口径说明]]
- [[初始研究备忘录]] · [[判断变更记录]]
""", ["一页投资摘要", "事实底账", "三情景估值"], "每季更新后回到本页"))

    write("00_导航与规则/维护契约.md", page("governance", """
# 维护契约

本库从公开披露重新取数。不读取、不改写其他公司库的页面、数字和结论。

LLM 负责检索、拆解、计算、双链和提问。人确认长期假设、命题状态、管理层评价、估值参数和投资结论。脚本写出的命题状态都标「机械状态，待人确认」。

每条陈述标成：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的品牌、份额和竞争叙述是公司陈述。

证据等级：`high` 是已入库定期报告或可通过勾稽重复计算的三表；`medium` 是带日期的收盘价和汇率；`low` 是推断；`unverified` 是没有回到原文。

命题要有支持证据、反对证据、验证指标、证伪条件和盈利、估值影响。状态只使用：待验证、部分验证、已验证、已证伪、已失效。

不把经营现金流或简化股东现金叫成自由现金流。没有行情日期和汇率日期，就不算人民币市值。目标价必须和假设写在一起。页面不写买入、卖出或仓位。

更新顺序：新资料入库，提取事实，更新指标，对照命题，检查证伪，再写入 [[判断变更记录]]。旧判断不删。没有证据就写未知。
""", ["导航首页", "判断变更记录"], "每季做一次健康检查", status="mature"))

    write("01_投资驾驶舱/一页投资摘要.md", page("dashboard", f"""
# 一页投资摘要

中国蒙牛乳业有限公司（`02319.HK`）。研究基准日 {AS_OF}。最新完整财年是 2025 年。2026 年中期已经入库，2026 年年报还没有。

事实。2025 年营业额 {money(current.get('revenue'))}，同比下降。年报财务回顾写的是 822.449 亿元、下降 7.3%。股东应占溢利 {money(current.get('net_income_parent'))}，经营现金流 {money(current.get('cfo'))}，简化股东现金 {money(current.get('owner_cash'))}，融资活动已付股息 {money(current.get('dividend'))}。毛利率 {pct(ratio(current.get('gross_profit'), current.get('revenue')))}，销售及分销费用率 {pct(ratio(current.get('selling'), current.get('revenue')))}。来源见 [[事实底账]] 和 [MENGNIU-2025AR p.53]。

事实。液态奶对外收入从 2023 年 {money(milk_2023['revenue']) if milk_2023 else '—'} 降到 2024 年 {money(milk_2024['revenue']) if milk_2024 else '—'}，再降到 2025 年 {money(milk_2025['revenue']) if milk_2025 else '—'}。命题一的机械状态是{status['prop1']['status']}。奶酪、冰淇淋和奶粉要分开看，命题二仍是{status['prop2']['status']}，因为 2020 年奶酪还没有单独成行。命题三的机械状态是{status['prop3']['status']}。

行情。{price.get('date')} 不复权收盘价 {close} 港币。同日中国货币网 HKD/CNY 中间价 {fx_rate}。折成人民币约 {common.yuan_per_share(price_cny)} 元。人民币市值 {money(valuation.get('market_cap'))}，用的是行情日总股本 {shares_yi(price.get('issued_shares'))} 亿股。

假设。基准情景折现简化股东现金，每股 {common.yuan_per_share(base.get('per_share')) or '—'} 元人民币。这不是目标价。反向增速是 {pct(valuation['reverse'].get('g'))}，含义见 [[反向估值]]。

一致预期：未知。本库没有落盘的卖方预测。
""", ["事实底账", "核心投资命题", "三情景估值"], "人确认三条命题的状态", evidence="high"))

    write("01_投资驾驶舱/核心投资命题.md", page("thesis", f"""
# 核心投资命题

三条命题都按乳业的产品结构和港股披露来设，不沿用白酒的品牌提价框架。

1. [[命题一 液态奶基本盘]]。机械状态：{status['prop1']['status']}，待人确认。
2. [[命题二 冰淇淋奶粉与奶酪]]。机械状态：{status['prop2']['status']}，待人确认。
3. [[命题三 利润到现金]]。机械状态：{status['prop3']['status']}，待人确认。

液态奶仍占 2025 年营业额的 {pct(ratio(milk_2025['revenue'], current.get('revenue')) if milk_2025 else None)}。冰淇淋、奶粉、奶酪合计还没有大到能单独决定公司收入方向。原奶价格、销售费用率和联营损益，是利润表上和白酒最不一样的三行。
""", ["命题一 液态奶基本盘", "命题二 冰淇淋奶粉与奶酪", "命题三 利润到现金"], "人确认机械状态"))

    write("01_投资驾驶舱/反方论证.md", page("thesis", f"""
# 反方论证

事实。公司营业额在 2023 年 {money(y2023.get('revenue'))} 见顶，2024 年 {money(prior.get('revenue'))}，2025 年 {money(current.get('revenue'))}。液态奶连续两年下降，见 [[命题一 液态奶基本盘]]。

事实。股东应占溢利 2022 年 {money(y2022.get('net_income_parent'))}，2024 年 {money(prior.get('net_income_parent'))}，2025 年 {money(current.get('net_income_parent'))}。2025 年仍明显低于 2022 年。2024 年奶粉分部业绩为亏损 46.377 亿元，同年该分部在损益表确认的减值损失为 46.614 亿元。[MENGNIU-2025AR p.212] [MENGNIU-2025AR p.213]

事实。应占联营公司溢利 2024 年 {money(prior.get('associate'))}，2025 年 {money(current.get('associate'))}。销售及分销费用率 2025 年仍有 {pct(ratio(current.get('selling'), current.get('revenue')))}，没有随收入下降同步下降。

推断。如果液态奶收入继续下降，而销售费用率和联营亏损不收敛，2025 年的利润恢复不一定能回到 2022 年的水平。反向估值在基准折现率 9%、永续增长 2% 下，对应的是简化股东现金每年下降约 3.6%。见 [[反向估值]]。

未知。第三方口径的全行业份额、原奶的具体收购价、经销商数量。
""", ["命题一 液态奶基本盘", "反向估值"], "核对 2026 年中期液态奶是否继续下降"))

    write("01_投资驾驶舱/市场预期与预期差.md", page("expectation", f"""
# 市场预期与预期差

外部预测：未知。本库没有落盘的一致预期。

模型隐含，不是卖方预测。把 {price.get('date')} 的人民币市值放进基准折现率和永续增长，解出的简化股东现金增速是 {pct(valuation['reverse'].get('g'))}。基准情景自己用的增速是 {pct(base.get('g'))}，来自过去四年简化股东现金的复合增速，并限制在 -2% 到 6%。两个增速不是一回事：前者是价格倒推，后者是历史假设。

事实。2025 年基本每股盈利 {current.get('eps_basic')} 元。按 {common.yuan_per_share(price_cny)} 元人民币的收盘价，静态市盈率远高于本库假设的 16 倍。原因是股东应占溢利 {money(current.get('net_income_parent'))}，而经营现金流有 {money(current.get('cfo'))}。用市盈率参照去比较现金流折现，会把减值、联营亏损和现金回收混在一起。
""", ["反向估值", "事实底账"], "有落盘一致预期后再写预期差", evidence="medium"))

    write("01_投资驾驶舱/研究待办.md", page("todo", """
# 研究待办

- 在联营附注里核对联营公司名单和亏损来源。本页还没有把「应占联营公司溢利」对应到具体公司。
- 找原奶采购价格的原句和单位。年报只写了价格下降，没有写出单价。
- 找经销商数量或终端数量的原句。财务回顾写了数百万个终端，那是公司陈述。
- 人确认三条命题的机械状态。
""", ["乳业关键指标"], "核对联营附注里的主体名称"))

    write("05_财务/事实底账.md", page("fact", f"""
# 事实底账

金额是人民币元，展示成亿元、一位小数。勾稽用原始元。最新完整财年 {latest}。

| 项目 | 2025 | 2024 | 来源 |
|---|---:|---:|---|
| 营业额 | {yi(current.get('revenue'))} | {yi(prior.get('revenue'))} | 三表快照；年报 [MENGNIU-2025AR p.53] 写 822.449 / 886.748 亿元 |
| 毛利 | {yi(current.get('gross_profit'))} | {yi(prior.get('gross_profit'))} | 三表快照，毛利为报表原值 |
| 毛利率 | {pct(ratio(current.get('gross_profit'), current.get('revenue')))} | {pct(ratio(prior.get('gross_profit'), prior.get('revenue')))} | 计算值。年报写 39.9% / 39.6% |
| 销售及分销费用 | {yi(current.get('selling'))} | {yi(prior.get('selling'))} | 三表快照 |
| 销售费用率 | {pct(ratio(current.get('selling'), current.get('revenue')))} | {pct(ratio(prior.get('selling'), prior.get('revenue')))} | 计算值。年报写 26.3% / 26.0% |
| 股东应占溢利 | {yi(current.get('net_income_parent'))} | {yi(prior.get('net_income_parent'))} | 三表快照 |
| 应占联营公司溢利 | {yi(current.get('associate'))} | {yi(prior.get('associate'))} | 三表快照。年报附注调节项同为这个数量级 [MENGNIU-2025AR p.210] |
| 经营业务现金净额 | {yi(current.get('cfo'))} | {yi(prior.get('cfo'))} | 三表快照 |
| 资本开支 | {yi(current.get('capex'))} | {yi(prior.get('capex'))} | 购建固定资产与购建无形资产及其他资产的绝对值之和 |
| 简化股东现金 | {yi(current.get('owner_cash'))} | {yi(prior.get('owner_cash'))} | 经营现金流减资本开支。不是自由现金流 |
| 已付股息 | {yi(current.get('dividend'))} | {yi(prior.get('dividend'))} | 现金流量表「已付股息(融资)」的绝对值，可能包含付予非控股股东的股息 |
| 现金及等价物 | {yi(current.get('cash'))} | {yi(prior.get('cash'))} | 不进入股权价值 |
| 贷款合计 | {yi(current.get('debt_total'))} | {yi(prior.get('debt_total'))} | {current.get('debt_scope')}。租赁负债未单列，未知 |
| 商誉 | {yi(current.get('goodwill'))} | {yi(prior.get('goodwill'))} | 三表快照 |
| 联营公司权益 | {yi(current.get('associates_equity'))} | {yi(prior.get('associates_equity'))} | 三表快照 |

2025 年勾稽：{current.get('identity')}，差额 {current.get('identity_gap')} 元。总资产 {money(current.get('assets'))}。

股数。2025 年加权平均股数 {shares_yi(current.get('shares'))} 亿股，等于股东应占溢利除以基本每股盈利 {current.get('eps_basic')} 元。每股盈利在快照里只有三位小数，股数是近似值。行情日总股本 {shares_yi(price.get('issued_shares'))} 亿股，日期 {price.get('date')}。估值用行情日总股本。股本科目是 {money(current.get('share_capital'))}，不是股数。

未进入展示的报告期：{', '.join(item['period'] for item in extract['rejected']) or '无'}。

跨页引用的金额以本页为准。
""", ["历史财务数据", "来源索引"], "联营附注入库后再补主体名称"))

    write("05_财务/历史财务数据.md", page("fact", f"""
# 历史财务数据

单位：亿元。比率为计算值。只列通过勾稽、进入展示的年度。同比不在基数非正时计算，所以负的联营溢利不在这里算增速。

{annual_table(extract)}

2016 年股东应占溢利为负。原因在本页不解释，附注原因尚未摘录，写未知。
""", ["事实底账"], "保留旧年份，不因叙事改数字"))

    write("05_财务/财务质量总览.md", page("analysis", f"""
# 财务质量总览

事实。收入在 2023 年见顶后连续两年下降，毛利率却升到 {pct(ratio(current.get('gross_profit'), current.get('revenue')))}。年报把毛利率上升 0.3 个百分点归因于原奶价格下降和产品结构改善。[MENGNIU-2025AR p.53] 原奶单价本身没有写出，单价未知。

事实。销售及分销费用 2025 年 {money(current.get('selling'))}，费用率 {pct(ratio(current.get('selling'), current.get('revenue')))}。年报同时写产品及品牌营销费用上升 4.2% 至 74.105 亿元，占收入 9.0%（2024 年 8.0%）。[MENGNIU-2025AR p.53] 乳业的竞争费用没有在收入下降时退出。

事实。利润和现金分开走。2024 年股东应占溢利只剩 {money(prior.get('net_income_parent'))}，经营现金流仍有 {money(prior.get('cfo'))}。2025 年股东应占溢利 {money(current.get('net_income_parent'))}，经营现金流 {money(current.get('cfo'))}，简化股东现金 {money(current.get('owner_cash'))}。简化股东现金不是自由现金流，没有扣除租赁和全部营运资本的另一种定义。

事实。应占联营公司溢利 2021 年为正，2024 年和 2025 年转为约 8 亿元亏损。见 [[历史财务数据]]。联营名单尚未从附注抄到本库，主体未知。

事实。商誉 {money(current.get('goodwill'))}，约占总资产 {pct(ratio(current.get('goodwill'), current.get('assets')))}。2024 年减值主要出现在奶粉分部，见 [[反方论证]]。2025 年商誉余额仍在。

推断。港股这份利润表没有研发费用和税金及附加的单列，不能按 A 股费用桥去补 0。利息收入和融资成本分开列，2025 年融资成本 {money(current.get('finance'))}，利息收入 {money(current.get('interest_income'))}。公司同时有现金和贷款，净额不是估值输入。
""", ["事实底账", "乳业关键指标"], "补联营附注里的主体名称", evidence="high"))

    write("05_财务/预测与实际对照.md", page("tracker", """
# 预测与实际对照

本库还没有登记过一条预测。表保持空白。

| 日期 | 指标 | 预测 | 实际 | 来源 |
|---|---|---|---|---|
|  |  |  |  |  |
""", ["判断变更记录"], "有第一条已登记预测后再填", evidence="high", status="empty"))

    cheese_2025 = seg_line(extract, "20251231", "奶酪")
    ice_2025 = seg_line(extract, "20251231", "冰淇淋")
    powder_2025 = seg_line(extract, "20251231", "奶粉")
    cheese_2022 = seg_line(extract, "20221231", "奶酪")
    secondary_2025 = sum(item["revenue"] for item in (cheese_2025, ice_2025, powder_2025) if item)
    write("06_行业插件/乳业关键指标.md", page("plugin", f"""
# 乳业关键指标

这些指标对应乳业的成本、费用、上游和并购，不对应白酒的吨价和批价。

| 指标 | 2025 | 怎么读 |
|---|---:|---|
| 液态奶对外收入 | {money(milk_2025['revenue']) if milk_2025 else '—'} | 基本盘。含常温奶、含乳饮料、酸奶和鲜奶 |
| 液态奶占营业额 | {pct(ratio(milk_2025['revenue'], current.get('revenue')) if milk_2025 else None)} | 计算值 |
| 冰淇淋对外收入 | {money(ice_2025['revenue']) if ice_2025 else '—'} | 季节和渠道都敏感 |
| 奶粉对外收入 | {money(powder_2025['revenue']) if powder_2025 else '—'} | 2024 年这个分部承压 |
| 奶酪对外收入 | {money(cheese_2025['revenue']) if cheese_2025 else '—'} | 2022 年才单独成行，当年 {money(cheese_2022['revenue']) if cheese_2022 else '—'} |
| 三者合计 | {money(secondary_2025)} | 占营业额 {pct(ratio(secondary_2025, current.get('revenue')))} |
| 毛利率 | {pct(ratio(current.get('gross_profit'), current.get('revenue')))} | 年报归因于原奶价格和结构 |
| 销售费用率 | {pct(ratio(current.get('selling'), current.get('revenue')))} | 竞争费用 |
| 应占联营公司溢利 | {money(current.get('associate'))} | 上游权益的损益，不是分部收入 |
| 商誉 | {money(current.get('goodwill'))} | 并购留下的余额 |
| 存货 | {money(current.get('inventory'))} | 鲜奶和冷链使存货不能按白酒的可存放年数去理解 |
| 应收帐款 | {money(current.get('receivables'))} | 渠道占款的一个科目，不是全部渠道风险 |

原奶收购单价：未知。销量、吨价：未知。经销商个数：未知。年报写渠道平台覆盖数百万个终端，那是公司陈述，不是点数后的事实。[MENGNIU-2025AR p.53]

租赁负债：未知。标准科目里没有这一行，不补 0。
""", ["产品与价格带", "事实底账"], "只在原文出现吨数或单价时才追加"))

    write("07_命题/命题一 液态奶基本盘.md", page("thesis", f"""
# 命题一 液态奶基本盘

机械状态：{status['prop1']['status']}。待人确认。

主张。液态奶仍是公司的收入主体，对外收入不低于五年前，并且最新一年同比增长。液态奶在附注里包括超高温灭菌奶、含乳饮料、酸奶和鲜奶。[MENGNIU-2025AR p.208]

支持证据。2025 年液态奶对外收入 {money(milk_2025['revenue']) if milk_2025 else '—'}，仍占营业额 {pct(ratio(milk_2025['revenue'], current.get('revenue')) if milk_2025 else None)}。[MENGNIU-2025AR p.210] 五年前的 2020 年为 {money((seg_line(extract, '20201231', '液态奶') or {}).get('revenue'))}。[MENGNIU-2021AR p.213]

反对证据。2023 年 {money(milk_2023['revenue']) if milk_2023 else '—'}，2024 年 {money(milk_2024['revenue']) if milk_2024 else '—'}，2025 年 {money(milk_2025['revenue']) if milk_2025 else '—'}。2024 和 2025 连续下降。[MENGNIU-2024AR p.204] [MENGNIU-2025AR p.210] [MENGNIU-2025AR p.212]

验证指标。下一份年报的液态奶对外客户销售收入。

证伪条件。液态奶收入连续两个完整财年下降。按已入库附注，这个条件已经出现。机械状态因此是已证伪。人可以改状态，但要写下为什么连续两年下降不算证伪。

盈利与估值影响。推断。液态奶占收入约八成，它的下降会直接压低营业额。2025 年毛利率仍升，说明下降不完全是价格崩塌，年报同时提到原奶价格下降。估值上，收入下滑会挑战基准情景里简化股东现金还在增长的假设。见 [[三情景估值]]。
""", ["核心投资命题", "产品与价格带"], "人确认是否维持已证伪"))

    write("07_命题/命题二 冰淇淋奶粉与奶酪.md", page("thesis", f"""
# 命题二 冰淇淋、奶粉与奶酪

机械状态：{status['prop2']['status']}。待人确认。

主张。冰淇淋、奶粉和奶酪合计占营业额的比重高于五年前，并且最新一年合计还在增长。这是液态奶以外的产品结构，不是把三条业务看成同一个成长故事。

支持证据。2025 年对外收入：冰淇淋 {money(ice_2025['revenue']) if ice_2025 else '—'}，奶粉 {money(powder_2025['revenue']) if powder_2025 else '—'}，奶酪 {money(cheese_2025['revenue']) if cheese_2025 else '—'}。合计 {money(secondary_2025)}，高于 2024 年的合计。奶酪 2022 年单独披露时是 {money(cheese_2022['revenue']) if cheese_2022 else '—'}。[MENGNIU-2025AR p.210] [MENGNIU-2023AR p.220]

反对证据。奶粉 2024 年分部业绩亏损 46.377 亿元。[MENGNIU-2025AR p.212] 收入增长和分部利润不是一回事。冰淇淋分部 2025 年对外收入高于 2024 年，但年报另称境内冰淇淋双位数增长，同时东南亚业务放缓。分部总额和「境内」不是同一个口径。[MENGNIU-2025AR p.37]

证伪条件。三者占营业额的比重连续两个完整财年下降，并且最新一年合计同比为负。只出现其中一条，不机械证伪。

为什么还是待验证。2020 年的分部只有液态奶、冰淇淋、奶粉和其他。2021 年报写明当时的「其他」主要包括奶酪、植物基营养品和贸易。[MENGNIU-2021AR p.210] 奶酪没有同名行。按本库规则，不把缺失写成 0，五年占比无法计算。

盈利与估值影响。推断。三者合计大约占 2025 年营业额的 {pct(ratio(secondary_2025, current.get('revenue')))}。它们的增长没有抵消液态奶的下降，公司营业额仍然下降 7.3%。
""", ["核心投资命题", "乳业关键指标"], "奶酪有连续五年同口径后再改状态"))

    write("07_命题/命题三 利润到现金.md", page("thesis", f"""
# 命题三 利润到现金

机械状态：{status['prop3']['status']}。待人确认。

主张。即使股东应占溢利波动，公司仍然产生正的简化股东现金，并且继续支付现金股息。乳业要看的是：原奶、促销和联营亏损会打利润，但不必然打断现金。

支持证据。2025 年简化股东现金 {money(current.get('owner_cash'))}，已付股息 {money(current.get('dividend'))}。2024 年利润只有 {money(prior.get('net_income_parent'))} 时，简化股东现金仍有 {money(prior.get('owner_cash'))}。见 [[事实底账]]。

反对证据。已付股息取自「已付股息(融资)」，可能包含付给非控股股东的部分，不等于归属于上市公司股东的股息。租赁付款没有单列。简化股东现金不是自由现金流。

证伪条件。简化股东现金连续两个完整财年为负。2024 和 2025 年都为正，没有触发。

盈利与估值影响。推断。主估值折的是这个现金，不是净利润。利润塌、现金不塌时，市盈率会显得很高，现金流折现不一定同步下调。两种口径要并列，不能互相替代。见 [[估值方法选择]]。
""", ["事实底账", "估值方法选择"], "人确认已付股息是否含非控股股东"))

    write("08_估值/估值方法选择.md", page("valuation", f"""
# 估值方法选择

主模型折现简化股东现金，折现率用股权成本。股权价值只含十年现值和终值现值。现金及等价物 {money(current.get('cash'))} 和贷款 {money(current.get('debt_total'))} 留在财务页，不加进股权价值，也不扣掉。

这样做，是因为乳业利润会被减值、联营牧场损益和促销费用扰动，而 2024 年已经出现利润和经营现金流大幅偏离。用净利润做主模型，会把一次性减值当成永久盈利能力。

辅助参照才用基本每股盈利乘以假设市盈率。2025 年基本每股盈利只有 {current.get('eps_basic')} 元，这个参照会系统性低于现金流折现。页面把两者并列。

预设增速按成熟期液态奶来夹：基准把四年现金复合增速夹在 -2% 到 6%，永续增长 2%，折现率 9%。悲观和乐观见 [[三情景估值]]。这些都是假设，不是市场隐含，也不是公司指引。

股数用 {valuation.get('shares_basis')} {shares_yi(valuation.get('shares'))} 亿股。加权平均股数 {shares_yi(valuation.get('weighted_shares'))} 亿股只用来核对每股盈利。

没有把人民币股权价值和港币股价直接相除。先乘 {fx.get('date')} 的中间价 {fx_rate}。
""", ["三情景估值", "事实底账"], "人若修改折现率，写进判断变更记录", evidence="low"))

    write("08_估值/三情景估值.md", page("valuation", f"""
# 三情景估值

最新完整财年简化股东现金 C0 为 {money(valuation.get('c0'))}。四年复合增速 {pct(valuation.get('cagr5'))}。计算用的是未四舍五入的增速，下表的百分比是展示。

| 情景 | 增速 g | 永续增长 | 折现率 | 每股价值（人民币） | 市盈率参照（人民币） | 相对人民币股价 |
|---|---:|---:|---:|---:|---:|---:|
{scenario_row('悲观', bear)}
{scenario_row('基准', base)}
{scenario_row('乐观', bull)}

人民币股价按 {price.get('date')} 收盘价 {close} 港币、中间价 {fx_rate} 计算，约 {common.yuan_per_share(price_cny)} 元。相对涨幅是每股价值除以这个价格再减 1，不是安全边际的建议，也不是目标价。

终值单独折现十年。折现率不大于永续增长时，情景没有输出。研究台上改假设不会改这份静态表，静态表只反映上述预设。
""", ["估值方法选择", "反向估值"], "人确认是否接受 9% 的基准折现率", evidence="low"))

    write("08_估值/反向估值.md", page("valuation", f"""
# 反向估值

固定基准情景的折现率 {pct(base['r'])} 和永续增长 {pct(base['g_term'])}，在 -20% 到 25% 的增速里求解，使股权价值等于人民币市值 {money(valuation.get('market_cap'))}。

结果：{valuation['reverse'].get('status')}。增速 {pct(valuation['reverse'].get('g'))}。

含义。在这组假设下，{price.get('date')} 的价格对应的是简化股东现金逐年下降，而不是基准情景里约 {pct(base.get('g'))} 的增长。这是模型倒推，不是一致预期，也不是公司指引。

代回检验在 `scripts/test_valuation.py`。无行情或无汇率时，这里应写未知。
""", ["三情景估值", "市场预期与预期差"], "汇率或股价更新后重算", evidence="medium"))

    write("03_公司/商业模式.md", page("company", """
# 商业模式

事实。公司按产品组织五个经营分部：液态奶、冰淇淋、奶粉、奶酪，以及其他。液态奶包括超高温灭菌奶、含乳饮料、酸奶和鲜奶。冰淇淋是乳基冰淇淋。奶粉是乳粉的生产和分销。奶酪是奶酪的生产和分销。其他主要是乳品原料生产和贸易。[MENGNIU-2025AR p.208]

事实。收入来自对外客户销售。分部之间的销售按当时对第三方的售价作价，在合并收入里抵销。2025 年抵销后的收入是 822.449 亿元。[MENGNIU-2025AR p.53] [MENGNIU-2025AR p.210]

事实。毛利受原奶价格和产品结构影响。2025 年毛利额下降、毛利率上升 0.3 个百分点到 39.9%，年报归因于原奶价格下降和产品结构改善。[MENGNIU-2025AR p.53]

事实。主要经营费用是销售及分销费用，2025 年占收入 26.3%。利息收入、融资成本、应占联营公司损益不放进分部业绩，在合并利润表另行调节。[MENGNIU-2025AR p.210]

推断。这是一个「原料价格敏感、渠道费用重、品牌分部并存」的制造分销模式。现金和贷款同时存在，上游权益在联营科目里，不在营业额里。

未知。单吨原奶成本、各品牌的出厂价和经销商返利合同。
""", ["产品与价格带", "乳业关键指标"], "补联营在商业模式里的位置"))

    write("03_公司/产品与价格带.md", page("company", f"""
# 产品与价格带

事实。2025 年对外收入：液态奶 {money(milk_2025['revenue']) if milk_2025 else '—'}，冰淇淋 {money(ice_2025['revenue']) if ice_2025 else '—'}，奶粉 {money(powder_2025['revenue']) if powder_2025 else '—'}，奶酪 {money(cheese_2025['revenue']) if cheese_2025 else '—'}，其他 {money((seg_line(extract, '20251231', '其他') or {}).get('revenue'))}。[MENGNIU-2025AR p.210]

公司陈述。鲜奶业务在大卖场和 O2O 渠道称市场份额第一，并提到京东、天猫、拼多多，以及会员店、零食专营店、餐饮和茶饮的 B2B。年报没有在这句里给出份额数字或第三方机构名称。[MENGNIU-2025AR p.36]

公司陈述。境内冰淇淋业务 2025 年双位数增长。印尼 Aice 的份额排名，年报称来自第三方数据，没有写出机构名和具体份额。[MENGNIU-2025AR p.37] [MENGNIU-2025AR p.40]

公司陈述。中国奶酪行业仍处在渗透率提升的早期。这是公司对行业阶段的判断，不是本库计算的渗透率。[MENGNIU-2025AR p.40]

价格带：未知。年报这几页没有给出特仑苏、每日鲜语或奶粉的具体零售价。品牌叙事不能补成价格表。
""", ["商业模式", "命题一 液态奶基本盘"], "只在价目或吨价有页码时补价格带"))

    write("03_公司/渠道结构.md", page("company", """
# 渠道结构

公司陈述。财务回顾写，渠道端通过「共赢」平台对数百万个终端做在线管理，用来推动费用投放和执行。[MENGNIU-2025AR p.53] 「数百万」不是一个精确的经销商个数。

公司陈述。鲜奶渠道包括大卖场、O2O、电商平台、会员店、零食专营店，以及餐饮、茶饮的 B2B。香港和澳门有终端铺货的表述。[MENGNIU-2025AR p.36]

公司陈述。冰淇淋既做传统渠道和冰柜，也做兴趣电商、即时零售和会员店。[MENGNIU-2025AR p.37]

事实。应收帐款 2025 年末见 [[事实底账]]。它只是渠道占款的一个科目。预付款、按金和其他应收款没有在本页单列分析。

未知。经销商数量、现代渠道与传统渠道的收入拆分、库存天数。
""", ["产品与价格带", "乳业关键指标"], "找到经销商数量原句再改本页"))

    write("03_公司/管理层与资本配置.md", page("company", f"""
# 管理层与资本配置

事实。2025 年 12 月 31 日，董事会九人。执行董事包括高飞、沈新文、王燕。非执行董事包括庆立军、孟凡杰、Lillie Li Valeur。独立非执行董事包括赖德义、李恒健、葛俊。董事会主席是庆立军，行政总裁是高飞。主席与行政总裁分设。[MENGNIU-2025AR p.83]

事实。高飞持有 3,631,899 股，约占已发行股份 0.09%。[MENGNIU-2025AR p.116] 这是权益披露表上的数字，不是对管理层的评价。

事实。2025 年资本开支（购建固定资产和无形资产的现金）{money(current.get('capex'))}，已付股息 {money(current.get('dividend'))}，简化股东现金 {money(current.get('owner_cash'))}。股息现金低于简化股东现金。

事实。商誉余额 {money(current.get('goodwill'))}。2024 年奶粉分部有大额减值，见 [[反方论证]]。联营公司权益 {money(current.get('associates_equity'))}。

待人确认。管理层好坏、资本配置是否克制、回购是否创造价值。本库不在这里下结论。

未知。2025 年回购的累计金额尚未从权益变动表摘出。行情快照里有单日回购提示，不能当成全年回购总额。
""", ["事实底账", "命题三 利润到现金"], "从权益变动表摘全年回购和股息", evidence="high"))

    write("04_行业/行业与竞争格局.md", page("industry", """
# 行业与竞争格局

公司陈述，不是独立的行业事实。年报展望写：在扩大内需的政策方向下，消费信心有望恢复；原奶供需趋向平衡后，乳企之间的价格竞争有望缓和；有稳定奶源和全链条布局的企业会显出供应链优势；健康和细分需求把行业推向更高品质。[MENGNIU-2025AR p.69] 这是公司对未来的看法，本库不把它写成已经发生的事实。

事实。从本公司自己的收入看，2023 年到 2025 年营业额连续下降，液态奶下降更明显。见 [[命题一 液态奶基本盘]]。这只说明这家公司的收入，不能换成全行业增速。

未知。行业总规模、本公司的第三方份额、主要对手的收入。本库不引用其他公司库的数字。对手名称如果年报没有在已读页给出可核对的份额表，就不写排名。
""", ["护城河与定价权", "增长驱动树"], "只有年报或入库的行业原文才补份额", evidence="low"))

    write("04_行业/护城河与定价权.md", page("industry", f"""
# 护城河与定价权

事实。2025 年毛利率 {pct(ratio(current.get('gross_profit'), current.get('revenue')))}，销售及分销费用率 {pct(ratio(current.get('selling'), current.get('revenue')))}。毛利里有原奶价格下降的帮助，这是年报自己的解释。[MENGNIU-2025AR p.53]

推断。销售费用率长期停在收入的四分之一上下，说明终端竞争仍然要花钱。这和「价格可以脱离渠道费用」不是同一件事。本库不把毛利率上升单独写成定价权增强。

公司陈述。公司强调奶源、研发和供应链，并把鲜奶在部分渠道的排名写成领先。[MENGNIU-2025AR p.36] [MENGNIU-2025AR p.69] 排名没有配上可复核的份额表。

未知。品牌溢价的量化、相对对手的费用率、原奶自给比例。
""", ["财务质量总览", "行业与竞争格局"], "人确认要不要把费用率写成护城河的反证", evidence="low"))

    write("04_行业/增长驱动树.md", page("industry", f"""
# 增长驱动树

2025 年营业额下降 7.3%，拆开看驱动并不在同一个方向。[MENGNIU-2025AR p.53]

事实，往下的力。液态奶对外收入两年里从 {money(milk_2023['revenue']) if milk_2023 else '—'} 降到 {money(milk_2025['revenue']) if milk_2025 else '—'}。它仍占收入约八成。

事实，往上的力。奶酪对外收入从 2022 年 {money(cheese_2022['revenue']) if cheese_2022 else '—'} 增到 2025 年 {money(cheese_2025['revenue']) if cheese_2025 else '—'}。冰淇淋和奶粉 2025 年的对外收入高于 2024 年。三者合计仍只有 {money(secondary_2025)}。

事实，利润率。毛利率上升，销售费用率没有下降。联营损益为负。所以「收入下降」和「利润恢复」可以同时出现，恢复的基数是 2024 年极低的股东应占溢利。

事实。2026 年上半年液态奶对外收入 {money((seg_line(extract, '20260630', '液态奶') or {}).get('revenue'))}，上年同期 {money((seg_line(extract, '20250630', '液态奶') or {}).get('revenue'))}。半年同比回升，不改 2024、2025 两个完整财年已经下降的记录。[MENGNIU-2026IR p.73] [MENGNIU-2026IR p.74]

推断。下一阶段仍要看三件事：全年液态奶是否第三年下降、奶酪是否沿用同一口径、联营亏损是否收窄。上半年还不是全年。

未知。量、价、原奶单价的拆分。
""", ["命题一 液态奶基本盘", "命题二 冰淇淋奶粉与奶酪"], "2026 年年报出来后看液态奶是否第三年下降"))

    write("09_风险与催化剂/风险与证伪.md", page("risk", """
# 风险与证伪

| 风险 | 已经看到的证据 | 还不知道的 |
|---|---|---|
| 液态奶继续下降 | 2024、2025 连续两年下降 | 2026 年全年 |
| 促销费用压着利润 | 2025 年销售费用率 26.3%，营销费用占比升到 9.0% | 费用里多少是预提或返利 |
| 奶粉减值再次出现 | 2024 年该分部业绩亏损 46.377 亿元 | 2025 年以后的减值测试结论 |
| 联营亏损 | 2024、2025 年应占联营溢利约为负 8 亿元 | 亏损来自哪家联营 |
| 商誉 | 余额约 76.6 亿元 | 分品牌的可收回金额 |
| 口径 | 港币股价、人民币报表；已付股息可能含非控股股东 | 归母股息的单列数 |
| 食品安全与渠道库存 | 年报有质量体系的公司陈述 | 尚未摘出具体事件和库存原句 |

命题证伪规则见三条命题页。液态奶的机械证伪已经触发。
""", ["命题一 液态奶基本盘", "反方论证"], "补联营和库存的原文"))

    write("09_风险与催化剂/催化剂日历.md", page("catalyst", """
# 催化剂日历

只登记已入库原文里的日期，或已经知道的披露节奏。不编未来的股价事件。

| 日期 | 事项 | 来源 |
|---|---|---|
| 2026-04-27 | 2025 年年报于港交所发布 | 本库定期报告文件名与公告日期 |
| 2026-06-30 | 2026 年上半年报告期结束 | 三表报告日 |
| 2026-09-25 | 2026 年中期报告于港交所发布 | 本库定期报告公告日期 |
| 未知 | 2026 年全年业绩发布日 | 年报没有在已读页给出下一次业绩日 |

原奶价格拐点、份额变化、并购，都还没有可执行的日期。写未知，不补日历。
""", ["研究待办"], "中期报告全文入库后登记其公告日"))

    write("10_验证与跟踪/关键指标跟踪器.md", page("tracker", f"""
# 关键指标跟踪器

| 指标 | 最新完整财年 | 下一期看什么 |
|---|---:|---|
| 营业额 | {money(current.get('revenue'))} | 是否止跌 |
| 液态奶对外收入 | {money(milk_2025['revenue']) if milk_2025 else '—'} | 是否第三年下降 |
| 奶酪对外收入 | {money(cheese_2025['revenue']) if cheese_2025 else '—'} | 同口径是否继续增长 |
| 毛利率 | {pct(ratio(current.get('gross_profit'), current.get('revenue')))} | 原奶价格若回升，毛利率是否回落 |
| 销售费用率 | {pct(ratio(current.get('selling'), current.get('revenue')))} | 是否降到 25% 以下。这只是观察线，不是目标 |
| 应占联营公司溢利 | {money(current.get('associate'))} | 是否转正 |
| 简化股东现金 | {money(current.get('owner_cash'))} | 是否仍为正 |
| 已付股息 | {money(current.get('dividend'))} | 是否仍为正 |

2026 年上半年营业额 {money((extract['ytd'].get('20260630') or {}).get('revenue'))}。其中液态奶 {money((seg_line(extract, '20260630', '液态奶') or {}).get('revenue'))}，冰淇淋 {money((seg_line(extract, '20260630', '冰淇淋') or {}).get('revenue'))}，奶粉 {money((seg_line(extract, '20260630', '奶粉') or {}).get('revenue'))}，奶酪 {money((seg_line(extract, '20260630', '奶酪') or {}).get('revenue'))}。上年同期液态奶 {money((seg_line(extract, '20250630', '液态奶') or {}).get('revenue'))}。[MENGNIU-2026IR p.73] [MENGNIU-2026IR p.74]
""", ["乳业关键指标", "事实底账"], "2026 年年报出来后看液态奶全年"))

    write("10_验证与跟踪/投资命题验证日志.md", page("log", f"""
# 投资命题验证日志

| 日期 | 命题 | 机械状态 | 依据 |
|---|---|---|---|
| {AS_OF} | 液态奶基本盘 | {status['prop1']['status']} | 2023–2025 对外收入连续两年下降 |
| {AS_OF} | 冰淇淋、奶粉与奶酪 | {status['prop2']['status']} | 2020 年奶酪没有同名行，五年占比不算 |
| {AS_OF} | 利润到现金 | {status['prop3']['status']} | 2025 年简化股东现金和已付股息都为正 |
| {AS_OF} | 液态奶基本盘 | 未改状态 | 2026 年上半年液态奶高于上年同期。全年证伪条件仍看 2024、2025 |

状态待人确认。确认或推翻时追加一行，不改这一行。
""", ["判断变更记录"], "人确认后追加一行"))

    write("10_验证与跟踪/财报更新记录.md", page("log", f"""
# 财报更新记录

| 日期 | 资料 | 做了什么 |
|---|---|---|
| {AS_OF} | 东方财富港股三表、腾讯日线、中国货币网中间价、港交所年报 | 初建。展示年度至 2025 年，中期至 2026 年 6 月 30 日 |
| {AS_OF} | 港交所中期报告，含 2026 年中期报告 | 补上 2026 与 2025 年上半年分部收入 |
""", ["来源索引"], "下次只追加新报告期"))

    write("11_决策与复盘/初始研究备忘录.md", page("memo", f"""
# 初始研究备忘录

日期：{AS_OF}。这是起点，不是结论。

我看到的结构是：液态奶基本盘在 2024 和 2025 年缩小；奶酪在单独披露后变大，但还填不满这个缺口；毛利率受益于公司所说的原奶价格下降；销售费用率没有让出来；联营损益拖累利润；经营现金流和简化股东现金仍为正。

估值预设把现金增速夹在成熟消费的区间里。价格倒推出来的增速是负的。两套数字都依赖假设。

还没有做的判断：管理层、是否值得持有、仓位。这些留给人。
""", ["一页投资摘要", "判断变更记录"], "人写下自己的确认或反对", evidence="low"))

    write("11_决策与复盘/判断变更记录.md", page("log", f"""
# 判断变更记录

旧行不删。

| 日期 | 判断 | 状态 |
|---|---|---|
| {AS_OF} | 建立初始研究备忘录。三条命题只有机械状态 | 待人确认 |
""", ["初始研究备忘录"], "确认命题时追加"))

    write("12_来源库/来源索引.md", page("source", """
# 来源索引

| 编号 | 文件 | 用途 |
|---|---|---|
| MENGNIU-2026IR | `02_原始资料/定期报告/2026092500456_c.pdf` | 2026 年中期报告。2026 与 2025 年上半年分部 |
| MENGNIU-2025AR | `02_原始资料/定期报告/2026042703201_c.pdf` | 2025 年年报。正文引用用 PDF 页码 |
| MENGNIU-2024AR | `02_原始资料/定期报告/2025042803458_c.pdf` | 2024 年年报。2023 年分部比较数字 |
| MENGNIU-2023AR | `02_原始资料/定期报告/2024042800026_c.pdf` | 2023 年年报。2022 年奶酪单独列示后的比较数字 |
| MENGNIU-2021AR | `02_原始资料/定期报告/2022042700442_c.pdf` | 2021 年年报。2020 年分部，奶酪仍在「其他」 |
| MENGNIU-FS | `02_原始资料/AKShare/20261206/em_income.json` 及同目录资产负债表、现金流量表、`em_meta.json` | 三表。货币为人民币 |
| MENGNIU-PX | `02_原始资料/AKShare/20261206/a_history.json` | 不复权日线和行情日总股本 |
| MENGNIU-FX | `02_原始资料/AKShare/20261206/fx_hkd.json` | HKD/CNY 中间价 |

页码是文本抽取里的 `----- PAGE N -----`，也就是 PDF 页码，不一定等于纸质页脚。
""", ["数据口径说明"], "新报告入库后追加一行"))

    write("12_来源库/数据口径说明.md", page("method", """
# 数据口径说明

报表是国际会计准则或国际及香港会计准则，摘要里 2022 年之前写「国际会计准则」，之后写「国际及香港会计准则」。货币全程是人民币。见 `em_meta.json`。

港股只披露年度和中期。下半年流量等于年度减上半年。资产负债不做差。没有单季。

资本开支是「购建固定资产」和「购建无形资产及其他资产」的绝对值之和。简化股东现金等于经营业务现金净额减资本开支。

已付股息只用「已付股息(融资)」。不用拟派股息，也不用含利息的股利行。

股数有两个：加权平均股数等于股东应占溢利除以基本每股盈利；估值和市值用行情日总股本。股本科目是面值金额。

分部收入是附注里的对外客户销售收入，人民币千元乘以 1000。较新年报里的比较数字覆盖旧年报。分项合计必须等于该行总额，否则该年不入库。

奶酪在 2022 年以前没有同名行时保持空，不写成 0。当时奶酪在「其他」里。

人民币市值等于港币收盘价乘以行情日总股本，再乘以不晚于行情日的 HKD/CNY 中间价。
""", ["事实底账", "估值方法选择"], "口径变化时追加段落，不改旧定义"))

    write("13_模板/财报更新模板.md", page("template", """
# 财报更新模板

1. 新报告放进 `02_原始资料/定期报告/`，不覆盖旧文件。
2. 重跑抽取。勾稽失败的报告期不要补 0。
3. 更新 [[事实底账]] 和 [[关键指标跟踪器]]。
4. 对照三条命题的证伪条件。
5. 在 [[财报更新记录]] 和 [[投资命题验证日志]] 追加一行。
""", ["财报更新记录"], "下次财报直接套用", status="mature"))

    write("13_模板/投资命题模板.md", page("template", """
# 投资命题模板

主张。支持证据。反对证据。验证指标。证伪条件。盈利与估值影响。

影响写成推断，并指回假设。不写脱离假设的目标价。
""", ["核心投资命题"], "新命题沿用这个结构", status="mature"))

    write("13_模板/季度复盘模板.md", page("template", """
# 季度复盘模板

港股没有单季。复盘用中期或年度。

本期营业额、液态奶、奶酪、毛利率、销售费用率、联营损益、简化股东现金。和上一期比。哪条命题靠近证伪。人确认了什么。
""", ["关键指标跟踪器"], "2026 年中期复盘时使用", status="mature"))

    write("14_质量检查/验收_20261206.md", page("qa", """
# 验收 2026-12-06

勾稽、估值、命题的单元测试在 `scripts/test_extract.py`、`test_valuation.py`、`test_propositions.py`。研究台检查在浏览器里做完后记在这里。

- 2025 年分部对外收入合计等于营业额，差额 0。
- 2024 与 2025 年液态奶连续下降，命题一机械状态为已证伪。
- 2020 年没有奶酪行，命题二保持待验证。
- 现金及等价物没有进入三情景的股权价值。
""", ["事实底账"], "补上浏览器检查结果", evidence="high"))

    write("00_导航与规则/页面索引.md", page("index", """
# 页面索引

- [[导航首页]] [[维护契约]] [[操作日志]]
- [[一页投资摘要]] [[核心投资命题]] [[反方论证]] [[市场预期与预期差]] [[研究待办]]
- [[商业模式]] [[产品与价格带]] [[渠道结构]] [[管理层与资本配置]]
- [[行业与竞争格局]] [[护城河与定价权]] [[增长驱动树]]
- [[事实底账]] [[财务质量总览]] [[历史财务数据]] [[预测与实际对照]]
- [[乳业关键指标]]
- [[命题一 液态奶基本盘]] [[命题二 冰淇淋奶粉与奶酪]] [[命题三 利润到现金]]
- [[估值方法选择]] [[三情景估值]] [[反向估值]]
- [[风险与证伪]] [[催化剂日历]]
- [[关键指标跟踪器]] [[投资命题验证日志]] [[财报更新记录]]
- [[初始研究备忘录]] [[判断变更记录]]
- [[来源索引]] [[数据口径说明]]
- [[财报更新模板]] [[投资命题模板]] [[季度复盘模板]]
- [[验收_20261206]]
""", ["导航首页"], "新增页面时补一行"))

    write("00_导航与规则/操作日志.md", page("log", f"""
# 操作日志

| 日期 | 动作 |
|---|---|
| {AS_OF} | 初建蒙牛乳业库。三表、汇率、行情和年报分部分开入库。命题按液态奶、第二曲线和现金设置 |
| {AS_OF} | 港交所年报与中期报告下载完成，补入 2026 年上半年分部 |
""", ["维护契约"], "下次更新追加一行"))

    write("02_原始资料/原始资料索引.md", page("source", """
# 原始资料索引

- `AKShare/20261206/em_income.json`、`em_balance.json`、`em_cashflow.json`、`em_meta.json`
- `AKShare/20261206/a_history.json`
- `AKShare/20261206/fx_hkd.json`
- `定期报告/` 下的港交所中文 PDF 和逐页文本
- `segments.json`：从年报文本解析的对外分部收入
- `extract.json`：计算后的财务和分部

原始文件默认不覆盖。
""", ["来源索引"], "刷新数据时使用脚本的 --refresh"))

    print("wiki", latest, status["prop1"]["status"], status["prop2"]["status"], status["prop3"]["status"])


if __name__ == "__main__":
    render()
