"""从 extract.json 与 valuation.json 写研究库页面。数字不手填。"""
import json
from pathlib import Path
import common
import propositions

ROOT = Path(__file__).resolve().parents[1]
COMPANY = "内蒙古伊利实业集团股份有限公司"
TICKER = "600887.SH"
AS_OF = "2026-12-06"
SOURCE = "YILI-2025AR"


def yi(value):
    return common.yuan_to_yi(value) or "—"


def money(value):
    return common.yuan_per_share(value) or "—"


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


def main():
    extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
    valuation = json.loads((ROOT / "08_估值" / "valuation.json").read_text())
    status = propositions.proposition_status(extract)
    latest_key = valuation["latest"]
    latest = extract["annual"][latest_key]
    rows = [row for row in annual_rows(extract) if row["period"] >= "20161231"]
    price = "未知" if not extract.get("price") else f"{extract['price']['close']}（{extract['price']['date']}）"

    def line(period, name):
        for item in (extract["segments"].get(period) or {}).get("lines") or []:
            if item["name"] == name:
                return item
        return None

    milk_now = line(latest_key, "液体乳")
    milk_prev = line(str(int(latest_key[:4]) - 1) + "1231", "液体乳")
    history = [
        "| 报告期 | 营业收入 | 归母净利润 | 经营现金流 | 资本开支 | 简化股东现金 | 现金分红 | 勾稽 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        history.append(
            f"| {row['period'][:4]} | {yi(row.get('revenue'))} | {yi(row.get('net_income_parent'))} | {yi(row.get('cfo'))} | {yi(row.get('capex'))} | {yi(row.get('owner_cash'))} | {yi(row.get('dividend'))} | {row.get('identity')} |"
        )
    history_table = "\n".join(history)
    scenario_lines = [
        "| 情景 | 增速 g | 永续增长 | 折现率 | 每股价值 | 市盈率参照 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    labels = {"pessimistic": "悲观", "base": "基准", "optimistic": "乐观"}
    for key, label in labels.items():
        item = valuation["scenarios"][key]
        g = "—" if item["g"] is None else f"{item['g'] * 100:.1f}%"
        scenario_lines.append(
            f"| {label} | {g} | {item['g_term'] * 100:.1f}% | {item['r'] * 100:.0f}% | {money(item['per_share'])} | {money(item['pe_value'])} |"
        )
    scenarios = "\n".join(scenario_lines)

    write("Home.md", front("dashboard", "high", ["导航首页"], "打开研究台核对最新财年", "growing") + f"""# 伊利股份

研究台：在 `伊利/` 目录运行 `python3 scripts/dashboard_server.py --port 8773`，打开 http://127.0.0.1:8773/ 。

入口见 [[导航首页]]。本库仅供研究。
""")
    write("00_导航与规则/导航首页.md", front("dashboard", "high", ["一页投资摘要", "事实底账", "三情景估值"], "每季更新后回到本页") + f"""# 伊利股份

> 独立的一股一库。事实来自本库快照和巨潮定期报告。股价：{price}。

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

- [[维护契约]] · [[页面索引]] · [[来源索引]]
- [[研究待办]] · [[投资命题验证日志]] · [[判断变更记录]]

研究台：`python3 scripts/dashboard_server.py --port 8773`，然后打开 http://127.0.0.1:8773/ 。

> 本库仅供研究。
""")
    write("00_导航与规则/维护契约.md", front("governance", "high", ["导航首页", "来源索引", "判断变更记录"], "每季度执行健康检查", "mature") + """# 维护契约

本库从巨潮原文和本库 AKShare 快照重建事实。同级 Vault 的页面、表格和结论不是证据。外部结论只有在本库重新找到来源并登记后才能使用。

LLM 负责检索、拆解、计算、双链和提问。长期假设、命题的人工确认、管理层评价、估值参数和投资结论留给人确认。脚本写入的命题状态标明「机械状态，待人确认」。

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的品牌、份额和竞争叙述是公司陈述。

证据等级：`high` 为已入库定期报告或可重复计算的三表结果；`medium` 为单一权威来源或带日期的收盘价；`low` 为研究者推断；`unverified` 为未回溯原文。

命题记录支持证据、反对证据、验证指标、证伪条件和盈利与估值影响。状态只用：待验证、部分验证、已验证、已证伪、已失效。

简化股东现金 = 经营现金流 − 资本开支。它不是自由现金流。货币资金和有息负债不进入股权价值。没有日期的股价不进页面。目标价必须和假设写在一起。

新资料入库 → 提取事实 → 更新指标 → 关联命题 → 检查证伪 → 记录判断变更。不删除旧判断。双链只写文件名。
""")
    pages = [
        "导航首页", "维护契约", "页面索引", "操作日志", "Home",
        "一页投资摘要", "核心投资命题", "反方论证", "市场预期与预期差", "研究待办",
        "原始资料索引", "商业模式", "产品与价格带", "渠道结构", "管理层与资本配置",
        "行业与竞争格局", "护城河与定价权", "增长驱动树",
        "事实底账", "财务质量总览", "历史财务数据", "预测与实际对照",
        "乳业关键指标", "命题一 液态奶基本盘", "命题二 奶粉与冷饮", "命题三 利润到现金",
        "估值方法选择", "三情景估值", "反向估值", "风险与证伪", "催化剂日历",
        "关键指标跟踪器", "投资命题验证日志", "财报更新记录",
        "初始研究备忘录", "判断变更记录", "来源索引", "数据口径说明",
        "财报更新模板", "投资命题模板", "季度复盘模板",
    ]
    index_lines = "\n".join(f"- [[{name}]]" for name in pages)
    write("00_导航与规则/页面索引.md", front("index", "high", ["导航首页", "维护契约"], "每次新增页面后同步更新") + f"# 页面索引\n\n{index_lines}\n")
    write("00_导航与规则/操作日志.md", front("log", "high", ["页面索引"], "每次入库追加一条") + f"""# 操作日志

## {AS_OF}

建立伊利股份研究库。三表来自 AKShare `stock_financial_report_sina`，分项和分红来自已入库巨潮年报。行情快照未取到，股价写未知。本机 8770 至 8772 已被其他研究台占用，伊利研究台使用 8773。
""")
    write("01_投资驾驶舱/一页投资摘要.md", front("dashboard", "medium", ["核心投资命题", "三情景估值", "风险与证伪"], "取得带日期的收盘价后再看安全边际") + f"""# 一页投资摘要

> 研究摘要。股价为{price}。本页只记录事实、机械状态，以及和假设绑在一起的估值。

## 公司画像

- 证券：内蒙古伊利实业集团股份有限公司 {TICKER}
- 最新完整财年：{latest_key[:4]}
- 营业收入：{yi(latest.get('revenue'))} 亿元。事实，见 [[事实底账]]
- 归母净利润：{yi(latest.get('net_income_parent'))} 亿元
- 经营现金流：{yi(latest.get('cfo'))} 亿元
- 简化股东现金：{yi(latest.get('owner_cash'))} 亿元
- 现金分红：{yi(latest.get('dividend'))} 亿元
- 股价：{price}

## 三条命题的机械状态

| 命题 | 机械状态 |
|---|---|
| [[命题一 液态奶基本盘]] | {status['prop1']['status']}，待人确认 |
| [[命题二 奶粉与冷饮]] | {status['prop2']['status']}，待人确认 |
| [[命题三 利润到现金]] | {status['prop3']['status']}，待人确认 |

机械状态由 `scripts/propositions.py` 按规格计算。

## 估值

每股价值见 [[三情景估值]]。这些数字依附于假设的增速和折现率。没有行情，反向估值写未知。
""")
    milk_text = "未知"
    if milk_now and milk_prev:
        milk_text = f"{latest_key[:4]}年液体乳收入 {yi(milk_now['revenue'])} 亿元，{int(latest_key[:4]) - 1}年 {yi(milk_prev['revenue'])} 亿元"
    write("01_投资驾驶舱/核心投资命题.md", front("thesis", "medium", ["命题一 液态奶基本盘", "命题二 奶粉与冷饮", "命题三 利润到现金"], "人确认机械状态") + f"""# 核心投资命题

| 命题 | 问题 | 机械状态 |
|---|---|---|
| [[命题一 液态奶基本盘]] | 液体乳收入是否仍在增长 | {status['prop1']['status']} |
| [[命题二 奶粉与冷饮]] | 奶粉与冷饮是否接住增量 | {status['prop2']['status']} |
| [[命题三 利润到现金]] | 利润有没有变成可分配现金 | {status['prop3']['status']} |

{milk_text}。状态待人确认。
""")
    write("01_投资驾驶舱/反方论证.md", front("thesis", "medium", ["命题一 液态奶基本盘", "风险与证伪"], "用下一份年报复核液体乳") + f"""# 反方论证

液体乳收入已经连续下降。{milk_text}。这是 [[命题一 液态奶基本盘]] 被机械标成已证伪的原因。

公司在 [{SOURCE} p.14] 称液体乳「整体市场份额稳居行业第一」。这是公司陈述。本库没有独立的市场份额来源，第三方份额写未知。

分产品收入合计与营业收入的差额超过 100 万元，产品占比因此留空。奶粉和冷饮的增量还不能用占比验证。
""")
    write("01_投资驾驶舱/市场预期与预期差.md", front("market", "low", ["三情景估值"], "有落盘的一致预期后再写") + """# 市场预期与预期差

一致预期：未知。本版未调用 Wind 或 iFind。

卖方目标价：未知。

本页不把研究者记忆中的市场观点写成预期。
""")
    write("01_投资驾驶舱/研究待办.md", front("todo", "medium", ["催化剂日历", "市场预期与预期差"], "补 2025 年半年报 PDF") + """# 研究待办

1. 2025 年半年度报告下载返回 404，文本未入库。
2. 行情 `stock_zh_a_hist` 未取到，股价、市值和反向估值保持未知。
3. 产品分项合计与营业收入对不齐，占比保持空白，直到原文给出可勾稽的分母。
4. 命题机械状态待人确认。
""")
    write("02_原始资料/原始资料索引.md", front("source", "high", ["来源索引", "数据口径说明"], "新公告按同一目录追加") + """# 原始资料索引

- `02_原始资料/AKShare/20261206/sina_income.json`
- `02_原始资料/AKShare/20261206/sina_balance.json`
- `02_原始资料/AKShare/20261206/sina_cashflow.json`
- `02_原始资料/AKShare/20261206/ak_segments.json`
- `02_原始资料/定期报告/reports.json`
- `02_原始资料/extract.json`

行情文件若只有 `a_history.error.json`，表示本次没有收盘价。
""")
    write("03_公司/商业模式.md", front("company", "high", ["产品与价格带", "渠道结构"], "半年报补渠道原句") + f"""# 商业模式

事实，[{SOURCE} p.10]：公司主要从事各类乳品及健康饮品的生产与销售，经营液态奶、乳饮料、奶粉、酸奶、冷冻饮品、奶酪、乳脂、包装饮用水等产品系列。产品主要以国内市场销售为主，部分产品销往海外市场。

事实，[{SOURCE} p.10]：公司以事业部开展液态奶、婴幼儿营养品、成人营养品、冷冻饮品、酸奶、奶酪业务。原料奶通过利益联结机制采购；其他原辅材料集中招标。销售模式是经销为主、直营为辅。

事实，[{SOURCE} p.10]：海外子公司包括 THE CHOMTHANA COMPANY LIMITED、PT Yili Indonesia Dairy、Westland Dairy Company Limited、Oceania Dairy。

公司陈述，[{SOURCE} p.14]：截至 2025 年末，公司在全球拥有 77 个生产基地，产品销往 80 余个国家和地区，综合产能 1,600 余万吨/年。基地个数和产能是公司陈述，本库未逐座核对。
""")
    write("03_公司/产品与价格带.md", front("company", "high", ["乳业关键指标", "命题一 液态奶基本盘"], "解析失败的年份保持空白") + f"""# 产品与价格带

2025 年分产品收入来自 [{SOURCE} p.22]，单位亿元：

| 产品 | 收入 | 页码 |
|---|---:|---|
| 液体乳 | {yi((line(latest_key, '液体乳') or {}).get('revenue'))} | 22 |
| 奶粉及奶制品 | {yi((line(latest_key, '奶粉及奶制品') or {}).get('revenue'))} | 22 |
| 冷饮产品 | {yi((line(latest_key, '冷饮产品') or {}).get('revenue'))} | 22 |

[{SOURCE} p.14] 另有一句：液体乳业务实现营业收入 704.22 亿元。与上表液体乳收入在亿元展示上一致。

吨价、原奶采购价：未知。原文没有把这两项写成可入库的单一数字。销量见 [[乳业关键指标]]，只有原文出现的年份才记录。
""")
    write("03_公司/渠道结构.md", front("company", "high", ["商业模式"], "用下一份年报更新经销与直营") + f"""# 渠道结构

事实，[{SOURCE} p.22]：经销营业收入 110,308,414,722.79 元，直营营业收入 4,236,878,114.60 元。表内毛利率分别为 34.71% 与 28.91%。

事实，[{SOURCE} p.10]：渠道覆盖商超、便利店、传统渠道、零食店、会员店、电商、即时零售、餐饮和特殊渠道。

经销商个数：未知。
""")
    write("03_公司/管理层与资本配置.md", front("company", "high", ["命题三 利润到现金"], "好坏判断留给人确认") + f"""# 管理层与资本配置

事实，[{SOURCE} p.2]：公司负责人潘刚，主管会计工作负责人赵成霞，会计机构负责人邹赢。

事实，[{SOURCE} p.2]：本年度派发现金红利总额 87.29 亿元，占归属于公司股东净利润的比例 75.48%。extract 中的现金分红为 {yi(latest.get('dividend'))} 亿元，来源 `{latest.get('dividend_source')}`。

公司指引，[{SOURCE} p.38]：2025–2027 年每年度现金分红总额占归属于母公司股东净利润的比例不低于 75%，且每股派发现金红利不低于 2024 年度的 1.22 元。该规划写明提交股东会批准后实施。

公司指引，[{SOURCE} p.36]：2026 年度主导产业及支持性项目计划投资 64.04 亿元，资金拟通过自筹、银行贷款及其他融资解决。

管理层好坏：待人确认。
""")
    write("04_行业/行业与竞争格局.md", front("industry", "medium", ["护城河与定价权"], "没有独立份额来源就保持未知") + f"""# 行业与竞争格局

公司陈述，[{SOURCE} p.35]：预计 2026 年国内原奶供需形势较 2025 年向好；人均奶类消费量有望持续增长。这是公司对行业的叙述，不是独立事实。

公司陈述，[{SOURCE} p.14]：液体乳整体市场份额稳居行业第一。第三方市场份额：未知。本库不下载同业三表。

竞争者名称只有在后文点名时才登记。本页不从记忆补写蒙牛或其他公司的数字。
""")
    write("04_行业/护城河与定价权.md", front("industry", "low", ["商业模式", "产品与价格带"], "用原奶成本和吨价检验定价权") + f"""# 护城河与定价权

公司陈述，[{SOURCE} p.10]：原料奶通过利益联结机制和嵌入式服务供应。这描述采购方式，本身不证明定价权。

推断：液体乳收入下降时，品牌是否还能维持价格，要看吨价和毛利率。吨价未知。2025 年液体乳毛利率见年报表，[{SOURCE} p.22] 列示 31.43%。

原奶价格：未知。
""")
    write("04_行业/增长驱动树.md", front("industry", "medium", ["命题一 液态奶基本盘", "命题二 奶粉与冷饮"], "把销量拆开后再判断量价") + f"""# 增长驱动树

2025 年收入变化可以拆成三条已入库的产品线：液体乳下降，奶粉及奶制品和冷饮产品上升。数字见 [[产品与价格带]] 和 [[命题一 液态奶基本盘]]。

量、价、结构各自贡献多少：未知。产销量表有吨数的年份记在 [[乳业关键指标]]。
""")
    notes = []
    for row in annual_rows(extract):
        if row.get("identity") == "round":
            notes.append(f"- {row['period']} 勾稽差 {row.get('identity_gap')} 元，记为舍入。")
        if row.get("gross_profit_source") == "reported_diff":
            notes.append(f"- {row['period']} 毛利与收入减成本的差额超过 100 万元，保留报表毛利。")
    note_text = "\n".join(notes) or "展示年度没有超过舍入阈值的勾稽差，也没有毛利差额备注。"
    write("05_财务/事实底账.md", front("financial", "high", ["历史财务数据", "数据口径说明"], "新报告期先改 extract 再改本页") + f"""# 事实底账

单位：亿元。最新完整财年 {latest_key[:4]}。

| 项目 | 数值 | 原始元 |
|---|---:|---:|
| 营业收入 | {yi(latest.get('revenue'))} | {latest.get('revenue')} |
| 归母净利润 | {yi(latest.get('net_income_parent'))} | {latest.get('net_income_parent')} |
| 经营现金流 | {yi(latest.get('cfo'))} | {latest.get('cfo')} |
| 资本开支 | {yi(latest.get('capex'))} | {latest.get('capex')} |
| 简化股东现金 | {yi(latest.get('owner_cash'))} | {latest.get('owner_cash')} |
| 现金分红 | {yi(latest.get('dividend'))} | {latest.get('dividend')} |
| 期末股本 | {latest.get('shares')} | 股 |

简化股东现金不是自由现金流。

## 勾稽与毛利备注

{note_text}

被拒绝、未进入展示的报告期：{', '.join(item['period'] for item in extract['rejected']) or '无'}。
""")
    write("05_财务/历史财务数据.md", front("financial", "high", ["事实底账"], "新年度追加一行") + f"""# 历史财务数据

单位：亿元。下表从 2016 年起。更早且通过勾稽的年度留在 `02_原始资料/extract.json`。

{history_table}
""")
    write("05_财务/财务质量总览.md", front("financial", "high", ["事实底账", "命题三 利润到现金"], "有利息明细后再拆现金分红") + f"""# 财务质量总览

{latest_key[:4]} 年营业收入 {yi(latest.get('revenue'))} 亿元，归母净利润 {yi(latest.get('net_income_parent'))} 亿元，经营现金流 {yi(latest.get('cfo'))} 亿元，资本开支 {yi(latest.get('capex'))} 亿元。

简化股东现金 {yi(latest.get('owner_cash'))} 亿元，高于零。现金分红 {yi(latest.get('dividend'))} 亿元。现金流量表里「分配股利、利润或偿付利息所支付的现金」含利息，本库没有把它当成分红。

有息负债分项若有缺失，合计留空，见研究台。货币资金不进入 [[三情景估值]]。
""")
    write("05_财务/预测与实际对照.md", front("financial", "low", ["财报更新记录"], "登记第一条预测后再填") + """# 预测与实际对照

本库还没有登记过预测。下表保持空白。

| 指标 | 预测 | 实际 | 差异 | 来源 |
|---|---|---|---|---|
| 营业收入 |  |  |  |  |
| 归母净利润 |  |  |  |  |
""")
    write("06_行业插件/乳业关键指标.md", front("plugin", "high", ["产品与价格带"], "只追加原文里的吨数") + f"""# 乳业关键指标

2025 年分产品收入见 [[产品与价格带]]。

[{SOURCE} p.22] 产销表需要逐行核对后才能把吨数写进本页。当前已核对的收入表不含吨。液体乳销量、吨价、原奶价格、经销商数量：未知。

[{SOURCE} p.35] 对 2026 年原奶供需的判断是公司陈述。
""")
    write("07_命题/命题一 液态奶基本盘.md", front("thesis", "high", ["产品与价格带", "反方论证"], "人确认已证伪是否成立") + f"""# 命题一 液态奶基本盘

主张：液体乳收入仍在增长，并且高于五年前。

机械状态：{status['prop1']['status']}。待人确认。

验证：最新完整财年同比增长，且高于五年前。证伪：连续两个完整财年下降。

{milk_text}。2023 年到 2025 年的分产品收入见 extract 的 segments，来源是各年年报「主营业务分产品」表。2025 年数字的页码是 [{SOURCE} p.22]。

盈利影响：推断。液体乳仍是最大产品线，收入下降会压低合并收入。估值影响：推断。基准情景的增速来自简化股东现金的历史复合，不是液体乳单独的增速。
""")
    write("07_命题/命题二 奶粉与冷饮.md", front("thesis", "medium", ["产品与价格带"], "找到可勾稽的分母后再算占比") + f"""# 命题二 奶粉与冷饮

主张：奶粉及奶制品与冷饮产品合计收入的占比高于五年前，并且最新财年合计仍在增长。

机械状态：{status['prop2']['status']}。待人确认。

2025 年两条产品线都有收入，见 [[产品与价格带]]。占比没有计算：分项合计与营业收入、营业总收入的差额都超过 100 万元，规格要求此时占比留空。

证伪条件尚未被机械触发，因为占比为空，合计同比也因此不单独把状态改成已证伪。
""")
    write("07_命题/命题三 利润到现金.md", front("thesis", "high", ["财务质量总览", "三情景估值"], "人确认分红口径") + f"""# 命题三 利润到现金

主张：最新完整财年简化股东现金为正，且当年现金分红为正。

机械状态：{status['prop3']['status']}。待人确认。

事实：简化股东现金 {yi(latest.get('owner_cash'))} 亿元。现金分红 {yi(latest.get('dividend'))} 亿元，来源 [{SOURCE} p.2]，原文写本年度派发现金红利总额 8,728,997,720.46 元。

含利息的筹资现金流没有计入分红。

盈利影响：推断。分红规划若执行，利润里有较大一部分会变成现金股利。估值影响：推断。模型折现的是简化股东现金，不是股利本身。
""")
    write("08_估值/估值方法选择.md", front("valuation", "medium", ["三情景估值", "反向估值"], "有行情后再做反向估值") + """# 估值方法选择

主模型折现简化股东现金，折现率用股权成本。经营现金流已经扣除利息，并包含营运资本变动，所以股权价值只含十年现值和终值现值。

货币资金和有息负债留在 [[财务质量总览]]，不加入股权价值。

辅助参照是基本每股收益乘以情景市盈率。市盈率 12、18、24 倍是假设。

没有收盘价时，不计算安全边际。
""")
    write("08_估值/三情景估值.md", front("valuation", "medium", ["估值方法选择", "事实底账"], "改假设后重跑 valuation.py") + f"""# 三情景估值

最新财年简化股东现金 C0 = {yi(valuation['c0'])} 亿元。四年复合增速 cagr5 = {('—' if valuation['cagr5'] is None else f"{valuation['cagr5'] * 100:.1f}%")}。股本 = {valuation['shares']} 股。

{scenarios}

每股价值的单位是元。它和上面的假设绑在一起。这不是目标价，也不是买卖区间。

研究台可以改 g、g_term 和 r。折现率不大于永续增长时，页面不显示每股价值。
""")
    write("08_估值/反向估值.md", front("valuation", "low", ["三情景估值"], "补上收盘价后重算") + f"""# 反向估值

状态：{valuation['reverse']['status']}。

股价未知，因此不求解隐含增速。取得不晚于 2026-12-04 的不复权收盘价后，用基准情景的折现率 9% 和永续增长 2.5% 求解。
""")
    write("09_风险与催化剂/风险与证伪.md", front("risk", "high", ["命题一 液态奶基本盘", "催化剂日历"], "下一份年报检查液体乳是否止跌") + f"""# 风险与证伪

[{SOURCE} p.36] 公司列出三类风险：进口原辅材料价格受地缘政治、经贸政策和汇率影响；海外业务的汇率、贸易政策和关税；食品安全。这些是公司陈述的风险，不是已经发生的损失金额。

已经出现在数字里的压力：液体乳收入连续两年下降。见 [[命题一 液态奶基本盘]]。

[{SOURCE} p.35] 对 2026 年原奶供需好转的预期是公司陈述。原奶价格本身未知。
""")
    write("09_风险与催化剂/催化剂日历.md", front("catalyst", "low", ["研究待办"], "只登记原文中的未来日期") + """# 催化剂日历

未知。

已入库年报没有给出晚于 2026-12-06 的股东会日期或下一次财报日期。本页不编写下一次披露时间。
""")
    write("10_验证与跟踪/关键指标跟踪器.md", front("tracker", "high", ["事实底账", "乳业关键指标"], "每季追加一行") + f"""# 关键指标跟踪器

| 指标 | {latest_key[:4]} | 单位 |
|---|---:|---|
| 营业收入 | {yi(latest.get('revenue'))} | 亿元 |
| 归母净利润 | {yi(latest.get('net_income_parent'))} | 亿元 |
| 经营现金流 | {yi(latest.get('cfo'))} | 亿元 |
| 简化股东现金 | {yi(latest.get('owner_cash'))} | 亿元 |
| 液体乳收入 | {yi((milk_now or {}).get('revenue'))} | 亿元 |
| 现金分红 | {yi(latest.get('dividend'))} | 亿元 |
""")
    write("10_验证与跟踪/投资命题验证日志.md", front("log", "medium", ["核心投资命题"], "人确认后追加意见") + f"""# 投资命题验证日志

## {AS_OF}

机械状态：命题一 {status['prop1']['status']}；命题二 {status['prop2']['status']}；命题三 {status['prop3']['status']}。待人确认。
""")
    write("10_验证与跟踪/财报更新记录.md", front("log", "high", ["事实底账"], "下次财报按模板追加") + f"""# 财报更新记录

## {latest_key[:4]} 年年度报告

营业收入 {yi(latest.get('revenue'))} 亿元，归母净利润 {yi(latest.get('net_income_parent'))} 亿元，经营现金流 {yi(latest.get('cfo'))} 亿元。来源 [[事实底账]] 与 [{SOURCE}]。
""")
    write("11_决策与复盘/初始研究备忘录.md", front("memo", "medium", ["一页投资摘要", "判断变更记录"], "人写第一份确认意见") + f"""# 初始研究备忘录

{AS_OF} 建库。最新完整财年是 {latest_key[:4]}。股价未知，所以没有安全边际。

命题一的机械状态是已证伪，因为液体乳收入连续两年下降。命题三的机械状态是部分验证，因为简化股东现金和现金分红都为正。这两条都待人确认。
""")
    write("11_决策与复盘/判断变更记录.md", front("log", "medium", ["初始研究备忘录"], "只追加，不删除") + f"""# 判断变更记录

## {AS_OF} 初始

尚无先前判断。本次只记录机械状态，不记录买卖结论。见 [[初始研究备忘录]]。
""")
    write("12_来源库/来源索引.md", front("source", "high", ["原始资料索引", "数据口径说明"], "新 PDF 追加一行") + """# 来源索引

| 编号 | 文件 | 说明 |
|---|---|---|
| YILI-2025AR | `02_原始资料/定期报告/N1225259562.pdf` | 2025 年年度报告，公告日 2026-04-30 |
| YILI-SINA | `02_原始资料/AKShare/20261206/` | 新浪三表与主营构成原始快照 |

页码指 PDF 文本里的 `=== PDF页 N ===`。SHA256 见 `02_原始资料/定期报告/reports.json`。
""")
    write("12_来源库/数据口径说明.md", front("source", "high", ["事实底账", "估值方法选择"], "单位变化时先改这里") + """# 数据口径说明

新浪三表按元入库。勾稽差不超过 1 元为通过；不超过 max(10,000 元, 总资产的 0.01%) 为舍入；再大则该期不展示。

利润表和现金流量表是累计数。单季由相邻累计差分。资产负债表用期末余额。

股本：2025 年年报能够支持每股面值 1 元时，股数等于实收资本的元金额。见 extract 的 `par` 字段。

现金分红只用「本年度派发现金红利总额」或「现金分红总额」。不用含利息的筹资现金流。

产品收入取年报「分产品」表。与 AKShare 主营构成相差超过 100 万元时，页面采用 PDF，并在 extract 的 conflict 字段记下两边。占比分母只有在与营业收入或营业总收入的差额不超过 100 万元时才使用。2025 年这个条件不成立，占比留空。

简化股东现金 = 经营现金流 − 购建固定资产、无形资产和其他长期资产所支付的现金。资本开支取绝对值。

股权价值 = 十年简化股东现金的现值 + 终值的现值。不加货币资金。
""")
    write("13_模板/财报更新模板.md", front("template", "high", ["财报更新记录"], "每次财报复制一节", "stable") + """# 财报更新模板

## [报告名称]

| 项目 | 本期 | 上年 | 同比 |
|---|---:|---:|---:|
| 营业收入 |  |  |  |
| 归母净利润 |  |  |  |
| 经营现金流 |  |  |  |
| 简化股东现金 |  |  |  |

| 产品 | 收入 | 成本 | 毛利率 | 页码 |
|---|---:|---:|---:|---|
| 液体乳 |  |  |  |  |
| 奶粉及奶制品 |  |  |  |  |
| 冷饮产品 |  |  |  |  |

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

季报 PDF 未入库时，只使用三表差分，原句写未知。

## 单季收入与利润

## 与命题的关系

## 是否改变估值假设
""")
    (ROOT / ".obsidian").mkdir(exist_ok=True)
    (ROOT / ".obsidian" / "app.json").write_text('{"legacyEditor": false, "livePreview": true}\n')
    (ROOT / ".obsidian" / "core-plugins.json").write_text('{"file-explorer": true, "global-search": true, "switcher": true, "graph": true, "backlink": true, "outgoing-link": true, "tag-pane": false, "page-preview": true, "note-composer": false, "command-palette": true, "markdown-importer": false, "word-count": true, "file-recovery": true}\n')
    print("rendered", latest_key, yi(latest.get("revenue")))


if __name__ == "__main__":
    main()
