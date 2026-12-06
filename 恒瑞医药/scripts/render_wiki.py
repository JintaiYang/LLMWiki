"""从 extract.json 与 valuation.json 写恒瑞医药研究库。数字不手填。"""
import json
import re
from pathlib import Path
import common
import propositions

ROOT = Path(__file__).resolve().parents[1]
COMPANY = "江苏恒瑞医药股份有限公司"
TICKER = "600276.SH"
AS_OF = "2026-12-06"
PORT = 8778


def yi(value):
    return common.yuan_to_yi(value) or "—"


def money(value):
    return common.yuan_per_share(value) or "—"


def pct(part, whole):
    if part is None or whole is None or whole <= 0:
        return "—"
    return f"{part / whole * 100:.1f}%"


def front(kind, evidence, related, action, status="growing"):
    related_text = ", ".join(related)
    return (
        f"---\ntype: {kind}\ncompany: {COMPANY}\nticker: {TICKER}\nstatus: {status}\n"
        f"evidence_level: {evidence}\nas_of: {AS_OF}\nlast_verified: {AS_OF}\n"
        f"related: [{related_text}]\nnext_action: \"{action}\"\n---\n\n"
    )


def write(rel, text):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def annual_rows(extract):
    rows = []
    for period in sorted(extract["annual"]):
        row = extract["annual"][period]
        if row.get("displayed") and row.get("revenue") is not None:
            rows.append(row)
    return rows


def source_id(quotes):
    title = (quotes or {}).get("title") or ""
    match = re.search(r"(20\d{2})", title)
    return f"HR-{match.group(1)}AR" if match else "HR-AR"


def say(quotes, sid, key):
    item = ((quotes or {}).get("items") or {}).get(key)
    if not item:
        return "未知。"
    return f"{item['label']}，[{sid} p.{item['page']}]：{item['text']}"


def main():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    status = propositions.proposition_status(extract)
    latest_key = valuation["latest"]
    latest = extract["annual"][latest_key]
    rows = [row for row in annual_rows(extract) if row["period"] >= "20161231"]
    quotes = extract.get("quotes") or {}
    sid = source_id(quotes)
    price = extract.get("price") or {}
    if price.get("close") is not None:
        price_text = f"{price['close']} 元（{price['date']}，不复权，来源 {price.get('source', '行情快照')}）"
    else:
        price_text = "未知"

    history = [
        "| 报告期 | 营业收入 | 归母净利润 | 研发费用 | 销售费用 | 经营现金流 | 简化股东现金 | 现金分红 | 勾稽 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    ratio_lines = [
        "| 报告期 | 研发费用率 | 销售费用率 | 毛利率 |",
        "|---|---:|---:|---:|",
    ]
    for row in rows:
        history.append(
            f"| {row['period'][:4]} | {yi(row.get('revenue'))} | {yi(row.get('net_income_parent'))} | {yi(row.get('rd'))} | {yi(row.get('selling'))} | {yi(row.get('cfo'))} | {yi(row.get('owner_cash'))} | {yi(row.get('dividend'))} | {row.get('identity')} |"
        )
        ratio_lines.append(
            f"| {row['period'][:4]} | {pct(row.get('rd'), row.get('revenue'))} | {pct(row.get('selling'), row.get('revenue'))} | {pct(row.get('gross_profit'), row.get('revenue'))} |"
        )
    innov_lines = [
        "| 财年 | 创新药销售收入（亿元） | 原文是否写明含税 | 原文是否写明不含许可 | 页码 |",
        "|---|---:|---|---|---:|",
    ]
    for period in sorted(extract.get("innovative") or {}):
        item = extract["innovative"][period]
        innov_lines.append(
            f"| {period[:4]} | {yi(item.get('value'))} | {'是' if item.get('includes_tax') else '未写明'} | {'是' if item.get('ex_license') else '未写明'} | {item.get('page')} |"
        )
    innov_table = "\n".join(innov_lines) if extract.get("innovative") else "年报句子里没有解析出创新药销售收入。"
    block = extract.get("segments", {}).get(latest_key) or {}

    def line_table(title, lines):
        if not lines:
            return f"{title}：未知。"
        body = [f"| 项目 | 收入（亿元） | 毛利率 | 页码 |", "|---|---:|---:|---:|"]
        for line in lines:
            margin = "—" if line.get("gross_margin") is None else f"{line['gross_margin']:.2f}%"
            body.append(f"| {line['name']} | {yi(line.get('revenue'))} | {margin} | {line.get('page')} |")
        return title + "\n\n" + "\n".join(body)

    scenario_lines = [
        "| 情景 | 增速 g | 永续增长 | 折现率 | 每股价值 | 市盈率参照 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    labels = {"pessimistic": "悲观", "base": "基准", "optimistic": "乐观"}
    for key, label in labels.items():
        item = valuation["scenarios"][key]
        growth = "—" if item["g"] is None else f"{item['g'] * 100:.1f}%"
        scenario_lines.append(
            f"| {label} | {growth} | {item['g_term'] * 100:.1f}% | {item['r'] * 100:.0f}% | {money(item['per_share'])} | {money(item['pe_value'])} |"
        )
    cagr = "—" if valuation["cagr5"] is None else f"{valuation['cagr5'] * 100:.1f}%"
    reverse = valuation["reverse"]
    reverse_text = reverse["status"] if reverse.get("g") is None else f"{reverse['g'] * 100:.1f}%（{reverse['status']}）"

    notes = []
    for row in annual_rows(extract):
        if row.get("identity") == "round":
            notes.append(f"- {row['period']} 勾稽差 {row.get('identity_gap')} 元，记为舍入。")
        if row.get("gross_profit_source") == "reported_diff":
            notes.append(f"- {row['period']} 毛利与收入减成本的差额超过 100 万元，保留报表毛利。")
    note_text = "\n".join(notes) or "展示年度没有超过舍入阈值的勾稽差，也没有毛利差额备注。"
    innov_now = (extract.get("innovative") or {}).get(latest_key)

    write("Home.md", front("dashboard", "high", ["导航首页"], "打开研究台核对最新财年") + f"""# 恒瑞医药

上市主体是江苏恒瑞医药股份有限公司，{TICKER}。研究台：在 `恒瑞医药/` 目录运行 `python3 scripts/dashboard_server.py --port {PORT}`，打开 http://127.0.0.1:{PORT}/ 。

入口见 [[导航首页]]。本库只记录研究，不给出买卖或仓位。
""")
    write("00_导航与规则/导航首页.md", front("dashboard", "high", ["一页投资摘要", "事实底账", "三情景估值"], "每季更新后回到本页") + f"""# 恒瑞医药

> 一股一库。结构对齐茅台 Pro：事实、命题、估值、证伪连在同一套页面里。药企多出来的跟踪是创新药收入、研发强度、许可收入和支付方政策。股价：{price_text}。

## 驾驶舱

- [[一页投资摘要]]
- [[核心投资命题]]
- [[反方论证]]
- [[市场预期与预期差]]
- [[三情景估值]] · [[反向估值]]
- [[风险与证伪]] · [[催化剂日历]]

## 商业认知

- [[商业模式]] · [[产品与管线]] · [[渠道与支付方]]
- [[行业与竞争格局]] · [[护城河与定价权]] · [[增长驱动树]]
- [[管理层与资本配置]]

## 量化验证

- [[财务质量总览]] · [[历史财务数据]] · [[事实底账]]
- [[创新药关键指标]] · [[关键指标跟踪器]]
- [[预测与实际对照]] · [[财报更新记录]]

## 研究治理

- [[维护契约]] · [[页面索引]] · [[来源索引]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

研究台：`python3 scripts/dashboard_server.py --port {PORT}`，然后打开 http://127.0.0.1:{PORT}/ 。

> 本库仅供研究。
""")
    write("00_导航与规则/维护契约.md", front("governance", "high", ["导航首页", "来源索引", "判断变更记录"], "每季度执行健康检查", "mature") + """# 维护契约

本库从巨潮原文和本库 AKShare 快照重建事实。同级 Vault 的页面、表格和结论不是证据。

LLM 负责检索、拆解、计算、双链和提问。长期假设、命题的人工确认、管理层评价、估值参数和投资结论留给人确认。脚本写入的命题状态标明「机械状态，待人确认」。

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的份额、排名和竞争叙述是公司陈述。

证据等级：`high` 为已入库定期报告或可重复计算的三表结果；`medium` 为单一权威来源或带日期的收盘价；`low` 为研究者推断；`unverified` 为未回溯原文。

药企口径另有四条：

- 利润表「研发费用」是费用化金额。年报「研发投入」通常还包含资本化部分，两者不能互换。
- 创新药销售收入只有原文句子解析成功才入库。公司若写明含税、不含对外许可，页面保留这两个限定，不把它除以不含税的营业收入。
- 对外许可的首付款按原文记载。不把多笔美元首付款自行加总成人民币。
- 股权价值折现简化股东现金。不把管线做成 rNPV，也不把货币资金加进股权价值。

简化股东现金 = 经营现金流 − 资本开支。它不是自由现金流。含利息的股利支付行不当成现金分红。没有日期的股价不进页面。

新资料入库 → 提取事实 → 更新指标 → 关联命题 → 检查证伪 → 记录判断变更。不删除旧判断。双链只写文件名。
""")
    pages = [
        "导航首页", "维护契约", "页面索引", "操作日志", "Home",
        "一页投资摘要", "核心投资命题", "反方论证", "市场预期与预期差", "研究待办",
        "原始资料索引", "商业模式", "产品与管线", "渠道与支付方", "管理层与资本配置",
        "行业与竞争格局", "护城河与定价权", "增长驱动树",
        "事实底账", "财务质量总览", "历史财务数据", "预测与实际对照",
        "创新药关键指标", "命题一 创新药收入", "命题二 研发投入", "命题三 利润到现金",
        "估值方法选择", "三情景估值", "反向估值", "风险与证伪", "催化剂日历",
        "关键指标跟踪器", "投资命题验证日志", "财报更新记录",
        "初始研究备忘录", "判断变更记录", "来源索引", "数据口径说明",
        "财报更新模板", "投资命题模板", "季度复盘模板", "验收_20261206",
    ]
    write("00_导航与规则/页面索引.md", front("index", "high", ["导航首页", "维护契约"], "每次新增页面后同步更新") + "# 页面索引\n\n" + "\n".join(f"- [[{name}]]" for name in pages) + "\n")
    write("00_导航与规则/操作日志.md", front("log", "high", ["页面索引"], "每次入库追加一条") + f"""# 操作日志

## {AS_OF}

建立恒瑞医药研究库。三表来自 AKShare `stock_financial_report_sina`（`sh600276`）。东财日线没有取到，收盘价改用腾讯不复权日线，日期不晚于 2026-12-04。创新药收入、治疗领域、首付款和分红预案摘自已入库巨潮定期报告。8776 和 8777 已被其他研究台占用，本库研究台使用 {PORT}。
""")
    write("01_投资驾驶舱/一页投资摘要.md", front("dashboard", "medium", ["核心投资命题", "三情景估值", "风险与证伪"], "人确认三条机械状态") + f"""# 一页投资摘要

> 研究摘要。股价为{price_text}。每股价值只和 [[三情景估值]] 里的假设一起出现。

## 公司画像

- 证券：{COMPANY} {TICKER}
- 最新完整财年：{latest_key[:4]}
- 营业收入：{yi(latest.get('revenue'))} 亿元。事实，见 [[事实底账]]
- 归母净利润：{yi(latest.get('net_income_parent'))} 亿元
- 研发费用：{yi(latest.get('rd'))} 亿元，费用率 {pct(latest.get('rd'), latest.get('revenue'))}
- 经营现金流：{yi(latest.get('cfo'))} 亿元
- 简化股东现金：{yi(latest.get('owner_cash'))} 亿元
- 现金分红：{yi(latest.get('dividend'))} 亿元。现金流量表里带利息的支付行没有计入。
- 创新药销售收入：{yi((innov_now or {}).get('value'))} 亿元。口径见 [[命题一 创新药收入]]
- 股价：{price_text}

## 三条命题的机械状态

| 命题 | 机械状态 |
|---|---|
| [[命题一 创新药收入]] | {status['prop1']['status']}，待人确认 |
| [[命题二 研发投入]] | {status['prop2']['status']}，待人确认 |
| [[命题三 利润到现金]] | {status['prop3']['status']}，待人确认 |

机械状态由 `scripts/propositions.py` 计算。已验证留给人改。
""")
    write("01_投资驾驶舱/核心投资命题.md", front("thesis", "medium", ["命题一 创新药收入", "命题二 研发投入", "命题三 利润到现金"], "人确认机械状态") + f"""# 核心投资命题

药企的问题和白酒不同。这里问的是创新药有没有接上收入、研发有没有继续投入，以及高研发之下还有没有股东现金。

| 命题 | 问题 | 机械状态 |
|---|---|---|
| [[命题一 创新药收入]] | 创新药销售收入是否高于五年前并且仍在增长 | {status['prop1']['status']} |
| [[命题二 研发投入]] | 利润表研发费用是否高于五年前并且仍在增长 | {status['prop2']['status']} |
| [[命题三 利润到现金]] | 简化股东现金和现金分红是否都为正 | {status['prop3']['status']} |

状态待人确认。
""")
    write("01_投资驾驶舱/反方论证.md", front("thesis", "medium", ["命题一 创新药收入", "风险与证伪"], "用下一份年报核对创新药口径") + f"""# 反方论证

{say(quotes, sid, "vbp")}

这是公司对行业环境的叙述。集采降价的金额、丢标的品种，本库没有从原文拆成一张表，写未知。

创新药销售收入若原文写的是含税，就不能直接除以利润表里的不含税营业收入。公司自己写的「占药品销售收入比重」可以引用，不能改算。见 [[命题一 创新药收入]]。

许可首付款会抬高单年收入和经营现金流，下一期可以不出现。{say(quotes, sid, "cfo_reason")}

推断：把某一年的许可收入当成可持续增速，会高估简化股东现金。估值页因此把历史复合增速只当作假设的起点。

研发费用率高的时候，利润增速可以低于收入增速。这是结构，不是已经算出的目标价。
""")
    write("01_投资驾驶舱/市场预期与预期差.md", front("market", "low", ["三情景估值"], "有落盘的一致预期后再写") + """# 市场预期与预期差

一致预期：未知。本版没有调用 Wind 或 iFind。

卖方目标价：未知。

股价有日期，但没有可对照的一致预期，所以本页不写预期差。
""")
    todos = [
        "命题机械状态待人确认。",
        "管线没有逐项做 rNPV。临床阶段、适应症和成功概率保持未知，除非后文句子已经引用。",
        "现金流量表只有「分配股利、利润或偿付利息所支付的现金」，含利息，没有计入现金分红。",
    ]
    if not extract.get("innovative"):
        todos.append("创新药销售收入没有从年报句子中解析出来。")
    elif status["prop1"]["status"] == "待验证":
        todos.append("创新药收入序列还不满「最新年、上年、五年前」三期可比较的条件，命题一保持待验证。")
    if not price:
        todos.append("收盘价未入库，反向估值保持未知。")
    write("01_投资驾驶舱/研究待办.md", front("todo", "medium", ["催化剂日历", "市场预期与预期差"], "补分红实施公告") + "# 研究待办\n\n" + "\n".join(f"{i}. {item}" for i, item in enumerate(todos, start=1)) + "\n")
    write("02_原始资料/原始资料索引.md", front("source", "high", ["来源索引", "数据口径说明"], "新公告按同一目录追加") + """# 原始资料索引

- `02_原始资料/AKShare/20261206/sina_income.json`
- `02_原始资料/AKShare/20261206/sina_balance.json`
- `02_原始资料/AKShare/20261206/sina_cashflow.json`
- `02_原始资料/AKShare/20261206/ak_segments.json`
- `02_原始资料/AKShare/20261206/a_history.json`
- `02_原始资料/定期报告/reports.json`
- `02_原始资料/extract.json`

`ak_segments.json` 只用于和年报表格对差异，页面数字以年报解析结果为准。
""")
    write("03_公司/商业模式.md", front("company", "high", ["产品与管线", "渠道与支付方"], "下一份年报核对主要业务原句") + f"""# 商业模式

{say(quotes, sid, "business")}

收入同时来自药品销售和知识产权许可。许可收入按年报确认，不按合同总额自行折算。{say(quotes, sid, "license")}

{say(quotes, sid, "ranking")} 这是年报转述的外部排名，本库没有打开 Citeline 原文。

{say(quotes, sid, "hshare")}
""")
    write("03_公司/产品与管线.md", front("company", "high", ["创新药关键指标", "命题一 创新药收入"], "附表里的单品种销售未逐条入库") + f"""# 产品与管线

{latest_key[:4]} 年治疗领域收入来自年报「主营业务分产品」表。单位是报表上的元，这里换成亿元。

{line_table("分产品", block.get("lines"))}

这些分项加总后如果和合并营业收入对不齐，占比留空。许可收入不一定列在这张治疗领域表里。

{say(quotes, sid, "innovative")}

单品种销量、进院数和医保支付价：未知。年报附表里的药品名单没有逐条抄进本页。
""")
    write("03_公司/渠道与支付方.md", front("company", "high", ["商业模式", "风险与证伪"], "用下一份年报更新自营与代理") + f"""# 渠道与支付方

{say(quotes, sid, "channel")}

{line_table("分销售模式", block.get("channels"))}

{line_table("分地区", block.get("regions"))}

医保谈判价、集采中选价、医院覆盖家数：未知。{say(quotes, sid, "vbp")}
""")
    dividend_source = latest.get("dividend_source") or "无"
    write("03_公司/管理层与资本配置.md", front("company", "high", ["命题三 利润到现金"], "好坏判断留给人确认") + f"""# 管理层与资本配置

{say(quotes, sid, "management")}

{say(quotes, sid, "dividend_plan")}

这是预案。年报写明要提交股东会后实施。extract 里的现金分红为 {yi(latest.get('dividend'))} 亿元，来源 `{dividend_source}`。含利息的筹资现金流没有算进这个数。

{latest_key[:4]} 年研发费用 {yi(latest.get('rd'))} 亿元，资本开支 {yi(latest.get('capex'))} 亿元。{say(quotes, sid, "rd")} 费用化研发投入如果和利润表研发费用在亿元展示上一致，两者记的是同一口径；资本化部分只留在年报原句里。

{say(quotes, sid, "hshare")}

管理层好坏：待人确认。
""")
    write("04_行业/行业与竞争格局.md", front("industry", "medium", ["护城河与定价权"], "没有独立份额来源就保持未知") + f"""# 行业与竞争格局

{say(quotes, sid, "vbp")}

{say(quotes, sid, "ranking")}

竞争对手的收入、份额和管线数量：未知。本库不下载同业三表，也不引用其他公司库。
""")
    tumor = next((line for line in (block.get("lines") or []) if line["name"] == "肿瘤"), None)
    tumor_text = "肿瘤产品毛利率：未知。" if not tumor else f"事实，[{sid} p.{tumor['page']}]：肿瘤收入 {yi(tumor['revenue'])} 亿元，表内毛利率 {tumor['gross_margin']}%。"
    write("04_行业/护城河与定价权.md", front("industry", "low", ["商业模式", "产品与管线"], "用医保和集采价格检验定价权") + f"""# 护城河与定价权

{tumor_text}

毛利率高说明当年销售价格高于成本。它不证明下一次医保谈判或集采之后价格还守得住。

{say(quotes, sid, "vbp")}

推断：创新药的定价权受支付方约束；仿制药更直接受集采约束。品种级价格：未知。

{say(quotes, sid, "ranking")} 管线数量本身不是护城河，获批和放量才是。获批清单没有逐条入库。
""")
    write("04_行业/增长驱动树.md", front("industry", "medium", ["命题一 创新药收入", "命题二 研发投入"], "把许可收入和药品销售分开跟踪") + f"""# 增长驱动树

可以分开看的驱动：

1. 创新药销售收入。序列见 [[命题一 创新药收入]]。公司写明的比重不要改算。
2. 治疗领域结构。见 [[产品与管线]]。
3. 对外许可。{say(quotes, sid, "license")}
4. 研发投入。费用化部分进入 [[命题二 研发投入]]，资本化部分见年报原句。
5. 地区。国内和国外收入见 [[渠道与支付方]]。国外收入不等于许可收入，两张表的口径不同。

销量、价格、结构各自贡献多少：未知。
""")
    write("05_财务/事实底账.md", front("financial", "high", ["历史财务数据", "数据口径说明"], "新报告期先改 extract 再改本页") + f"""# 事实底账

单位：亿元。最新完整财年 {latest_key[:4]}。

| 项目 | 数值 | 原始元 |
|---|---:|---:|
| 营业收入 | {yi(latest.get('revenue'))} | {latest.get('revenue')} |
| 归母净利润 | {yi(latest.get('net_income_parent'))} | {latest.get('net_income_parent')} |
| 研发费用 | {yi(latest.get('rd'))} | {latest.get('rd')} |
| 销售费用 | {yi(latest.get('selling'))} | {latest.get('selling')} |
| 经营现金流 | {yi(latest.get('cfo'))} | {latest.get('cfo')} |
| 资本开支 | {yi(latest.get('capex'))} | {latest.get('capex')} |
| 简化股东现金 | {yi(latest.get('owner_cash'))} | {latest.get('owner_cash')} |
| 现金分红 | {yi(latest.get('dividend'))} | {latest.get('dividend')} |
| 期末股本 | {latest.get('shares')} | 股 |

简化股东现金不是自由现金流。研发费用不是研发投入。

## 勾稽与毛利备注

{note_text}

被拒绝、未进入展示的报告期：{', '.join(item['period'] for item in extract['rejected']) or '无'}。
""")
    write("05_财务/历史财务数据.md", front("financial", "high", ["事实底账"], "新年度追加一行") + f"""# 历史财务数据

单位：亿元。下表从 2016 年起。更早且通过勾稽的年度留在 `02_原始资料/extract.json`。

{chr(10).join(history)}
""")
    write("05_财务/财务质量总览.md", front("financial", "high", ["事实底账", "命题三 利润到现金"], "许可首付款单列后再看现金流质量") + f"""# 财务质量总览

{latest_key[:4]} 年营业收入 {yi(latest.get('revenue'))} 亿元，归母净利润 {yi(latest.get('net_income_parent'))} 亿元，研发费用 {yi(latest.get('rd'))} 亿元，销售费用 {yi(latest.get('selling'))} 亿元，经营现金流 {yi(latest.get('cfo'))} 亿元，资本开支 {yi(latest.get('capex'))} 亿元。

简化股东现金 {yi(latest.get('owner_cash'))} 亿元。现金分红 {yi(latest.get('dividend'))} 亿元。

{say(quotes, sid, "cfo_reason")}

有息负债分项若有缺失，合计留空。货币资金不进入 [[三情景估值]]。
""")
    write("05_财务/预测与实际对照.md", front("financial", "low", ["财报更新记录"], "登记第一条预测后再填") + """# 预测与实际对照

本库还没有登记过预测。下表保持空白。

| 指标 | 预测 | 实际 | 差异 | 来源 |
|---|---|---|---|---|
| 营业收入 |  |  |  |  |
| 归母净利润 |  |  |  |  |
| 创新药销售收入 |  |  |  |  |
""")
    write("06_行业插件/创新药关键指标.md", front("plugin", "high", ["产品与管线", "命题一 创新药收入"], "只追加原文里的创新药收入") + f"""# 创新药关键指标

比率用利润表。研发费用率 = 研发费用 / 营业收入。销售费用率 = 销售费用 / 营业收入。毛利率 = 毛利 / 营业收入。某一项缺失则该格为 —。

{chr(10).join(ratio_lines)}

## 创新药销售收入

公司披露的创新药销售收入，不是本库用治疗领域加总得到的。

{innov_table}

{say(quotes, sid, "innovative")}

{say(quotes, sid, "rd")}

许可首付款的人民币合计：未知。原文按美元、欧元分笔记载时，本库不自行换汇加总。{say(quotes, sid, "license")}
""")
    innov_sentence = (innov_now or {}).get("text") or "最新财年没有解析出创新药销售收入句子。"
    write("07_命题/命题一 创新药收入.md", front("thesis", "high", ["创新药关键指标", "反方论证"], "人确认待验证是否要改口径") + f"""# 命题一 创新药收入

主张：创新药销售收入仍在增长，并且高于五年前。

机械状态：{status['prop1']['status']}。待人确认。

验证：最新完整财年同比增长，且高于五年前。五年前没有同一口径时，保持待验证。证伪：连续两个完整财年下降。

最新财年原句：{innov_sentence}

{innov_table}

盈利影响：推断。创新药收入增长会带动药品销售，但含税口径和许可收入都不直接等于利润表营业收入。估值影响：推断。基准增速来自简化股东现金的历史复合，不是创新药收入单独的增速。
""")
    write("07_命题/命题二 研发投入.md", front("thesis", "high", ["创新药关键指标"], "人确认费用化口径") + f"""# 命题二 研发投入

主张：利润表研发费用高于五年前，并且最新财年仍在增长。

机械状态：{status['prop2']['status']}。待人确认。

这里用的是利润表「研发费用」，不是年报「研发投入」。{say(quotes, sid, "rd")}

{latest_key[:4]} 年研发费用 {yi(latest.get('rd'))} 亿元，费用率 {pct(latest.get('rd'), latest.get('revenue'))}。

证伪：研发费用连续两个完整财年下降。

盈利影响：推断。费用化研发上升会压低当期利润。估值影响：推断。模型没有把资本化研发加回现金，也没有给管线单独估值。
""")
    write("07_命题/命题三 利润到现金.md", front("thesis", "high", ["财务质量总览", "三情景估值"], "补不含利息的分红实施金额") + f"""# 命题三 利润到现金

主张：最新完整财年简化股东现金为正，且当年现金分红为正。

机械状态：{status['prop3']['status']}。待人确认。

事实：简化股东现金 {yi(latest.get('owner_cash'))} 亿元。现金分红 {yi(latest.get('dividend'))} 亿元。

{say(quotes, sid, "dividend_plan")}

预案不是已支付的现金分红。含利息的「分配股利、利润或偿付利息所支付的现金」也没有计入。

盈利影响：推断。许可首付款可以让单年经营现金流很好看。估值影响：推断。模型折现的是简化股东现金，分红预案不进入折现。
""")
    write("08_估值/估值方法选择.md", front("valuation", "medium", ["三情景估值", "反向估值"], "人确认折现率是否要加管线风险") + """# 估值方法选择

主模型折现简化股东现金，折现率用股权成本。经营现金流已经扣除利息，并包含营运资本变动，所以股权价值只含十年现值和终值现值。

货币资金和有息负债留在 [[财务质量总览]]，不加入股权价值。未上市管线不做 rNPV。许可合同的里程碑在现金发生之前不预估。

这组折现率和市盈率是研究假设，用来和同一套方法下的其他公司库对照。悲观、基准、乐观的市盈率预设是 12、18、24 倍。它们不是创新药行业的交易倍数，也不是目标价。

辅助参照是基本每股收益乘以情景市盈率。基本每股收益不是正数时，该参照为空。

收盘价没有日期时，不计算安全边际。
""")
    write("08_估值/三情景估值.md", front("valuation", "medium", ["估值方法选择", "事实底账"], "改假设后重跑 valuation.py") + f"""# 三情景估值

最新财年简化股东现金 C0 = {yi(valuation['c0'])} 亿元。四年复合增速 cagr5 = {cagr}。股本 = {valuation['shares']} 股。

{chr(10).join(scenario_lines)}

每股价值的单位是元。它和上面的假设绑在一起。这不是目标价，也不是买卖区间。

研究台可以改 g、永续增长和折现率。折现率不大于永续增长时，页面不显示每股价值。许可收入造成的现金流跳动，已经留在 [[反方论证]]。
""")
    write("08_估值/反向估值.md", front("valuation", "medium", ["三情景估值"], "核对收盘价来源后保留或更换") + f"""# 反向估值

隐含增速：{reverse_text}。

股价：{price_text}。求解使用基准情景的折现率和永续增长，在增速 −20% 到 25% 之间用二分法，使股权价值等于收盘价乘以同一股本。

这个增速是简化股东现金的增速，不是创新药收入的增速，也没有包含单独的管线价值。把求出的增速代回模型后，股权价值与市值的相对误差应小于 0.1%。无解则写区间内无解。
""")
    write("09_风险与催化剂/风险与证伪.md", front("risk", "high", ["命题一 创新药收入", "催化剂日历"], "下一份年报检查创新药收入和许可收入是否分开") + f"""# 风险与证伪

{say(quotes, sid, "vbp")}

已经写进命题的证伪条件：

- 创新药销售收入连续两个完整财年下降。见 [[命题一 创新药收入]]。
- 利润表研发费用连续两个完整财年下降。见 [[命题二 研发投入]]。
- 简化股东现金连续两个完整财年为负。见 [[命题三 利润到现金]]。

许可收入集中确认之后的次年掉下去，可能改变现金流，但不自动等于上面三条已经被证伪。

临床试验失败、医保续约降价、集采丢标的品种清单：未知。
""")
    write("09_风险与催化剂/催化剂日历.md", front("catalyst", "low", ["研究待办"], "只登记原文中的未来日期") + f"""# 催化剂日历

{say(quotes, sid, "dividend_plan")}

年报写明利润分配预案要提交 2025 年度股东会。股东会的召开日如果没有出现在已入库原文里，就写未知。

下一次财报日期、具体药品的审批日期：未知。本页不编造读出时间。
""")
    write("10_验证与跟踪/关键指标跟踪器.md", front("tracker", "high", ["事实底账", "创新药关键指标"], "每季追加一行") + f"""# 关键指标跟踪器

| 指标 | {latest_key[:4]} | 单位 |
|---|---:|---|
| 营业收入 | {yi(latest.get('revenue'))} | 亿元 |
| 归母净利润 | {yi(latest.get('net_income_parent'))} | 亿元 |
| 研发费用 | {yi(latest.get('rd'))} | 亿元 |
| 研发费用率 | {pct(latest.get('rd'), latest.get('revenue'))} |  |
| 销售费用率 | {pct(latest.get('selling'), latest.get('revenue'))} |  |
| 经营现金流 | {yi(latest.get('cfo'))} | 亿元 |
| 简化股东现金 | {yi(latest.get('owner_cash'))} | 亿元 |
| 创新药销售收入 | {yi((innov_now or {}).get('value'))} | 亿元 |
| 现金分红 | {yi(latest.get('dividend'))} | 亿元 |
""")
    write("10_验证与跟踪/投资命题验证日志.md", front("log", "medium", ["核心投资命题"], "人确认后追加意见") + f"""# 投资命题验证日志

## {AS_OF}

机械状态：命题一 {status['prop1']['status']}；命题二 {status['prop2']['status']}；命题三 {status['prop3']['status']}。待人确认。
""")
    write("10_验证与跟踪/财报更新记录.md", front("log", "high", ["事实底账"], "下次财报按模板追加") + f"""# 财报更新记录

## {latest_key[:4]} 年年度报告

营业收入 {yi(latest.get('revenue'))} 亿元，归母净利润 {yi(latest.get('net_income_parent'))} 亿元，研发费用 {yi(latest.get('rd'))} 亿元，经营现金流 {yi(latest.get('cfo'))} 亿元。来源 [[事实底账]] 与 [{sid}]。
""")
    write("11_决策与复盘/初始研究备忘录.md", front("memo", "medium", ["一页投资摘要", "判断变更记录"], "人写第一份确认意见") + f"""# 初始研究备忘录

{AS_OF} 建库。最新完整财年是 {latest_key[:4]}。股价见 [[一页投资摘要]]。

三条命题的机械状态分别是 {status['prop1']['status']}、{status['prop2']['status']}、{status['prop3']['status']}。都待人确认。本备忘录不写买卖结论。
""")
    write("11_决策与复盘/判断变更记录.md", front("log", "medium", ["初始研究备忘录"], "只追加，不删除") + f"""# 判断变更记录

## {AS_OF} 初始

尚无先前判断。本次只记录机械状态，不记录买卖结论。见 [[初始研究备忘录]]。
""")
    manifest_path = ROOT / "02_原始资料" / "定期报告" / "reports.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    source_rows = ["| 编号 | 文件 | 说明 |", "|---|---|---|", f"| HR-SINA | `02_原始资料/AKShare/20261206/` | 新浪三表。行情若在 `a_history.json`，来源字段写明函数 |"]
    for item in sorted(manifest, key=lambda row: row.get("date") or ""):
        if item.get("error") or not item.get("pdf"):
            continue
        if "年度报告" not in item.get("title", "") or "半年度" in item.get("title", ""):
            continue
        year = re.search(r"(20\d{2})", item.get("title") or "")
        code = f"HR-{year.group(1)}AR" if year else item.get("id")
        source_rows.append(f"| {code} | `{item['pdf']}` | {item.get('title')}，公告日 {item.get('date')}，{item.get('pages')} 页 |")
    write("12_来源库/来源索引.md", front("source", "high", ["原始资料索引", "数据口径说明"], "新 PDF 追加一行") + f"""# 来源索引

引用页码指 PDF 文本里的 `=== PDF页 N ===`。当前叙述主要来自 {sid}。SHA256 见 `02_原始资料/定期报告/reports.json`。

{chr(10).join(source_rows)}
""")
    write("12_来源库/数据口径说明.md", front("source", "high", ["事实底账", "估值方法选择"], "单位变化时先改这里") + """# 数据口径说明

新浪三表按元入库。勾稽差不超过 1 元为通过；不超过 max(10,000 元, 总资产的 0.01%) 为舍入；再大则该期不展示。

利润表和现金流量表是累计数。单季由相邻累计差分。资产负债表用期末余额。

研发费用取利润表「研发费用」。研发投入取年报原句，通常大于费用化金额。比率只用研发费用。

股本：年报写明每股面值 1 元，或总股本与实收资本一致时，股数等于实收资本的元金额。否则每股价值和市值为空。

现金分红只用「本年度派发现金红利总额」「现金分红总额」或「拟派发现金红利总额」这类不含利息的表述。不用「分配股利、利润或偿付利息所支付的现金」。利润分配预案单独记录，不计入已支付分红。

创新药销售收入只接受年报句子里紧挨「亿元」或「万元」的数字，并尽量选中报告期当年或「报告期内」的那一句。治疗领域收入来自「主营业务分产品」表。分项合计与营业收入、营业总收入的差额都超过 100 万元时，占比留空。

许可收入保留原文币种。不把美元和欧元首付款换成人民币后相加。

简化股东现金 = 经营现金流 − 购建固定资产、无形资产和其他长期资产所支付的现金。资本开支取绝对值。

股权价值 = 十年简化股东现金的现值 + 终值的现值。不加货币资金，不加管线 rNPV。

收盘价优先用 AKShare `stock_zh_a_hist` 的不复权收盘价。该接口失败时，改用腾讯日线 `day` 序列里不晚于 2026-12-04 的最后一笔，并在文件里留下失败原因。
""")
    write("13_模板/财报更新模板.md", front("template", "high", ["财报更新记录"], "每次财报复制一节", "stable") + """# 财报更新模板

## [报告名称]

| 项目 | 本期 | 上年 | 同比 |
|---|---:|---:|---:|
| 营业收入 |  |  |  |
| 归母净利润 |  |  |  |
| 研发费用 |  |  |  |
| 经营现金流 |  |  |  |
| 简化股东现金 |  |  |  |
| 创新药销售收入 |  |  |  |

创新药收入要抄原句，并写明是否含税、是否不含许可收入。

| 治疗领域 | 收入 | 成本 | 毛利率 | 页码 |
|---|---:|---:|---:|---|
|  |  |  |  |  |

命题状态是否改变：待人确认。
""")
    write("13_模板/投资命题模板.md", front("template", "high", ["核心投资命题"], "新命题按此复制", "stable") + """# 投资命题模板

## 主张

## 支持证据

## 反对证据

## 验证指标

## 证伪条件

## 盈利与估值影响

影响写推断。状态只能是：待验证、部分验证、已验证、已证伪、已失效。
""")
    write("13_模板/季度复盘模板.md", front("template", "high", ["财报更新记录"], "季报入库后使用", "stable") + """# 季度复盘模板

季报原文没有入库时，只使用三表差分，原句写未知。

## 单季收入、研发费用与经营现金流

## 创新药收入和许可收入是否分开披露

## 与命题的关系

## 是否改变估值假设
""")
    (ROOT / ".obsidian").mkdir(exist_ok=True)
    (ROOT / ".obsidian" / "app.json").write_text('{"legacyEditor": false, "livePreview": true}\n')
    (ROOT / ".obsidian" / "core-plugins.json").write_text('{"file-explorer": true, "global-search": true, "switcher": true, "graph": true, "backlink": true, "outgoing-link": true, "tag-pane": false, "page-preview": true, "note-composer": false, "command-palette": true, "markdown-importer": false, "word-count": true, "file-recovery": true}\n')
    print("rendered", latest_key, yi(latest.get("revenue")), status["prop1"]["status"], status["prop2"]["status"], status["prop3"]["status"])


if __name__ == "__main__":
    main()
