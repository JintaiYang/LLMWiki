#!/usr/bin/env python3
"""Write the Apple research pages from extract.json and valuation.json."""

from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = json.loads((ROOT / "02_原始资料" / "sec" / "extract.json").read_text())
VAL = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
ANNUAL = EXTRACT["annual"]
PRODUCT = {row["fy"]: row for row in EXTRACT["segments"]["product"]}
GEO = {row["fy"]: row for row in EXTRACT["segments"]["geography"]}
YEAR = {row["fy"]: row for row in ANNUAL}
LATEST = YEAR[2026]
PREV = YEAR[2025]
AS_OF = "2026-12-06"


def q1(value: int | float | None) -> str:
    if value is None:
        return "未知"
    amount = (Decimal(value) / Decimal("100000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount:,.1f}"


def money(value: float | None) -> str:
    if value is None:
        return "未知"
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{amount:,.2f}"


def pct(part: float | None, whole: float | None = None) -> str:
    if part is None:
        return "未知"
    ratio = part if whole is None else (None if not whole else part / whole)
    if ratio is None:
        return "未知"
    amount = (Decimal(str(ratio)) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount}%"


def yoy(new: float | None, old: float | None) -> str:
    if new is None or old is None or old <= 0:
        return "—"
    amount = ((Decimal(new) - Decimal(old)) / Decimal(old) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    sign = "+" if amount > 0 else ""
    return f"{sign}{amount}%"


def pp(new: float | None, old: float | None) -> str:
    if new is None or old is None:
        return "未知"
    amount = ((Decimal(str(new)) - Decimal(str(old))) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    sign = "+" if amount > 0 else ""
    return f"{sign}{amount}个百分点"


def shares(value: int | None) -> str:
    if value is None:
        return "未知"
    amount = (Decimal(value) / Decimal("100000000")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{amount:,.2f}"


def rate(value: float | None) -> str:
    if value is None:
        return "未知"
    amount = (Decimal(str(value)) * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{amount}%"


def margin(revenue: int | None, cost: int | None) -> str:
    if revenue is None or cost is None or revenue == 0:
        return "未知"
    return pct(revenue - cost, revenue)


def fm(**kwargs: str) -> str:
    fields = {
        "type": "note",
        "company": "Apple Inc.",
        "ticker": "AAPL",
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


def history() -> str:
    header = "| 财年 | 截止 | 收入 | 同比 | 毛利率 | 经营利润 | 净利润 | 稀释 EPS | EPS 归档 | 经营现金流 | 资本开支 | 简化股东现金 | 回购 | 分红 | 期末股本 | 股本归档 | 净现金 |"
    sep = "|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---:|"
    rows = [header, sep]
    previous = None
    for row in ANNUAL:
        rows.append(
            "| {fy} | {end} | {rev} | {growth} | {gm} | {op} | {ni} | {eps} | {eps_filed} | {cfo} | {capex} | {cash} | {bb} | {div} | {shares} | {share_filed} | {net} |".format(
                fy=row["fy"],
                end=row["period_end"],
                rev=q1(row["revenue"]),
                growth=yoy(row["revenue"], None if previous is None else previous["revenue"]),
                gm=pct(row["gross_profit"], row["revenue"]),
                op=q1(row.get("operating_income")),
                ni=q1(row["net_income"]),
                eps=money(row.get("eps_diluted")),
                eps_filed=row["sources"].get("eps_diluted", {}).get("filed", "—"),
                cfo=q1(row.get("cfo")),
                capex=q1(row.get("capex")),
                cash=q1(row.get("simplified_cash")),
                bb=q1(row.get("buybacks")),
                div=q1(row.get("dividends")),
                shares=shares(row.get("shares_end")),
                share_filed=row["sources"].get("shares_end", {}).get("filed", "—"),
                net=q1(row.get("net_cash")),
            )
        )
        previous = row
    body = "\n".join(rows)
    return f"""{fm(type="data", related="[财务质量总览, 数据口径说明]", next_action="2027财年第一季归档后追加一行")}

# 历史财务数据

金额单位是亿美元。每股收益是美元。股本是亿股。同比在上期不是正数时留空。净现金在任一组成项缺失时为未知。

{body}

## 不可直接连起来的序列

【事实】2020 财年 10-K 写明：2020-08-28 实施四比一拆股，股权登记日为 2020-08-24，该份年报里的股本和每股数据已追溯调整。来源：`2020-0000320193-20-000096.htm`。

【事实】本库每一期取最晚归档的事实，所以拆股调整并没有覆盖所有旧期间。2018 财年稀释 EPS 的归档日是 2020-10-30，稀释股本也是这一天；同期期末股本的归档日仍是 2019-10-31。2016 和 2017 财年的 EPS 与期末股本来自 2018 或 2019 年归档的 10-K。这些单元格不能和 2019 财年以后的每股数放在同一条增长率里。

【事实】2016 和 2017 财年没有取到 `MarketableSecuritiesCurrent` 与 `MarketableSecuritiesNoncurrent`，净现金保持未知，没有用 0 填上。
"""


def summary() -> str:
    base = VAL["scenarios"]["基准"]
    bull = VAL["scenarios"]["乐观"]
    bear = VAL["scenarios"]["悲观"]
    service_share = PRODUCT[2026]["services"] / LATEST["revenue"]
    prior_share = PRODUCT[2025]["services"] / PREV["revenue"]
    return f"""{fm(type="dashboard", evidence_level="medium", related="[核心投资命题, 反方论证, 三情景估值, 风险与证伪]", next_action="2027财年第一季报告归档后复核三条命题")}

# 一页投资摘要

> 研究中间态，不是投资建议。行情是 2026-12-04 收盘快照，财务截至 2026-09-26。不输出买入或卖出。

## 公司画像

- **证券**：Apple Inc.，AAPL，Nasdaq
- **业务**：【公司陈述】公司在 2026 财年 10-K 中写自己设计、制造并销售智能手机、个人电脑、平板、可穿戴与配件，并销售相关服务。财年是截至 9 月最后一个周六的 52 或 53 周。
- **2026 财年收入**：{q1(LATEST["revenue"])} 亿美元（{yoy(LATEST["revenue"], PREV["revenue"])}）
- **2026 财年净利润**：{q1(LATEST["net_income"])} 亿美元（{yoy(LATEST["net_income"], PREV["net_income"])}）
- **稀释 EPS**：{money(LATEST["eps_diluted"])} 美元
- **收盘价**：{money(VAL["price"]["close"])} 美元（{VAL["price"]["date"]}，Nasdaq 历史行情）
- **按 2026-09-26 期末股本计算的市值**：{q1(VAL["market_cap"])} 亿美元。股本日和行情日不是同一天。

## 三条命题

| 命题 | 要核的问题 | 状态 |
|---|---|---|
| [[命题一 服务与安装基数]] | 服务占比和毛利率是否还在抬升利润率 | {VAL["theses"]["propositions"]["服务与安装基数"]} |
| [[命题二 回购与每股增长]] | 回购是否仍在减少股本 | {VAL["theses"]["propositions"]["回购与每股增长"]} |
| [[命题三 硬件增长中枢]] | 硬件是否已经落到低个位数增长 | {VAL["theses"]["propositions"]["硬件增长中枢"]} |

## 当前读法

【事实】服务收入 {q1(PRODUCT[2026]["services"])} 亿美元，同比增长 {yoy(PRODUCT[2026]["services"], PRODUCT[2025]["services"])}。服务占收入 {pct(service_share)}，高于 2021 财年的 {pct(PRODUCT[2021]["services"], YEAR[2021]["revenue"])}，比 2025 财年的 {pct(prior_share)} 低 0.5 个百分点。

【事实】iPhone 收入 {q1(PRODUCT[2026]["iphone"])} 亿美元，同比增长 {yoy(PRODUCT[2026]["iphone"], PRODUCT[2025]["iphone"])}。【公司陈述】10-K 把增加归因于 Pro 机型销售更高。

【假设下的估值】最新财年简化股东现金 {q1(LATEST["simplified_cash"])} 亿美元，近五年复合增速 {rate(VAL["cash_cagr_5y"])}。悲观每股 {money(bear["per_share"])} 美元，基准 {money(base["per_share"])} 美元，乐观 {money(bull["per_share"])} 美元。收盘价高于乐观情景。基准情景终值现值占股权价值 {pct(base["terminal_weight"])}。

## 关键未知

1. 活跃设备数。2026 财年 10-K 提到竞争对手的安装基数，没有给出苹果自己的数字。
2. 2026-09-26 到 2026-12-04 之间的股本变化。市值用的是财年末股本。
3. 一致预期和卖方目标价。本库没有外部预测来源。
4. 2016 与 2017 财年净现金。有价证券标签缺失。

## 研究判断

【研究判断】以 2026-12-04 的收盘价看，价格落在本库乐观假设之上。服务五年占比上升、回购仍在缩股，这两条有报表支持；硬件在 2026 财年重新加速，所以不能把增长引擎已经切换写成已验证结论。终值权重大，假设稍变，每股价值就会变。这里不给买卖建议。
"""


def main() -> None:
    write("05_财务/历史财务数据.md", history())
    write("01_投资驾驶舱/一页投资摘要.md", summary())
    write("Home.md", home())
    write("00_导航与规则/导航首页.md", nav())
    write("00_导航与规则/页面索引.md", index_page())
    write("00_导航与规则/维护契约.md", covenant())
    write("00_导航与规则/操作日志.md", log())
    write("01_投资驾驶舱/核心投资命题.md", theses_overview())
    write("01_投资驾驶舱/反方论证.md", bear_case())
    write("01_投资驾驶舱/市场预期与预期差.md", expectations())
    write("01_投资驾驶舱/研究待办.md", todos())
    write("02_原始资料/原始资料索引.md", sources_raw())
    write("03_公司/商业模式.md", business())
    write("03_公司/产品与服务.md", products())
    write("03_公司/地区与渠道.md", geos())
    write("03_公司/管理层与资本配置.md", governance())
    write("04_行业/行业与竞争格局.md", industry())
    write("04_行业/护城河与定价权.md", moat())
    write("04_行业/增长驱动树.md", drivers())
    write("05_财务/财务质量总览.md", quality())
    write("05_财务/预测与实际对照.md", forecast_gap())
    write("06_行业插件/硬件与服务关键指标.md", plugin())
    write("07_命题/命题一 服务与安装基数.md", thesis_one())
    write("07_命题/命题二 回购与每股增长.md", thesis_two())
    write("07_命题/命题三 硬件增长中枢.md", thesis_three())
    write("08_估值/估值方法选择.md", method())
    write("08_估值/三情景估值.md", scenarios())
    write("08_估值/反向估值.md", reverse())
    write("09_风险与催化剂/风险与证伪.md", risks())
    write("09_风险与催化剂/催化剂日历.md", catalysts())
    write("10_验证与跟踪/关键指标跟踪器.md", tracker())
    write("10_验证与跟踪/投资命题验证日志.md", thesis_log())
    write("10_验证与跟踪/财报更新记录.md", updates())
    write("11_决策与复盘/初始研究备忘录.md", memo())
    write("11_决策与复盘/判断变更记录.md", changes())
    write("12_来源库/来源索引.md", source_index())
    write("12_来源库/数据口径说明.md", definitions())
    write("13_模板/财报更新模板.md", template_update())
    write("13_模板/投资命题模板.md", template_thesis())
    write("13_模板/季度复盘模板.md", template_quarter())
    (ROOT / ".obsidian").mkdir(exist_ok=True)
    (ROOT / ".obsidian" / "app.json").write_text(
        '{\n  "alwaysUpdateLinks": true,\n  "newFileLocation": "current",\n  "showUnsupportedFiles": true,\n  "useMarkdownLinks": false\n}\n'
    )
    print("wiki pages written")


def home() -> str:
    return f"""# Apple Inc.

研究库对齐茅台 PRO 的 00–13 结构。数字来自本库保存的 SEC 原文和 2026-12-04 的 Nasdaq 收盘快照。

研究台：在 `苹果/` 目录运行 `python3 scripts/dashboard_server.py --port 8769`，打开 http://127.0.0.1:8769/ 。

[[导航首页]] · [[一页投资摘要]] · [[页面索引]]

本库只供研究，不构成投资建议。
"""


def nav() -> str:
    return f"""{fm(type="dashboard", related="[一页投资摘要, 核心投资命题, 三情景估值, 风险与证伪]", next_action="补 2027 财年第一季")}

# 苹果

> 一股一库：从已保存的 SEC 披露出发，把事实、命题、估值和证伪连在一起。

研究基准日 {AS_OF}。财务截至 2026-09-26，行情截至 2026-12-04。

## 驾驶舱

- [[一页投资摘要]] — 当前判断、价格和未知项
- [[核心投资命题]] — 三条可证伪命题
- [[反方论证]] — 价格、硬件加速和终值
- [[市场预期与预期差]] — 一致预期仍未知
- [[三情景估值]] · [[反向估值]]
- [[风险与证伪]] · [[催化剂日历]]
- 研究台在本机打开：`python3 scripts/dashboard_server.py --port 8769`，然后访问 http://127.0.0.1:8769/ 。直接双击 HTML 时，浏览器可能读不到数据。

## 商业认知

- [[商业模式]] · [[产品与服务]] · [[地区与渠道]]
- [[行业与竞争格局]] · [[护城河与定价权]]
- [[管理层与资本配置]] · [[增长驱动树]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]]
- [[硬件与服务关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]] · [[数据口径说明]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

## 当前结论状态

【研究判断】2026 财年收入和利润都创出本库窗口内的新高，服务占比高于五年前，期末股本少于五年前。2026-12-04 收盘价高于三套现金折现假设里的乐观每股价值。硬件 2026 财年重新增长，第三条命题仍待验证。详见 [[初始研究备忘录]]。

> 本库仅供研究，不构成投资建议，也不给出仓位。
"""


def index_page() -> str:
    return f"""{fm(type="index", related="[导航首页, 维护契约]", next_action="每次新增页面后同步更新")}

# 页面索引

## 00 导航与规则
[[导航首页]] · [[维护契约]] · [[页面索引]] · [[操作日志]]

## 01 投资驾驶舱
[[一页投资摘要]] · [[核心投资命题]] · [[反方论证]] · [[市场预期与预期差]] · [[研究待办]]

## 02 原始资料
[[原始资料索引]]

## 03 公司
[[商业模式]] · [[产品与服务]] · [[地区与渠道]] · [[管理层与资本配置]]

## 04 行业与竞争
[[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]

## 05 财务
[[财务质量总览]] · [[历史财务数据]] · [[预测与实际对照]]

## 06 行业插件
[[硬件与服务关键指标]]

## 07 投资命题
[[命题一 服务与安装基数]] · [[命题二 回购与每股增长]] · [[命题三 硬件增长中枢]]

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
"""


def covenant() -> str:
    return f"""{fm(type="governance", status="mature", related="[导航首页, 页面索引, 来源索引, 判断变更记录]", next_action="每季度执行勾稽")}

# 维护契约

## 独立性

本库必须自己取数。禁止把 `美股50` 或其他公司库的页面、数字和结论抄进这里。视觉样式可以沿用本地研究台，数据和判断不沿用。

## 角色

模型负责检索、拆解、计算、双链和提出问题。人确认长期假设、命题状态是否升级、管理层评价和投资结论。

## 六类内容

每条陈述标为：**事实、公司指引、公司陈述、外部预测、推断、假设、未知**。年报里的品牌、生态和竞争叙述是公司陈述。

## 证据等级

- `high`：10-K、10-Q，以及可从已保存 companyfacts 重复计算的数字
- `medium`：带日期的行情原始快照
- `low`：研究者推断
- `unverified`：未回溯原文

## 财务纪律

金额写明期间和单位。经营现金流减去资本开支叫简化股东现金，不叫自由现金流。没有日期的股价不能出现。估值保留悲观、基准、乐观和反向估值。目标价不能脱离假设单独出现。缺失不写成 0。

## 更新

新资料入库 → 重跑抽取 → 勾稽 → 改指标 → 对命题 → 看估值是否越界 → 人确认 → 写入 [[判断变更记录]]。已有 raw 文件不覆盖，除非显式刷新。
"""


def log() -> str:
    return f"""{fm(type="log", next_action="下次财报入库时在顶部追加")}

# 操作日志

## 2026-12-06 初建

下载 SEC companyfacts、submissions 和 2016–2026 财年 10-K 主文档。抽取年度、单季和产品地区收入。行情使用 Nasdaq 2026-12-04 收盘 345.87 美元的原始响应。写出 00–13 页面和本地研究台。勾稽见 `scripts/test_extract.py` 与 `scripts/test_valuation.py`。

未把其他公司库的结论写进本库。
"""


def theses_overview() -> str:
    status = VAL["theses"]["propositions"]
    return f"""{fm(type="thesis", evidence_level="medium", related="[命题一 服务与安装基数, 命题二 回购与每股增长, 命题三 硬件增长中枢]", next_action="用下一份 10-Q 复核状态")}

# 核心投资命题

三条都还没闭合。状态由 `scripts/valuation.py` 按 [[数据口径说明]] 里的规则从 extract 计算。

| 命题 | 状态 | 一句证据 |
|---|---|---|
| [[命题一 服务与安装基数]] | {status["服务与安装基数"]} | 服务占比高于 2021 财年，2026 财年服务收入仍增长，但占比低于 2025 财年 |
| [[命题二 回购与每股增长]] | {status["回购与每股增长"]} | 2026 财年末股本少于 2021 财年末，回购现金大于分红 |
| [[命题三 硬件增长中枢]] | {status["硬件增长中枢"]} | 2024–2026 硬件复合增速高于 5%，2026 财年硬件同比转强 |

没有一条被标成已验证。安装基数没有数字。硬件也没有连续三年同比达到 8%，所以第三条同样不是已证伪。
"""


def bear_case() -> str:
    base = VAL["scenarios"]["基准"]
    bull = VAL["scenarios"]["乐观"]
    return f"""{fm(type="analysis", evidence_level="medium", related="[一页投资摘要, 反向估值, 命题三 硬件增长中枢]", next_action="若收盘价或下一季硬件增速变化，重写这一页")}

# 反方论证

最强的反对意见不是需求已经消失，而是 **2026-12-04 的价格要求比最近五年现金复合增速更高的路径**。

【事实】收盘价 {money(VAL["price"]["close"])} 美元。基准每股价值 {money(base["per_share"])} 美元，乐观 {money(bull["per_share"])} 美元。反向测算在基准折现率和永续增长不变时，显式期增速要到 {rate(VAL["reverse_growth"])}，而最近五个财年简化股东现金的复合增速是 {rate(VAL["cash_cagr_5y"])}。

【事实】基准情景终值现值占股权价值 {pct(base["terminal_weight"])}。价格对第 10 年以后的增长很敏感。

【事实】2026 财年硬件收入同比 {yoy(LATEST["revenue"] - PRODUCT[2026]["services"], PREV["revenue"] - PRODUCT[2025]["services"])}，iPhone 同比 {yoy(PRODUCT[2026]["iphone"], PRODUCT[2025]["iphone"])}。若把苹果看成低增速的服务现金牛，这一年的报表不支持。

【事实】服务占比从 2025 财年的 {pct(PRODUCT[2025]["services"], PREV["revenue"])} 降到 2026 财年的 {pct(PRODUCT[2026]["services"], LATEST["revenue"])}。占比上升不是每一年都成立。

【未知】价格里有多少来自尚未归档的一致预期，本库没有这份外部预测。
"""


def expectations() -> str:
    return f"""{fm(type="analysis", evidence_level="medium", related="[反向估值, 一页投资摘要]", next_action="若取得带日期的一致预期，再填这一页")}

# 市场预期与预期差

【事实】能直接观察的定价是 2026-12-04 收盘价 {money(VAL["price"]["close"])} 美元，以及用 2026-09-26 期末股本算出的市值 {q1(VAL["market_cap"])} 亿美元。

【未知】卖方一致预期、目标价和预测修正。没有入库来源，不补数字。

【推断】在本库自己的反向估值里，这个市值对应的显式期现金增速是 {rate(VAL["reverse_growth"])}。这是模型反推，不是市场公开的一致预期。它高于最近五年 {rate(VAL["cash_cagr_5y"])} 的简化股东现金复合增速。预期差是否存在，要等有外部预测以后才能说。
"""


def todos() -> str:
    return f"""{fm(type="todo", next_action="跟踪 2027 财年第一季 10-Q")}

# 研究待办

1. 2027 财年第一季截至 2026 年 12 月下旬，研究日 {AS_OF} 尚未归档。归档后重跑抽取。
2. 若新的 10-K 或 10-Q 给出活跃设备数，记入 [[命题一 服务与安装基数]]，并保存原句。
3. 拆开回购的两个口径：现金流量表 {q1(LATEST["buybacks"])} 亿美元，附注里的 858 亿美元和 2.97 亿股。差额不要轧进同一个单元格。
4. 取得 2026-12-04 附近的股本，替换现在跨期相乘的市值。
5. 2016 和 2017 财年的有价证券改用哪一个 XBRL 标签，要先在原文里找到再补净现金。
"""


def sources_raw() -> str:
    return f"""{fm(type="source", next_action="新文件入库后补一行")}

# 原始资料索引

| 文件 | 内容 | 取得日 |
|---|---|---|
| `sec/raw/companyfacts.json` | SEC companyfacts，CIK 0000320193 | {AS_OF} |
| `sec/raw/submissions.json` | 申报索引 | {AS_OF} |
| `sec/raw/10k/` | 2016–2026 财年 10-K 主文档 | {AS_OF} |
| `sec/raw/nasdaq-aapl-20261120-20261205.json` | Nasdaq 日行情原始响应 | {AS_OF} |
| `sec/extract.json` | 抽取结果 | {AS_OF} |
| `08_估值/valuation.json` | 三情景和反向估值 | {AS_OF} |

10-K 清单见 `sec/raw/10k-index.json`。2026 财年 10-K 的 accession 是 0000320193-26-000026，报告期 2026-09-26，归档日 2026-11-03。
"""


def business() -> str:
    gm = pct(LATEST["gross_profit"], LATEST["revenue"])
    op = pct(LATEST["operating_income"], LATEST["revenue"])
    return f"""{fm(type="company", related="[产品与服务, 地区与渠道, 护城河与定价权]", next_action="下一份年报核对业务描述是否改写")}

# 商业模式

【公司陈述】2026 财年 10-K 开篇写：公司设计、制造并销售智能手机、个人电脑、平板、可穿戴和配件，并销售多种相关服务。财年在 9 月最后一个周六结束。来源：`2026-0000320193-26-000026.htm`。

【事实】收入确认在报表上分成产品和地理两类，两类都能加总到同一笔净销售额。2026 财年产品加服务等于收入 {q1(LATEST["revenue"])} 亿美元；五个地区相加也等于这笔收入。

【事实】2026 财年毛利率 {gm}，经营利润率 {op}，净利率 {pct(LATEST["net_income"], LATEST["revenue"])}。服务毛利率 {margin(PRODUCT[2026]["services"], PRODUCT[2026].get("cost_services"))}，产品毛利率 {margin(PRODUCT[2026]["products_total"], PRODUCT[2026].get("cost_products_total"))}。服务比产品更赚钱，但产品仍贡献大部分收入。

【事实】现金的主要出去方向是回购，不是资本开支。2026 财年资本开支 {q1(LATEST["capex"])} 亿美元，回购 {q1(LATEST["buybacks"])} 亿美元，分红 {q1(LATEST["dividends"])} 亿美元。

【推断】这是轻资本、把大部分简化股东现金分给股东的硬件加服务组合。推断依据是上面的开支结构，不是公司对护城河的自我描述。
"""


def products() -> str:
    rows = ["| 财年 | iPhone | Mac | iPad | 可穿戴家居与配件 | Other Products | 服务 | 服务占比 |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for fy in range(2016, 2027):
        row = PRODUCT[fy]
        total = YEAR[fy]["revenue"]
        rows.append(
            f"| {fy} | {q1(row.get('iphone'))} | {q1(row.get('mac'))} | {q1(row.get('ipad'))} | {q1(row.get('wearables'))} | {q1(row.get('other_products'))} | {q1(row.get('services'))} | {pct(row.get('services'), total)} |"
        )
    table = "\n".join(rows)
    return f"""{fm(type="company", related="[商业模式, 命题一 服务与安装基数, 命题三 硬件增长中枢]", next_action="用下一份年报更新 2027 列")}

# 产品与服务

金额是亿美元。2016 和 2017 财年的其余硬件在当时的 10-K 里叫 Other Products。2018 财年起，后来的归档改用 Wearables, Home and Accessories，本库不再把两个名字加在同一年。

{table}

## 2026 财年公司怎么解释

【公司陈述】iPhone 净销售额增加，是因为 Pro 机型销售更高。Mac 增加是因为笔记本销售更高。iPad 与可穿戴、家居和配件相对持平。服务增加主要来自广告和云服务。来源：2026 财年 10-K。

【事实】iPhone {q1(PRODUCT[2026]["iphone"])} 亿美元，同比 {yoy(PRODUCT[2026]["iphone"], PRODUCT[2025]["iphone"])}，占收入 {pct(PRODUCT[2026]["iphone"], LATEST["revenue"])}。服务 {q1(PRODUCT[2026]["services"])} 亿美元，同比 {yoy(PRODUCT[2026]["services"], PRODUCT[2025]["services"])}。

## 毛利率

【事实】10-K 毛利表：2026 财年产品毛利 1,396.6 亿美元，服务毛利 939.4 亿美元，合计 2,336.0 亿美元，与合并毛利一致。

| 财年 | 产品毛利率 | 服务毛利率 |
|---|---:|---:|
| 2024 | {margin(PRODUCT[2024]["products_total"], PRODUCT[2024].get("cost_products_total"))} | {margin(PRODUCT[2024]["services"], PRODUCT[2024].get("cost_services"))} |
| 2025 | {margin(PRODUCT[2025]["products_total"], PRODUCT[2025].get("cost_products_total"))} | {margin(PRODUCT[2025]["services"], PRODUCT[2025].get("cost_services"))} |
| 2026 | {margin(PRODUCT[2026]["products_total"], PRODUCT[2026].get("cost_products_total"))} | {margin(PRODUCT[2026]["services"], PRODUCT[2026].get("cost_services"))} |

2023 财年及更早的分项成本没有从同一套标签稳定取出，表上不补。

【未知】出货量和售价。年报给出的是金额，不是台数。
"""


def geos() -> str:
    rows = ["| 财年 | 美洲 | 欧洲 | 大中华 | 日本 | 亚太其余 |", "|---|---:|---:|---:|---:|---:|"]
    for fy in range(2016, 2027):
        row = GEO[fy]
        rows.append(
            f"| {fy} | {q1(row.get('americas'))} | {q1(row.get('europe'))} | {q1(row.get('greater_china'))} | {q1(row.get('japan'))} | {q1(row.get('rest_of_asia_pacific'))} |"
        )
    table = "\n".join(rows)
    return f"""{fm(type="company", related="[商业模式, 风险与证伪]", next_action="下一季若披露地区则追加；季报通常不披露")}

# 地区与渠道

金额是亿美元。五个地区每年都能加总到合并收入，容差在 100 万美元以内。

{table}

【事实】2026 财年大中华区 {q1(GEO[2026]["greater_china"])} 亿美元，同比 {yoy(GEO[2026]["greater_china"], GEO[2025]["greater_china"])}。2025 财年曾降到 {q1(GEO[2025]["greater_china"])} 亿美元。

【公司陈述】10-K 写：大中华区增加主要因为 iPhone 和 Mac，人民币相对美元走强带来有利影响。日本增加因为 iPhone，日元走弱带来不利影响。

【未知】直销与渠道商的收入拆分。本库没有从 10-K 抽出一张可复算的渠道表，所以不写直销占比。
"""


def governance() -> str:
    return f"""{fm(type="company", evidence_level="high", related="[命题二 回购与每股增长, 财务质量总览]", next_action="下一份 10-K 核对职务是否变化")}

# 管理层与资本配置

职务以 2026 财年 10-K 签字页为准，签署日 2026-11-03。本库不评价人物，只记报表上的配置。

【事实】John Ternus，首席执行官兼董事，主要行政负责人。Kevan Parekh，高级副总裁、首席财务官，主要财务负责人。Ben Borders，公司会计高级总监，主要会计负责人。Timothy D. Cook，董事、董事会执行主席。Arthur D. Levinson，首席独立董事。

【未知】这些职务何时换成现在的安排。签字页没有写交接日期，本库不补。

## 股东现金

【事实】2026 财年现金流量表：分红 {q1(LATEST["dividends"])} 亿美元，回购普通股 {q1(LATEST["buybacks"])} 亿美元。附注另写：回购 2.97 亿股，金额 858 亿美元。股权变动表里的回购金额也不等于现金流量表。三套数字都保留，不合成一个数。

【公司陈述】2026 年 4 月，公司宣布新的至多 1,000 亿美元回购计划，并把季度股息从 0.26 美元提高到 0.27 美元，2026 年 5 月起生效。2025 年 5 月 1 日的 1,000 亿美元计划，到 2026-09-26 还剩 140 亿美元。

【事实】简化股东现金 {q1(LATEST["simplified_cash"])} 亿美元。股份支付 {q1(LATEST["sbc"])} 亿美元已经从净利润扣除、又加回经营现金流。扣掉股份支付后的现金是 {q1(LATEST["cash_after_sbc"])} 亿美元。回购加分红 {q1(LATEST["buybacks"] + LATEST["dividends"])} 亿美元，低于这个扣减后的现金。差额没有全部变成净现金，因为债务、营运资本和其他投资也在变动。

【事实】期末流通股 {shares(LATEST["shares_end"])} 亿股，少于 2021 财年末的 {shares(YEAR[2021]["shares_end"])} 亿股。比较的两年都取自拆股之后的归档。
"""


def industry() -> str:
    return f"""{fm(type="industry", evidence_level="medium", related="[护城河与定价权, 反方论证]", next_action="没有新的公司点名竞争者时保持未知")}

# 行业与竞争格局

【公司陈述】2026 财年 10-K 把竞争写成：产品和服务市场竞争激烈，价格竞争强，毛利率有下行压力，产品性能持续改进，消费者和企业对价格敏感。公司还写自己在人工智能的开发和部署上与一批公司竞争，并已投入功能和相关基础设施。若功能做得不够快或不够省，可能损失份额。来源：`2026-0000320193-26-000026.htm`。

【事实】报表能看见的结构是产品和地区，不是对手的份额。2026 财年 iPhone 占收入 {pct(PRODUCT[2026]["iphone"], LATEST["revenue"])}，服务占 {pct(PRODUCT[2026]["services"], LATEST["revenue"])}，大中华区占 {pct(GEO[2026]["greater_china"], LATEST["revenue"])}。

【未知】智能手机、PC、平板和服务的第三方市场份额。未入库的 IDC 或其他行业报告不写进事实。
"""


def moat() -> str:
    return f"""{fm(type="industry", evidence_level="medium", related="[命题一 服务与安装基数, 商业模式]", next_action="有安装基数原句后再讨论转换成本")}

# 护城河与定价权

能从报表上看见的，是利润率和现金返回，不是品牌排名。

【事实】2026 财年毛利率 {pct(LATEST["gross_profit"], LATEST["revenue"])}，经营利润率 {pct(LATEST["operating_income"], LATEST["revenue"])}。服务毛利率 {margin(PRODUCT[2026]["services"], PRODUCT[2026].get("cost_services"))}，产品毛利率 {margin(PRODUCT[2026]["products_total"], PRODUCT[2026].get("cost_products_total"))}。服务毛利率连续三年高于产品，且 2024 到 2026 年上升。

【事实】资本开支只占收入 {pct(LATEST["capex"], LATEST["revenue"])}。公司不靠不断加资本开支来维持这组利润率。

【公司陈述】年报用生态、操作系统和竞争语言描述优势。这些句子是公司陈述。

【未知】用户是否因为转换成本留下。活跃设备数没有披露，不能把安装基数写成事实。定价权也还没有一张独立于毛利率的价格表。

【推断】高服务毛利率和低资本开支说明现有组合很赚钱。2026 财年收入增长的大头来自 iPhone，所以利润率还没有脱离硬件周期。
"""


def drivers() -> str:
    hardware_now = LATEST["revenue"] - PRODUCT[2026]["services"]
    hardware_prev = PREV["revenue"] - PRODUCT[2025]["services"]
    return f"""{fm(type="industry", related="[产品与服务, 命题三 硬件增长中枢]", next_action="把下一季的硬件和服务分开看")}

# 增长驱动树

2026 财年收入增加 {q1(LATEST["revenue"] - PREV["revenue"])} 亿美元。

| 驱动 | 2026 | 2025 | 增减 | 同比 |
|---|---:|---:|---:|---:|
| iPhone | {q1(PRODUCT[2026]["iphone"])} | {q1(PRODUCT[2025]["iphone"])} | {q1(PRODUCT[2026]["iphone"] - PRODUCT[2025]["iphone"])} | {yoy(PRODUCT[2026]["iphone"], PRODUCT[2025]["iphone"])} |
| 服务 | {q1(PRODUCT[2026]["services"])} | {q1(PRODUCT[2025]["services"])} | {q1(PRODUCT[2026]["services"] - PRODUCT[2025]["services"])} | {yoy(PRODUCT[2026]["services"], PRODUCT[2025]["services"])} |
| Mac | {q1(PRODUCT[2026]["mac"])} | {q1(PRODUCT[2025]["mac"])} | {q1(PRODUCT[2026]["mac"] - PRODUCT[2025]["mac"])} | {yoy(PRODUCT[2026]["mac"], PRODUCT[2025]["mac"])} |
| iPad | {q1(PRODUCT[2026]["ipad"])} | {q1(PRODUCT[2025]["ipad"])} | {q1(PRODUCT[2026]["ipad"] - PRODUCT[2025]["ipad"])} | {yoy(PRODUCT[2026]["ipad"], PRODUCT[2025]["ipad"])} |
| 可穿戴家居与配件 | {q1(PRODUCT[2026]["wearables"])} | {q1(PRODUCT[2025]["wearables"])} | {q1(PRODUCT[2026]["wearables"] - PRODUCT[2025]["wearables"])} | {yoy(PRODUCT[2026]["wearables"], PRODUCT[2025]["wearables"])} |
| 硬件合计 | {q1(hardware_now)} | {q1(hardware_prev)} | {q1(hardware_now - hardware_prev)} | {yoy(hardware_now, hardware_prev)} |
| 大中华区 | {q1(GEO[2026]["greater_china"])} | {q1(GEO[2025]["greater_china"])} | {q1(GEO[2026]["greater_china"] - GEO[2025]["greater_china"])} | {yoy(GEO[2026]["greater_china"], GEO[2025]["greater_china"])} |

【事实】收入增量里，iPhone 大于服务。地区里，大中华区的同比高于公司整体。

【推断】这一年的增长树仍以 iPhone 为主，服务是第二增长来源，不是唯一来源。
"""


def quality() -> str:
    return f"""{fm(type="finance", related="[历史财务数据, 命题二 回购与每股增长]", next_action="下一季单独看经营现金流是否跟着利润")}

# 财务质量总览

【事实】2026 财年净利润 {q1(LATEST["net_income"])} 亿美元，经营现金流 {q1(LATEST["cfo"])} 亿美元，比净利润多 {q1(LATEST["cfo"] - LATEST["net_income"])} 亿美元。资本开支 {q1(LATEST["capex"])} 亿美元。简化股东现金 {q1(LATEST["simplified_cash"])} 亿美元。这个差额不是自由现金流。

【事实】股份支付 {q1(LATEST["sbc"])} 亿美元。扣掉以后是 {q1(LATEST["cash_after_sbc"])} 亿美元。

【事实】资产 {q1(LATEST["assets"])} 亿美元，负债 {q1(LATEST["liabilities"])} 亿美元，股东权益 {q1(LATEST["equity"])} 亿美元，差额在 500 万美元容差内。净现金 {q1(LATEST["net_cash"])} 亿美元，等于现金及有价证券减去商业票据和长期债务的流动、非流动部分。

【事实】2025 财年经营现金流 {q1(PREV["cfo"])} 亿美元，低于 2024 财年的 {q1(YEAR[2024]["cfo"])} 亿美元，而 2026 财年又升到 {q1(LATEST["cfo"])} 亿美元。利润到现金不是一条直线。

【事实】研发 {q1(LATEST["rd"])} 亿美元，占收入 {pct(LATEST["rd"], LATEST["revenue"])}。销售及管理费用 {q1(LATEST["sga"])} 亿美元，占收入 {pct(LATEST["sga"], LATEST["revenue"])}。

2016–2017 财年净现金见 [[历史财务数据]] 的缺失说明。拆股前后的每股数不能连成一条 CAGR。
"""


def forecast_gap() -> str:
    return f"""{fm(type="finance", evidence_level="high", next_action="第一次写下预测后再填对照")}

# 预测与实际对照

尚无已登记的收入、利润或现金预测。这一页保持空白，不用后来的实际数倒推当初的预测。

下一笔可以登记的预测，是人确认过的 [[三情景估值]] 假设。确认之前，情景参数只算假设，不算预测记录。
"""


def plugin() -> str:
    return f"""{fm(type="plugin", related="[关键指标跟踪器, 产品与服务]", next_action="每季更新能从原文取得的行")}

# 硬件与服务关键指标

| 指标 | 2026 | 2025 | 怎么读 |
|---|---:|---:|---|
| 收入 | {q1(LATEST["revenue"])} | {q1(PREV["revenue"])} | 亿美元 |
| iPhone 占比 | {pct(PRODUCT[2026]["iphone"], LATEST["revenue"])} | {pct(PRODUCT[2025]["iphone"], PREV["revenue"])} | 金额占比，不是销量 |
| 服务占比 | {pct(PRODUCT[2026]["services"], LATEST["revenue"])} | {pct(PRODUCT[2025]["services"], PREV["revenue"])} | 2026 年下降 |
| 服务毛利率 | {margin(PRODUCT[2026]["services"], PRODUCT[2026].get("cost_services"))} | {margin(PRODUCT[2025]["services"], PRODUCT[2025].get("cost_services"))} | 高于产品 |
| 产品毛利率 | {margin(PRODUCT[2026]["products_total"], PRODUCT[2026].get("cost_products_total"))} | {margin(PRODUCT[2025]["products_total"], PRODUCT[2025].get("cost_products_total"))} | 2026 年回升 |
| 大中华区收入 | {q1(GEO[2026]["greater_china"])} | {q1(GEO[2025]["greater_china"])} | 同比 {yoy(GEO[2026]["greater_china"], GEO[2025]["greater_china"])} |
| 期末股本 | {shares(LATEST["shares_end"])} | {shares(PREV["shares_end"])} | 亿股 |
| 回购 | {q1(LATEST["buybacks"])} | {q1(PREV["buybacks"])} | 现金流量表 |
| 分红 | {q1(LATEST["dividends"])} | {q1(PREV["dividends"])} | 现金流量表 |
| 活跃设备 | 未知 | 未知 | 10-K 无数字 |

出货量、渠道库存和第三方份额都是未知。
"""


def thesis_one() -> str:
    return f"""{fm(type="thesis", evidence_level="medium", related="[产品与服务, 护城河与定价权, 反方论证]", next_action="看到安装基数原句，或服务占比再降一年，就改状态")}

# 命题一：服务与安装基数

> 核心主张：服务收入占比和更高的服务毛利率，能够支撑公司利润率。安装基数是否扩大，目前无法核验。

状态：**{VAL["theses"]["propositions"]["服务与安装基数"]}**。不能标成已验证，因为活跃设备数缺失。

## 支持证据

| 证据 | 等级 |
|---|---|
| 服务占收入从 2021 财年 {pct(PRODUCT[2021]["services"], YEAR[2021]["revenue"])} 升到 2026 财年 {pct(PRODUCT[2026]["services"], LATEST["revenue"])} | 事实 |
| 2026 财年服务收入同比 {yoy(PRODUCT[2026]["services"], PRODUCT[2025]["services"])} | 事实 |
| 2026 财年服务毛利率 {margin(PRODUCT[2026]["services"], PRODUCT[2026].get("cost_services"))}，产品毛利率 {margin(PRODUCT[2026]["products_total"], PRODUCT[2026].get("cost_products_total"))} | 事实 |
| 【公司陈述】服务增长主要来自广告和云服务 | 公司陈述 |

## 反对证据

| 证据 | 等级 |
|---|---|
| 服务占比 2025 财年 {pct(PRODUCT[2025]["services"], PREV["revenue"])}，2026 财年 {pct(PRODUCT[2026]["services"], LATEST["revenue"])}，降了一年 | 事实 |
| 2026 财年收入增量里 iPhone 大于服务 | 事实 |
| 安装基数没有数字 | 未知 |

## 证伪

服务占比连续两个完整财年下降，或服务收入同比为负。2026 财年只下降了一年，收入同比仍为正，所以还不是已证伪。

## 影响

【推断】若服务占比继续被硬件增速稀释，利润率仍可能维持，但“利润率越来越靠服务”这个说法会变弱。估值上，服务不应被单独加成，除非占比重新上升。
"""


def thesis_two() -> str:
    ni_cagr_note = "见历史表，不把拆股前的 EPS 放进这五年"
    return f"""{fm(type="thesis", evidence_level="high", related="[管理层与资本配置, 三情景估值]", next_action="若期末股本高于五年前，改为已证伪")}

# 命题二：回购与每股增长

> 核心主张：回购仍在减少股本，并且是每股指标快于公司整体利润的原因之一。

状态：**{VAL["theses"]["propositions"]["回购与每股增长"]}**。

## 支持证据

| 证据 | 等级 |
|---|---|
| 期末股本从 2021 财年 {shares(YEAR[2021]["shares_end"])} 亿股降到 2026 财年 {shares(LATEST["shares_end"])} 亿股 | 事实 |
| 2026 财年回购 {q1(LATEST["buybacks"])} 亿美元，分红 {q1(LATEST["dividends"])} 亿美元 | 事实 |
| 本库窗口内没有一年简化股东现金为负却仍在回购 | 事实 |
| 2021 到 2026 财年都在拆股之后的归档上，{ni_cagr_note} | 事实 |

## 反对证据

| 证据 | 等级 |
|---|---|
| 现金流量表回购与附注 858 亿美元不是同一个数 | 事实 |
| 2026 财年回购 {q1(LATEST["buybacks"])} 亿美元，低于 2025 财年的 {q1(PREV["buybacks"])} 亿美元 | 事实 |
| 2026-12-04 的市值仍用 2026-09-26 的股本 | 未知跨期股本 |

## 证伪

期末流通股高于五年前。目前没有发生。

## 影响

【推断】股本收缩会让同样的公司利润变成更高的每股利润。它不能单独证明 345.87 美元的价格便宜。估值页用的是现金，不是把回购机械加成进增速。
"""


def thesis_three() -> str:
    hardware = {fy: YEAR[fy]["revenue"] - PRODUCT[fy]["services"] for fy in (2024, 2025, 2026)}
    return f"""{fm(type="thesis", evidence_level="high", related="[增长驱动树, 反方论证]", next_action="再看两个完整财年的硬件同比")}

# 命题三：硬件增长中枢

> 要核的问题：硬件收入是否已经进入低个位数增长，从而使服务成为增长主引擎。

状态：**{VAL["theses"]["propositions"]["硬件增长中枢"]}**。这不是“硬件已经不行”的结论，而是这条结论还没有被验证。

## 证据

| 财年 | 硬件收入 | 同比 |
|---|---:|---:|
| 2024 | {q1(hardware[2024])} | {yoy(hardware[2024], YEAR[2023]["revenue"] - PRODUCT[2023]["services"])} |
| 2025 | {q1(hardware[2025])} | {yoy(hardware[2025], hardware[2024])} |
| 2026 | {q1(hardware[2026])} | {yoy(hardware[2026], hardware[2025])} |

【事实】2024 到 2026 财年硬件复合增速 {rate(VAL["theses"]["hardware_cagr_3y"])}，服务复合增速 {rate(VAL["theses"]["services_cagr_3y"])}。规则要求硬件复合增速低于 5% 且低于服务，才算部分验证。9.8% 不满足。

【事实】最近三个硬件同比也没有都达到 8%，所以同样不是已证伪。2024 财年为负，2025 财年低个位数，2026 财年跳到两位数。

## 证伪与验证

- 部分验证：最近三个完整财年的硬件复合增速低于 5%，且同期服务复合增速更高。
- 已证伪：最近三个完整财年的硬件同比都达到或超过 8%。那种情况下，“硬件已经低增长”这个主张不成立。

## 影响

【推断】2026 财年不能把苹果的增长中枢改写成服务。估值若只用一条平滑的低增速，会错过硬件年与硬件年之间的摆动。
"""


def method() -> str:
    return f"""{fm(type="valuation", evidence_level="medium", related="[三情景估值, 反向估值, 数据口径说明]", next_action="人确认折现率之前，这些参数保持假设")}

# 估值方法选择

用简化股东现金折现，不用市盈率当主方法。

【定义】简化股东现金 = 经营现金流 − 购建固定资产支付的现金。它不是自由现金流，也不是归母自由现金流。股份支付另列。

2026 财年这笔现金是 {q1(LATEST["simplified_cash"])} 亿美元。净现金 {q1(LATEST["net_cash"])} 亿美元。期末股本 {shares(LATEST["shares_end"])} 亿股，日期 2026-09-26。

显式期 10 年。第 t 年现金 = 基期现金 × (1+g)^t。终值 = 第 10 年现金 × (1+永续增长) / (折现率 − 永续增长)，再折现 10 年。第 10 年现金已经在显式期里，终值不再算一遍。股权价值 = 两段现值 + 净现金。每股价值 = 股权价值 / 期末股本。

折现率必须大于永续增长。三套 g 由最近五年现金复合增速 {rate(VAL["cash_cagr_5y"])} 夹出来，夹取规则写在 [[数据口径说明]]。这些 g、折现率和永续增长都是假设。

市盈率只作旁注：收盘价 {money(VAL["price"]["close"])} 美元除以 2026 财年稀释 EPS {money(LATEST["eps_diluted"])} 美元，等于 {Decimal(str(VAL["price"]["close"] / LATEST["eps_diluted"])).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)} 倍。这不是目标价。
"""


def scenarios() -> str:
    lines = []
    for name in ("悲观", "基准", "乐观"):
        row = VAL["scenarios"][name]
        lines.append(
            f"| {name} | {rate(row['g'])} | {rate(row['g_term'])} | {rate(row['r'])} | {money(row['per_share'])} | {q1(row['equity_value'])} | {pct(row['terminal_weight'])} |"
        )
    table = "\n".join(lines)
    return f"""{fm(type="valuation", evidence_level="medium", related="[估值方法选择, 反向估值, 一页投资摘要]", next_action="人若修改折现率，在判断变更记录里留下旧值")}

# 三情景估值

> 每股价值是假设的输出，不是目标价，也不是买卖区间。

基期是 2026 财年简化股东现金 {q1(VAL["c0"])} 亿美元。净现金 {q1(VAL["net_cash"])} 亿美元。股本 {shares(VAL["shares"])} 亿股。

| 情景 | 显式增速 g | 永续增长 | 折现率 | 每股价值（美元） | 股权价值（亿美元） | 终值现值占比 |
|---|---:|---:|---:|---:|---:|---:|
{table}

收盘价 {money(VAL["price"]["close"])} 美元（{VAL["price"]["date"]}）高于乐观情景的 {money(VAL["scenarios"]["乐观"]["per_share"])} 美元。

【假设】悲观 g 是五年现金复合增速减 2 个百分点，夹在 −5% 和 4%。基准 g 夹在 0 和 8%。乐观 g 是复合增速加 2 个百分点，夹在 2% 和 12%。折现率分别是 9%、8%、7%，永续增长分别是 1.5%、2.5%、3%。没有人确认之前，它们只是研究预设。

【推断】基准情景六成以上的股权价值来自终值。把这组数字当成精确内在价值会过头。
"""


def reverse() -> str:
    return f"""{fm(type="valuation", evidence_level="medium", related="[三情景估值, 市场预期与预期差]", next_action="股本更新后重算市值")}

# 反向估值

固定基准情景的折现率 8% 和永续增长 2.5%，在 −20% 到 25% 的显式增速里求解，使股权价值等于市值。

【事实】市值 {q1(VAL["market_cap"])} 亿美元 = 收盘价 {money(VAL["price"]["close"])} 美元 × 2026-09-26 期末股本。两个日期不同。

【结果】显式期增速 {rate(VAL["reverse_growth"])}。最近五年简化股东现金复合增速是 {rate(VAL["cash_cagr_5y"])}。

【推断】要让这套折现假设解释当前市值，未来十年的现金增速需要明显高于刚过去的五年。若实际增速靠近五年历史，价格就高于本库基准价值。这仍是模型输出，不是市场给出的官方预期。
"""


def risks() -> str:
    return f"""{fm(type="risk", evidence_level="medium", related="[反方论证, 命题三 硬件增长中枢, 地区与渠道]", next_action="下一季核对大中华区和 iPhone")}

# 风险与证伪

| 风险 | 现在能看见的 | 什么情况算伤到命题 |
|---|---|---|
| 价格已经反映更高增长 | 收盘价高于乐观每股价值 | 不是命题证伪，是安全边际不存在 |
| 硬件周期 | 2026 财年 iPhone 同比 {yoy(PRODUCT[2026]["iphone"], PRODUCT[2025]["iphone"])} | 若随后两年硬件同比转负，增长树要改 |
| 服务占比回落 | 2026 财年占比低于 2025 财年 | 再降一年则命题一达到证伪条件 |
| 大中华区 | 2026 财年反弹，2025 财年曾下降 | 公司把 2026 年的增加部分归因于汇率和机型，需求本身仍要跟踪 |
| 回购口径 | 现金流、附注、权益表三个数 | 用错口径会高估或低估返回股东的现金 |
| 股本跨期 | 市值用 9 月 26 日股本 | 其间若继续回购，市值被高估 |
| 人工智能投入 | 【公司陈述】10-K 把竞争和基础设施投资写成风险 | 还没有单独的资本开支拆分，不能量化 |
| 拆股序列 | 2018 财年 EPS 与期末股本的归档日不同 | 用错序列会算出虚假的每股增长 |

第三方份额、渠道库存和下一季财报日期都是未知。
"""


def catalysts() -> str:
    return f"""{fm(type="calendar", next_action="只在原文出现日期时追加")}

# 催化剂日历

只记原文里的日期。不编造下一次财报发布时间。

| 日期 | 事项 | 来源 |
|---|---|---|
| 2020-08-24 | 四比一拆股的股权登记日 | 2020 财年 10-K |
| 2020-08-28 | 拆股生效 | 2020 财年 10-K |
| 2026-04 | 新的至多 1,000 亿美元回购，季度股息提到 0.27 美元 | 2026 财年 10-K，月份没有具体日 |
| 2026-05 | 新股息开始；2025 年 5 月 1 日的回购计划到财年末还剩 140 亿美元 | 2026 财年 10-K |
| 2026-09-26 | 2026 财年截止 | 10-K 封面 |
| 2026-11-03 | 10-K 签署并归档 | submissions 与签字页 |
| 2026-12-04 | 本库采用的收盘价 | Nasdaq 原始响应 |
| 未知 | 2027 财年第一季报告日 | 研究日尚未归档，原文没有给出下一次发布日 |

【公司陈述】财年在 9 月最后一个周六结束。按这个规则，2027 财年大约在 2027 年 9 月结束，具体周六以届时日历为准，本库不先写死。
"""


def tracker() -> str:
    return f"""{fm(type="tracker", related="[硬件与服务关键指标, 投资命题验证日志]", next_action="2027 财年第一季只更新有披露的行")}

# 关键指标跟踪器

| 指标 | 最近值 | 对比 | 阈值 | 状态 |
|---|---:|---|---|---|
| 服务收入同比 | {yoy(PRODUCT[2026]["services"], PRODUCT[2025]["services"])} | 2026 vs 2025 | 转负则伤及命题一 | 未触发 |
| 服务占比 | {pct(PRODUCT[2026]["services"], LATEST["revenue"])} | 2025 年为 {pct(PRODUCT[2025]["services"], PREV["revenue"])} | 连续两年下降则命题一证伪 | 只降了一年 |
| 硬件同比 | {yoy(LATEST["revenue"] - PRODUCT[2026]["services"], PREV["revenue"] - PRODUCT[2025]["services"])} | 2024 到 2026 | 三年复合低于 5% 才支持“低增长” | 未达到 |
| 期末股本 | {shares(LATEST["shares_end"])} 亿股 | 2021 财年 {shares(YEAR[2021]["shares_end"])} | 高于五年前则命题二证伪 | 未触发 |
| 回购是否大于分红 | 是 | {q1(LATEST["buybacks"])} 对 {q1(LATEST["dividends"])} | 命题二的伴随条件 | 成立 |
| 简化股东现金 | {q1(LATEST["simplified_cash"])} | 五年复合 {rate(VAL["cash_cagr_5y"])} | 为负仍回购则写入反对证据 | 未发生 |
| 收盘价相对乐观价值 | 高于 | {money(VAL["price"]["close"])} 对 {money(VAL["scenarios"]["乐观"]["per_share"])} | 只观察，不触发买卖 | 高于 |
"""


def thesis_log() -> str:
    return f"""{fm(type="log", next_action="状态变化时追加，不删旧行")}

# 投资命题验证日志

| 日期 | 命题 | 状态 | 依据 |
|---|---|---|---|
| {AS_OF} | 命题一 | {VAL["theses"]["propositions"]["服务与安装基数"]} | 服务占比高于五年前，收入同比为正；2026 年占比回落一年；无安装基数 |
| {AS_OF} | 命题二 | {VAL["theses"]["propositions"]["回购与每股增长"]} | 期末股本低于五年前，回购大于分红 |
| {AS_OF} | 命题三 | {VAL["theses"]["propositions"]["硬件增长中枢"]} | 三年硬件复合增速 {rate(VAL["theses"]["hardware_cagr_3y"])}，未低于 5% |
"""


def updates() -> str:
    return f"""{fm(type="log", next_action="下次 10-Q 或 10-K 归档后追加")}

# 财报更新记录

| 日期 | 文件 | 做了什么 |
|---|---|---|
| {AS_OF} | 2016–2026 财年 10-K，以及 companyfacts 中的 10-Q | 建立基线。最新完整财年是 2026-09-26，归档日 2026-11-03 |
"""


def memo() -> str:
    return f"""{fm(type="memo", evidence_level="medium", related="[一页投资摘要, 三情景估值, 判断变更记录]", next_action="人确认是否接受这三套折现假设")}

# 初始研究备忘录

研究日 {AS_OF}。材料是 SEC companyfacts、2016 财年起的 10-K，以及 Nasdaq 2026-12-04 收盘价。

苹果 2026 财年收入 {q1(LATEST["revenue"])} 亿美元，净利润 {q1(LATEST["net_income"])} 亿美元，经营现金流 {q1(LATEST["cfo"])} 亿美元。iPhone 仍是最大的收入项和这一年最大的增量。服务毛利率更高，占比高于五年前，但 2026 财年被硬件增速稀释。股本在五年里下降，回购远大于分红。

把简化股东现金按历史附近的增速折现，三套假设的每股价值都低于 345.87 美元的收盘价。乐观情景只低大约 4 美元，基准情景低得更多，而且基准价值里约 {pct(VAL["scenarios"]["基准"]["terminal_weight"])} 来自终值。因此这不是一个“价格已经低于现金价值”的起点。

职务上，2026-11-03 的签字页里首席执行官是 John Ternus，Timothy D. Cook 是董事会执行主席。交接时间未知。

未做的事：没有一致预期，没有安装基数，没有把 2016 年的每股数和现在的每股数接成一条线，没有给出买卖建议。
"""


def changes() -> str:
    return f"""{fm(type="log", next_action="只追加，不改旧行")}

# 判断变更记录

| 日期 | 事项 | 旧 | 新 | 原因 |
|---|---|---|---|---|
| {AS_OF} | 初建 | 无 | 三条命题分别为部分验证、部分验证、待验证；收盘价高于乐观每股价值 | 第一版抽取和估值。尚无先前判断可改 |
"""


def source_index() -> str:
    return f"""{fm(type="source", related="[原始资料索引, 数据口径说明]", next_action="新来源追加一行")}

# 来源索引

| 编号 | 来源 | 日期 | 用途 | 等级 |
|---|---|---|---|---|
| S-FACTS | SEC companyfacts CIK 0000320193 | 下载于 {AS_OF} | 三表、股本、现金流 | high |
| S-10K-2026 | 10-K aapl-20260926.htm，归档 2026-11-03 | 报告期 2026-09-26 | 产品、地区、毛利、职务、回购附注 | high |
| S-10K-2016-2025 | `02_原始资料/sec/raw/10k/` 中其余年报 | 各归档日 | 历史拆分和 2020 年拆股表述 | high |
| S-PRICE-20261204 | Nasdaq historical quote | 2026-12-04 收盘 | 股价和市值 | medium |

外部预测没有编号，因为还没有来源。
"""


def definitions() -> str:
    return f"""{fm(type="method", related="[历史财务数据, 估值方法选择]", next_action="改口径时先改脚本再改本页")}

# 数据口径说明

抽取脚本 `scripts/sec_extract.py`。估值脚本 `scripts/valuation.py`。展示用亿美元、一位小数，一半向上取整。每股美元保留两位。

年度流量取 10-K，期间长度 350 到 380 天。单季优先取 10-Q 里 80 到 100 天、且截止月份落在该财季的事实。苹果的现金流量表经常只标记半年或前三季累计；这时单季等于累计减去此前各季，并在来源里标明。第四季等于财年减去前三季。资产负债表不差分。同一截止日有多条事实时，取归档日最晚的一条。

收入优先用 `RevenueFromContractWithCustomerExcludingAssessedTax`，2016 财年这条标签没有年度数，改用 `SalesRevenueNet`。

简化股东现金 = 经营现金流 − 资本开支。净现金 = 现金 + 流动有价证券 + 非流动有价证券 − 商业票据 − 一年内到期长期债务 − 长期债务。任一项缺失，则净现金为空。

五年现金复合增速 = (C_2026 / C_2022) ^ (1/4) − 1。三个财年的硬件复合增速用 2024 到 2026，指数是 1/2。

估值预设：

- 悲观：g = clamp(cagr − 0.02, −0.05, 0.04)，永续 1.5%，折现 9%
- 基准：g = clamp(cagr, 0, 0.08)，永续 2.5%，折现 8%
- 乐观：g = clamp(cagr + 0.02, 0.02, 0.12)，永续 3%，折现 7%

clamp(x, lo, hi) = min(max(x, lo), hi)。

命题一：服务占比高于五年前且最近一年服务收入同比增长，为部分验证。占比连续两年下降或收入同比为负，为已证伪。没有安装基数或服务毛利率时，不能升到已验证。

命题二：期末股本少于五年前且回购大于分红，为部分验证。期末股本高于五年前，为已证伪。

命题三：最近三个财年硬件复合增速低于 5% 且低于服务，为部分验证。最近三个财年硬件同比都达到或超过 8%，为已证伪。
"""


def template_update() -> str:
    return f"""{fm(type="template", status="mature", next_action="复制本页再填新报告")}

# 财报更新模板

- 报告期、归档日、文件名
- 收入、毛利、经营利润、净利润、经营现金流：实际、上年同期、差额
- 产品与地区：只填原文有的表
- 对三条命题：支持、反对、状态是否改变
- 对估值：基期现金和净现金变了多少，每股价值是否越过收盘价
- 未知项保持空白
"""


def template_thesis() -> str:
    return f"""{fm(type="template", status="mature", next_action="新命题先填这张表")}

# 投资命题模板

- 主张
- 支持证据与反对证据，各标等级
- 验证指标、当前值、阈值
- 证伪条件
- 状态：待验证、部分验证、已验证、已证伪、已失效
- 对利润和估值的影响，只写推断
"""


def template_quarter() -> str:
    return f"""{fm(type="template", status="mature", next_action="每季复制一次")}

# 季度复盘模板

- 单季与上年同季，不把累计数当成单季
- 第四季若由全年减去前三季得到，要标明
- 资产负债表用期末数
- 命题状态变化写入 [[判断变更记录]]
- 没有行情日期就不比较价格
"""


if __name__ == "__main__":
    main()
