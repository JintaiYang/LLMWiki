# 苹果公司 LLM Wiki 与研究台

确认日期：2026-12-06。用户已确认：按茅台 PRO 的研究库完成度，为 Apple Inc. 建独立库，并加一套对齐宁德时代的本地研究台。

## 目标与边界

在仓库根目录 `苹果/` 建立一股一库。公司是 Apple Inc.，证券代码 AAPL，CIK `0000320193`，上市地 Nasdaq。研究基准日 2026-12-06。财务截止到当日已经归档的最新 10-K 或 10-Q；2027 财年第一季尚未结束，不补未公布期间。

本库自行下载、保存和计算。不读取、不改写、不引用 `美股50` 或其他公司库的页面、数字和结论。视觉外壳可以沿用本地研究台的样式和图表库，数据与判断不沿用。

只供研究，不构成投资建议。不输出买入、卖出或仓位。目标价不能脱离假设单独出现。没有行情日期，就不计算安全边际。

## 目录

```
苹果/
  Home.md
  00_导航与规则/   导航首页、维护契约、页面索引、操作日志
  01_投资驾驶舱/   一页投资摘要、核心投资命题、反方论证、市场预期与预期差、研究待办
  02_原始资料/     原始资料索引、sec/raw、sec/extract.json
  03_公司/         商业模式、产品与服务、地区与渠道、管理层与资本配置
  04_行业/         行业与竞争格局、护城河与定价权、增长驱动树
  05_财务/         财务质量总览、历史财务数据、预测与实际对照
  06_行业插件/     硬件与服务关键指标
  07_命题/         命题一 服务与安装基数、命题二 回购与每股增长、命题三 硬件增长中枢
  08_估值/         估值方法选择、三情景估值、反向估值、valuation.json
  09_风险与催化剂/ 风险与证伪、催化剂日历
  10_验证与跟踪/   关键指标跟踪器、投资命题验证日志、财报更新记录
  11_决策与复盘/   初始研究备忘录、判断变更记录
  12_来源库/       来源索引、数据口径说明
  13_模板/         财报更新模板、投资命题模板、季度复盘模板
  14_质量检查/     数据勾稽与浏览器检查记录
  dashboard/       本地研究台
  scripts/         获取、抽取、估值、页面数字、研究台构建与测试
```

每页 YAML 至少包含 `type`、`company: Apple Inc.`、`ticker: AAPL`、`status`、`evidence_level`、`as_of`、`last_verified`、`related`、`next_action`。双链只写文件名。

## 证据

每条陈述标为：事实、公司指引、公司陈述、外部预测、推断、假设、未知。年报里的品牌、生态和竞争叙述是公司陈述，不是独立事实。

证据等级：

- `high`：10-K、10-Q、经抽取后可重复计算的 SEC companyfacts
- `medium`：单一权威来源，或原始快照里的收盘价
- `low`：研究者推断
- `unverified`：未回溯原文

缺失保持空白，不用 0 代替。负的对比基数不计算普通增长率。

## 数据

主源是 SEC。`scripts/fetch_sec.py` 把原始响应写到 `02_原始资料/sec/raw/`，已存在的文件不覆盖，除非显式传入 `--refresh`。请求带可识别的 User-Agent，请求间隔不低于 0.15 秒。

必取文件：

- `companyfacts.json`：`https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json`
- `submissions.json`：`https://data.sec.gov/submissions/CIK0000320193.json`
- 自 2016 财年起每一份 10-K 的主文档 HTML，文件名含 accession

`scripts/extract_financials.py` 只读 raw，写出 `02_原始资料/sec/extract.json`。金额在 JSON 里用美元整数。同一概念、同一截止日、同一期初期限，取 `filed` 最晚的一条；`filed` 相同则优先带 `frame` 的一条。

流量科目：

- 年度：表格为 10-K 或 10-K/A，`fp` 为 FY，起止日间隔 350 至 380 天
- 单季：表格为 10-Q 或 10-Q/A，`fp` 为 Q1、Q2 或 Q3，间隔 80 至 100 天
- 第四季：同一财年年度值减去前三季。三季不齐则第四季为 null。资产负债表不差分

历史窗口从 2016 财年到最新已归档完整财年。单季从 companyfacts 里能满足上述规则的最早一期取到最新一期。

概念及回退：

| 字段 | 首选标签 | 回退 |
|---|---|---|
| revenue | RevenueFromContractWithCustomerExcludingAssessedTax | SalesRevenueNet |
| cost | CostOfGoodsAndServicesSold | CostOfRevenue |
| gross_profit | GrossProfit | revenue − cost |
| rd | ResearchAndDevelopmentExpense | 无则 null |
| sga | SellingGeneralAndAdministrativeExpense | 无则 null |
| operating_income | OperatingIncomeLoss | 无则 null |
| pretax | IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest | IncomeLossFromContinuingOperationsBeforeIncomeTaxes |
| tax | IncomeTaxExpenseBenefit | 无则 null |
| net_income | NetIncomeLoss | 无则 null |
| eps_diluted | EarningsPerShareDiluted | 无则 null |
| shares_diluted | WeightedAverageNumberOfDilutedSharesOutstanding | 无则 null |
| shares_end | CommonStockSharesOutstanding | 无则改用稀释加权股并标明 |
| cfo | NetCashProvidedByUsedInOperatingActivities | 无则 null |
| capex | PaymentsToAcquirePropertyPlantAndEquipment | 无则 null |
| dividends | PaymentsOfDividends | 取绝对值 |
| buybacks | PaymentsForRepurchaseOfCommonStock | 取绝对值 |
| sbc | ShareBasedCompensation | 无则 null |
| cash | CashAndCashEquivalentsAtCarryingValue | 无则 null |
| securities_current | MarketableSecuritiesCurrent | 无则 null |
| securities_noncurrent | MarketableSecuritiesNoncurrent | 无则 null |
| assets | Assets | 无则 null |
| liabilities | Liabilities | 无则 null |
| equity | StockholdersEquity | 无则 null |
| commercial_paper | CommercialPaper | 无则 null |
| debt_current | LongTermDebtCurrent | 无则 null |
| debt_long | LongTermDebtNoncurrent | 无则 null |

简化股东现金 = 经营现金流 − 资本开支。它不是自由现金流，也不是归母自由现金流。股份支付已在净利润中扣除、又在经营现金流中加回，因此简化股东现金高于扣掉股份支付后的现金。两列都保留。

净现金 = 现金及现金等价物 + 流动有价证券 + 非流动有价证券 − 商业票据 − 一年内到期长期债务 − 长期债务。任一减项缺失则净现金为 null，不把缺失当成 0。

产品与地区收入从 10-K 原文表格或 iXBRL 提取：iPhone、Mac、iPad、可穿戴家居与配件、服务；美洲、欧洲、大中华、日本、亚太其余。解析失败的年份留空。产品或服务毛利率只有原文有表才记录。活跃设备基数只有 10-K 正文出现才记录，并保存原句；电话会和记忆中的数字不入库。

行情与财报分开。`scripts/fetch_price.py` 保存原始响应，采用不晚于 2026-12-04 的最后一个交易日收盘价。取不到则价格、市值、安全边际和反向估值都写未知，不编造。

展示：页面和看板用亿美元，保留一位小数；每股美元保留两位；比率保留一位小数。勾稽用原始美元。同比在基数非正时为空。

## 命题

三条命题先定问题，状态由 extract 计算，不预写结论。

命题一，服务与安装基数。看服务收入占比是否高于五年前，以及最近一个完整财年服务收入是否同比增长。占比上升且收入增长为正，状态为部分验证。活跃设备数或服务毛利率缺失时，不能标成已验证。证伪条件：服务占比连续两个完整财年下降，或服务收入同比为负。

命题二，回购与每股增长。看期末流通股是否少于五年前，以及最近一个完整财年回购现金是否大于分红。两条都成立则为部分验证。证伪条件：期末流通股高于五年前。简化股东现金为负的年份若仍回购，写入反对证据，不单独当成增长证伪。

命题三，硬件增长中枢。硬件收入 = 总收入 − 服务收入，服务缺失则该年为 null。最近三个可计算的完整财年硬件复合增速低于 5%，且同期服务复合增速更高，则「硬件已不是增长主引擎」为部分验证。证伪条件：最近三个完整财年的硬件收入同比都达到或超过 8%。

每条命题页包含主张、支持证据、反对证据、验证指标、证伪条件、盈利与估值影响。影响写推断，不写目标价。

一致预期、卖方目标价和第三方市场份额没有入库来源时写未知。催化剂只登记原文里的日期，不编造下一次财报发布时间。预测与实际对照在尚无已登记预测时保持空白。

## 估值

显式期 10 年。第 t 年简化股东现金 = 最新完整财年 C0 × (1+g)^t，t 从 1 到 10。终值 = 第 10 年现金 × (1+g_term) / (r − g_term)，再按 10 年折现。股权价值 = 显式期现值 + 终值现值 + 净现金。每股价值 = 股权价值 / 期末流通股。期末流通股缺失时改用稀释加权股，并在页面标明。折现率必须大于永续增长率，否则该情景无输出。

C0 不是正数，或净现金为 null 时，三情景每股价值写未知。

令 cagr5 为最近五个完整财年简化股东现金的四年复合增速：cagr5 = (C_t / C_{t-4})^(1/4) − 1。C_t 或 C_{t-4} 不是正数，则 cagr5 未知，三情景不填增速。clamp(x, lo, hi) = min(max(x, lo), hi)。

预设都是假设：

- 悲观：g = clamp(cagr5 − 0.02, −0.05, 0.04)，g_term = 0.015，r = 0.09
- 基准：g = clamp(cagr5, 0, 0.08)，g_term = 0.025，r = 0.08
- 乐观：g = clamp(cagr5 + 0.02, 0.02, 0.12)，g_term = 0.030，r = 0.07

反向估值固定基准情景的 r 与 g_term，在 g ∈ [−0.20, 0.25] 上用二分法求解，使股权价值等于收盘价乘以同一股本。无解则写「区间内无解」。市值与每股价值使用同一股本，页面写明股本日期和行情日期可以不同。

看板里的假设可以改。非法输入（折现率不大于永续增长、空值、非数字）显示明确状态，不算出一个数。切换历史财报不重置用户改过的假设。

## 研究台

本地静态页，脚本只绑定 `127.0.0.1`，端口 `8769`。不从 CDN 加载脚本。图表库从本库 `dashboard/vendor/` 读取。

章节：公司概览、财务指标、利润流向、产品与地区、现金与股东回报、估值实验室、数据来源。

财务指标支持报告期、年度、单季、TTM、分组和搜索。TTM 只加总流量，存量用当期末余额。利润流向用苹果口径：净销售额、营业成本、研发、销售及管理、经营利润、税、净利润。不使用归母净利润、少数股东或税金及附加这些苹果报表没有的科目。产品与地区只展示解析成功的年份。来源链接指向本库原始文件。

金额单位为亿美元。导出 CSV 含公司名、代码和当前已纳入的报告期。

## 验收

1. `python3 苹果/scripts/test_extract.py` 通过：资产减负债减股东权益的绝对值不超过 500 万美元；毛利与收入减成本的差不超过 100 万美元；前三季加第四季等于年度；资产负债表单季不等于差分；缺失不是 0。
2. `python3 苹果/scripts/test_valuation.py` 通过：基准情景折现率大于永续增长；终值单独折现、不重复计算第 10 年现金；有行情时，把反向增速代回模型，股权价值与市值的相对误差小于 0.1%；无行情时反向结果为未知。
3. 一页投资摘要、历史财务数据和 `dashboard/data.json` 里的最新财年收入、净利润、经营现金流与 extract 的原始美元在展示四舍五入后一致。
4. 研究台在浏览器中可切换年度、单季和 TTM，搜索空态可见，估值非法输入有提示，来源链接返回本地文件。桌面与 390 宽布局可用。
5. 页面不出现未登记的股价、目标价或第三方市场份额。
