# 苹果公司 LLM Wiki Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `苹果/` 建立独立的 Apple Inc. 研究库和本地研究台，数字只来自本库保存的 SEC 原文和带日期的行情快照。

**Architecture:** `fetch_sec.py` 把 companyfacts、submissions 和 2016 财年起的 10-K 主文档写入 `02_原始资料/sec/raw/`。`sec_extract.py` 只读这些文件，产出 `extract.json`。估值、财务页和研究台都只读 extract 与行情快照。叙事页在抽取测试通过后撰写，金额回指 extract。

**Tech Stack:** Python 3 标准库、本地 Chart.js / Lucide、`dashboard_server.py` 绑定 127.0.0.1:8769。

## Global Constraints

- 规格：`docs/superpowers/specs/2026-12-06-apple-llm-wiki-design.md`
- 不读取、不引用 `美股50` 或其他公司库的数字和结论
- 原始金额用美元整数；展示用亿美元、一位小数、ROUND_HALF_UP
- 缺失保持 null，不用 0 代替；负基数不计算普通同比
- 简化股东现金 = 经营现金流 − 资本开支，不称为自由现金流
- 不输出买入、卖出、仓位或脱离假设的目标价
- 不覆盖已有 raw 文件，除非 `--refresh`
- 不提交 git，除非用户明确要求

---

### Task 1: 下载 SEC 原文

**Files:**
- Create: `苹果/scripts/fetch_sec.py`
- Create: `苹果/02_原始资料/sec/raw/`

**Interfaces:**
- Produces: `companyfacts.json`、`submissions.json`、`10k/{fy}-{accession}.htm`

- [ ] 下载 companyfacts 与 submissions，并合并 submissions 的历史分片
- [ ] 每个 2016 财年及以后的 10-K 只下载一份主文档
- [ ] 已存在文件跳过

### Task 2: 抽取与勾稽

**Files:**
- Create: `苹果/scripts/sec_extract.py`
- Create: `苹果/scripts/test_extract.py`
- Create: `苹果/02_原始资料/sec/extract.json`

**Interfaces:**
- Consumes: raw companyfacts 与 10-K HTML
- Produces: `extract_company(raw_dir) -> dict`，含 `annual`、`quarters`、`segments`、`meta`

- [ ] 按规格挑选事实、回退标签、第四季差分和净现金
- [ ] 从 10-K 提取产品与地区收入；失败年份留空
- [ ] 测试：资产负债勾稽、毛利勾稽、四季合计、存量不差分、缺失不是 0

### Task 3: 行情与估值

**Files:**
- Create: `苹果/scripts/fetch_price.py`
- Create: `苹果/scripts/valuation.py`
- Create: `苹果/scripts/test_valuation.py`
- Create: `苹果/08_估值/valuation.json`

**Interfaces:**
- Consumes: extract 的最新财年 C0、净现金、期末股本；行情收盘价
- Produces: `value_equity(c0, g, g_term, r, net_cash, shares) -> dict`；`solve_growth(...) -> float | None`

- [ ] 保存不晚于 2026-12-04 的最后交易日收盘原始响应；失败则价格为 null
- [ ] 三情景与反向估值按规格公式
- [ ] 测试：折现率约束、终值不重复第 10 年、反向代回误差 < 0.1%

### Task 4: 研究库页面

**Files:**
- Create: 规格目录中的全部 Markdown 与 `.obsidian/app.json`
- Create: `苹果/scripts/render_financials.py`

**Interfaces:**
- Consumes: `extract.json`、`valuation.json`
- Produces: `05_财务/历史财务数据.md` 由脚本生成，避免手抄错行

- [ ] 导航、契约、模板、来源和口径先落盘
- [ ] 财务表由脚本生成
- [ ] 驾驶舱、公司、行业、命题、估值和风险页只使用 extract 中的数字，并标明事实、推断、假设、未知

### Task 5: 研究台

**Files:**
- Create: `苹果/dashboard/index.html`、`app.js`、`base.css`、`style.css`、`data.json`、`favicon.svg`、`vendor/`
- Create: `苹果/scripts/build_dashboard.py`、`dashboard_server.py`

**Interfaces:**
- Consumes: `extract.json`、`valuation.json`
- Produces: `dashboard/data.json`

- [ ] 章节与规格一致；单位亿美元；利润流向不用 A 股科目
- [ ] 年度 / 单季 / TTM、搜索、估值非法输入、来源链接
- [ ] 浏览器核对桌面与 390 宽

### Task 6: 验收

- [ ] 运行 `test_extract.py`、`test_valuation.py`
- [ ] 核对摘要、财务表、data.json 的最新财年收入、净利润、经营现金流
- [ ] 把结果记入 `14_质量检查/` 和操作日志
