# -*- coding: utf-8 -*-
"""构建中国神华研究台。AKShare 新浪三表优先，原年报 CSV 作历史口径，iFinD 只补汇率。"""
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import csv, json, hashlib

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "02_原始资料/AKShare/20261206"
OUT = ROOT / "dashboard"
D = Decimal


def read_json(path):
    return json.loads(Path(path).read_text(), parse_float=D)


def normal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return D(str(value))
    except Exception:
        return None


def add(*values):
    if any(value is None for value in values):
        return None
    return sum(values, D(0))


def sub(left, right):
    if left is None or right is None:
        return None
    return left - right


def ratio(left, right, factor=100):
    if left is None or right is None or right == 0:
        return None
    if factor == 100 and right < 0:
        return None
    return left / right * factor


def yi(value):
    return None if value is None else value / D("100000000")


def main():
    snapshots = {kind: read_json(SNAP / f"sina_{kind}.json") for kind in ["income", "balance", "cashflow"]}
    raw = {}
    for kind, payload in snapshots.items():
        raw[kind] = {}
        for row in payload["records"]:
            raw[kind][str(row["报告日"])] = row
    dates = sorted(set(raw["income"]) & set(raw["balance"]) & set(raw["cashflow"]))
    specs = []

    def spec(key, label, group, unit, formula, field=None, table=None):
        specs.append(dict(key=key, label=label, group=group, unit=unit, formula=formula, field=field, table=table))

    fields = {
        "income": [
            ("revenue", "营业收入", "profit", "营业收入"),
            ("total_revenue", "营业总收入", "profit", "营业总收入"),
            ("cost", "营业成本", "profit", "营业成本"),
            ("net_profit", "归母净利润", "profit", "归属于母公司所有者的净利润"),
            ("consolidated_profit", "合并净利润", "profit", "净利润"),
            ("operating_profit", "营业利润", "profit", "营业利润"),
            ("pretax", "利润总额", "profit", "利润总额"),
            ("tax", "所得税费用", "profit", "所得税费用"),
            ("minority", "少数股东损益", "profit", "少数股东损益"),
            ("selling", "销售费用", "expense", "销售费用"),
            ("admin", "管理费用", "expense", "管理费用"),
            ("rd", "研发费用", "expense", "研发费用"),
            ("finance", "财务费用", "expense", "财务费用"),
            ("tax_add", "税金及附加", "expense", "营业税金及附加"),
            ("investment_income", "投资收益", "expense", "投资收益"),
            ("asset_impairment", "资产减值损失", "expense", "资产减值损失"),
            ("credit_impairment", "信用减值损失", "expense", "信用减值损失"),
        ],
        "cashflow": [
            ("cfo", "经营活动现金流净额", "cash", "经营活动产生的现金流量净额"),
            ("capex", "现金资本开支", "cash", "购建固定资产、无形资产和其他长期资产所支付的现金"),
            ("cash_sales", "销售收现", "cash", "销售商品、提供劳务收到的现金"),
            ("cfi", "投资活动现金流净额", "cash", "投资活动产生的现金流量净额"),
            ("cff", "筹资活动现金流净额", "cash", "筹资活动产生的现金流量净额"),
            ("cash_delta", "现金及等价物净增加", "cash", "现金及现金等价物净增加额"),
            ("cash_equivalents", "期末现金及现金等价物", "balance", "期末现金及现金等价物余额"),
        ],
        "balance": [
            ("cash", "货币资金", "balance", "货币资金"),
            ("assets", "总资产", "balance", "资产总计"),
            ("liabilities", "总负债", "balance", "负债合计"),
            ("equity", "归母权益", "balance", "归属于母公司股东权益合计"),
            ("total_equity", "合并所有者权益", "balance", "所有者权益(或股东权益)合计"),
            ("receivables", "应收账款", "working", "应收账款"),
            ("inventory", "存货", "working", "存货"),
            ("payables", "应付账款", "working", "应付账款"),
            ("current_assets", "流动资产", "balance", "流动资产合计"),
            ("current_liabilities", "流动负债", "balance", "流动负债合计"),
            ("fixed_assets", "固定资产及清理合计", "balance", "固定资产及清理合计"),
            ("construction", "在建工程", "balance", "在建工程合计"),
            ("short_debt", "短期借款", "balance", "短期借款"),
            ("long_debt", "长期借款", "balance", "长期借款"),
            ("bonds", "应付债券", "balance", "应付债券"),
            ("current_long_debt", "一年内到期非流动负债", "balance", "一年内到期的非流动负债"),
            ("leases", "租赁负债", "balance", "租赁负债"),
        ],
    }
    for table, rows in fields.items():
        for key, label, group, field in rows:
            point = table == "balance" or key == "cash_equivalents"
            spec(key, label, group, "亿元", "期末余额" if point else "本窗口流量", field, table)
    for args in [
        ("gross_profit", "毛利润", "profit", "亿元", "营业收入 − 营业成本"),
        ("gross_margin", "毛利率", "profit", "%", "毛利润 / 营业收入"),
        ("net_margin", "归母净利率", "profit", "%", "归母净利润 / 营业收入"),
        ("operating_margin", "营业利润率", "profit", "%", "营业利润 / 营业收入"),
        ("cash_surplus", "CFO − 现金CapEx", "cash", "亿元", "合并经营现金净额 − 购建长期资产现金支出；不是归母自由现金流"),
        ("cash_conversion", "现金利润比（合并）", "cash", "%", "经营现金净额 / 合并净利润"),
        ("capex_ratio", "资本开支 / 营收", "cash", "%", "现金资本开支 / 营业收入"),
        ("debt", "债务观察口径", "balance", "亿元", "短借 + 长借 + 租赁负债 + 一年内到期非流动负债；应付债券单元格为空时不按零计入"),
        ("net_cash_wide", "货币资金 − 债务观察", "balance", "亿元", "宽口径观察值，未扣受限资金，不等于可分配现金"),
        ("leverage", "资产负债率", "balance", "%", "总负债 / 总资产"),
        ("current_ratio", "流动比率", "balance", "倍", "流动资产 / 流动负债"),
        ("roe", "平均权益回报（年化）", "returns", "%", "归母净利润 / 期初期末平均归母权益 × 年化因子；不是加权ROE"),
        ("roa", "平均资产回报（年化）", "returns", "%", "合并净利润 / 期初期末平均总资产 × 年化因子"),
    ]:
        spec(*args)

    stock_keys = {item["key"] for item in specs if item["table"] == "balance"} | {"cash_equivalents"}
    records = {mode: {} for mode in ["ytd", "quarter", "ttm"]}
    quarter_end = {3: "0331", 6: "0630", 9: "0930", 12: "1231"}
    for day in dates:
        year, month = int(day[:4]), int(day[4:6])
        if month not in quarter_end or day[4:] != quarter_end[month]:
            continue
        previous = f"{year - 1}{day[4:]}"
        annual = f"{year - 1}1231"
        prior_quarter = f"{year}{quarter_end[month - 3]}" if month > 3 else f"{year - 1}1231"
        for mode in records:
            row = {}
            for item in specs:
                if not item["table"]:
                    continue
                value = normal(raw[item["table"]][day].get(item["field"]))
                if item["key"] not in stock_keys:
                    if mode == "quarter":
                        base = normal(raw[item["table"]].get(prior_quarter, {}).get(item["field"]))
                        value = sub(value, base)
                    elif mode == "ttm" and month != 12:
                        value = sub(add(normal(raw[item["table"]].get(annual, {}).get(item["field"])), value), normal(raw[item["table"]].get(previous, {}).get(item["field"])))
                row[item["key"]] = yi(value)
            row["gross_profit"] = sub(row["revenue"], row["cost"])
            row["cash_surplus"] = sub(row["cfo"], row["capex"])
            debt_parts = [row["short_debt"], row["long_debt"], row["leases"], row["current_long_debt"]]
            row["debt"] = add(*debt_parts, row["bonds"]) if row["bonds"] is not None else add(*debt_parts)
            row["net_cash_wide"] = sub(row["cash"], row["debt"])
            for key, left, right, factor in [
                ("gross_margin", "gross_profit", "revenue", 100),
                ("net_margin", "net_profit", "revenue", 100),
                ("operating_margin", "operating_profit", "revenue", 100),
                ("cash_conversion", "cfo", "consolidated_profit", 100),
                ("capex_ratio", "capex", "revenue", 100),
                ("leverage", "liabilities", "assets", 100),
                ("current_ratio", "current_assets", "current_liabilities", 1),
            ]:
                row[key] = ratio(row[left], row[right], factor)
            start = annual if mode == "ytd" else prior_quarter if mode == "quarter" else previous
            days = D(90) if mode == "quarter" else D(365) if mode == "ttm" or month == 12 else D(365) * month / 12
            factor = D(365) / days

            def average(key):
                field = next(item["field"] for item in specs if item["key"] == key)
                opening = normal(raw["balance"].get(start, {}).get(field))
                if opening is None or row[key] is None:
                    return None
                return (yi(opening) + row[key]) / 2

            row["roe"] = ratio(row["net_profit"], average("equity"))
            row["roa"] = ratio(row["consolidated_profit"], average("assets"))
            for key in ["roe", "roa"]:
                row[key] = row[key] * factor if row[key] is not None else None
            records[mode][day] = row

    periods = [day for day in records["ytd"] if day >= "20180101"]
    original = []
    with (ROOT / "data/historical_financials.csv").open() as handle:
        for item in csv.DictReader(handle):
            original.append({key: (item[key] if key in ["year", "source", "basis"] else D(item[key])) for key in item})

    latest = json.loads((ROOT / "data/latest.json").read_text())
    operations = [
        ("商品煤产量", latest["coal_output_mt"], "百万吨", "2026年前三季度；上年同范围 390.9"),
        ("煤炭销量", latest["coal_sales_mt"], "百万吨", "其中自产煤 376.1 百万吨"),
        ("自产动力煤不含税均价", latest["own_thermal_price"], "元/吨", "不能直接减生产成本得到利润"),
        ("自产煤单位生产成本", latest["coal_cost_yuan_t"], "元/吨", "上年同范围 163.9 元/吨"),
        ("售电量", latest["power_sales_twh"], "亿千瓦时", f"均价 {latest['power_price_yuan_mwh']} 元/兆瓦时"),
        ("铁路周转量", latest["rail_bntkm"], "十亿吨公里", "前三季度"),
    ]
    segments = [
        dict(name="煤炭", pbt=D("415.24"), change="+6.6%", note="成本、价格和结构共同作用"),
        dict(name="电力", pbt=D("78.35"), change="−31.9%", note="上年同范围税前利润 115.04 亿元"),
        dict(name="铁路", pbt=D("111.83"), change="+8.5%", note="抵销前，大部分收入来自内部交易"),
        dict(name="港口", pbt=D("21.62"), change="−3.7%", note="不完全跟随煤炭"),
        dict(name="航运", pbt=D("5.72"), change="+19.2%", note="规模较小"),
        dict(name="煤化工", pbt=D("31.01"), change="由亏转盈", note="上年同范围 −9.18 亿元，含低基数"),
    ]
    dividends = []
    for row in read_json(SNAP / "dividends.json")["records"]:
        cash = normal(row.get("派息"))
        if row.get("进度") != "实施" or cash is None:
            continue
        dividends.append(dict(announced=str(row["公告日期"])[:10], ex_date=str(row["除权除息日"])[:10], per_ten=cash, per_share=cash / 10))

    a_rows = read_json(SNAP / "a_history.json")["records"]
    a_close = a_rows[-1]
    h_rows = read_json(SNAP / "hk_daily_tail.json")["records"]
    h_close = h_rows[-1]
    shares = D("21866434304")
    price = D(str(a_close["收盘"]))
    h_price = D(str(h_close["close"]))
    fx = D("0.856")
    model = read_json(ROOT / "02_原始资料/深度研究_20261205/decimal_model.json")
    cases = [dict(name=item["name"], profit=item["profit_2027"], eps=item["eps"], dps=item["dps"], pe=item["pe_value"], ddm=item["ddm"], fcfe=item["fcfe"]) for item in model["cases"]]

    sankey = {"years": {}}
    for day, row in records["ytd"].items():
        if not day.endswith("1231") or day < "20180101":
            continue
        sankey["years"][day[:4]] = dict(revenue=row["revenue"], total=row["total_revenue"], interest=None, cogs=row["cost"], tax_add=row["tax_add"], sale=row["selling"], manage=row["admin"], research=row["rd"], finance=row["finance"], impair_asset=row["asset_impairment"], impair_credit=row["credit_impairment"], operate_profit=row["operating_profit"], total_profit=row["pretax"], tax=row["tax"], parent=row["net_profit"], minority=row["minority"])

    checks = []

    def check(name, ok, detail):
        checks.append(dict(name=name, passed=bool(ok), detail=detail))

    q3 = records["ytd"]["20260930"]
    for key, expected in [("revenue", "2960.31"), ("net_profit", "444.03"), ("cfo", "927"), ("capex", "471.81"), ("assets", "9151.40"), ("cash", "1331.74")]:
        gap = abs(q3[key] - D(expected))
        check("2026Q3对照三季报 / " + key, gap < D("0.02"), str(q3[key]))
    check("资产=负债+权益 / 20260930", abs(q3["assets"] - q3["liabilities"] - q3["total_equity"]) < D("0.02"), str(q3["assets"]))
    check("债务观察口径 / 20260930", abs(q3["debt"] - D("1628.53")) < D("0.02"), str(q3["debt"]))
    y2025 = next(item for item in original if item["year"] == "2025")
    check("2025原年报利润", abs(records["ytd"]["20251231"]["net_profit"] - y2025["profit"]) < D("0.02"), "渠道与原年报同为528.49亿")
    check("2024渠道已重述", abs(records["ytd"]["20241231"]["net_profit"] - D("558.05")) < D("0.02") and abs(next(item["profit"] for item in original if item["year"] == "2024") - D("586.71")) < D("0.02"), "原年报586.71，渠道558.05，页面分开")
    check("A股收盘", price == D("49.66") and str(a_close["日期"]).startswith("2026-12-04"), str(a_close["日期"]))
    check("H股收盘", h_price == D("38.34") and str(h_close["date"]).startswith("2026-12-04"), "AKShare stock_hk_daily")
    check("单季差分", records["quarter"]["20251231"]["revenue"] == sub(records["ytd"]["20251231"]["revenue"], records["ytd"]["20250930"]["revenue"]), "2025Q4来自同一快照")
    check("资产负债表不差分", records["quarter"]["20251231"]["assets"] == records["ytd"]["20251231"]["assets"], "期末余额")
    check("估值情景保留", len(cases) == 3 and D(cases[1]["fcfe"]) == D(model["cases"][1]["fcfe"]), "不在页面重算30年现金流")

    def manifest(path, title, provider):
        file = Path(path)
        return dict(title=title, provider=provider, file=str(file.relative_to(ROOT)), sha256=hashlib.sha256(file.read_bytes()).hexdigest(), bytes=file.stat().st_size)

    sources = [
        manifest(SNAP / "sina_income.json", "利润表", "AKShare stock_financial_report_sina"),
        manifest(SNAP / "sina_balance.json", "资产负债表", "AKShare stock_financial_report_sina"),
        manifest(SNAP / "sina_cashflow.json", "现金流量表", "AKShare stock_financial_report_sina"),
        manifest(SNAP / "a_history.json", "A股日线", "AKShare stock_zh_a_hist · 东方财富"),
        manifest(SNAP / "hk_daily_tail.json", "H股日线", "AKShare stock_hk_daily；stock_hk_hist 当日连接中断"),
        manifest(SNAP / "dividends.json", "分红实施", "AKShare stock_history_dividend_detail"),
        manifest(ROOT / "data/historical_financials.csv", "2016—2025原年报", "各年法定年报提取，见来源列"),
        manifest(ROOT / "data/latest.json", "2026年前三季度经营", "三季报 PDF，2026-11-03 提取并经 2026-12-05 复核"),
        manifest(ROOT / "02_原始资料/iFinD/IF-FX-HKD.json", "港元中间价", "iFinD；AKShare 汇率接口此前失败"),
        manifest(ROOT / "02_原始资料/深度研究_20261205/decimal_model.json", "三情景估值", "2026-12-05 Decimal 复算"),
    ]
    payload = dict(
        company=dict(name="中国神华", ticker="601088.SH", h_ticker="01088.HK"),
        as_of="2026-12-06",
        latest="20260930",
        unit="亿元人民币",
        market=dict(date="2026-12-04", a_price=price, h_price=h_price, fx=fx, h_rmb=h_price * fx, shares=shares / D("100000000"), a_cap=shares * price / D("100000000"), dividend_2025=D("2.01"), yield_2025=D("2.01") / price),
        periods=periods,
        metrics=specs,
        records=records,
        original=original,
        operations=[dict(name=name, value=D(str(value)), unit=unit, note=note) for name, value, unit, note in operations],
        segments=segments,
        dividends=dividends[:12],
        valuation=dict(date="2026-12-04", cases=cases, rates=[{"rate": rate, "fcfe": value} for rate, value in [("7%", "28.92"), ("8%", "26.18"), ("9%", "23.83"), ("10%", "21.80"), ("11%", "20.04")]], note="情景与折现敏感性摘自2026-12-05已复算模型，研究台不另写一套30年现金流。"),
        sankey=sankey,
        sources=sources,
        checks=checks,
        limitations=[
            "AKShare 新浪快照最新报告期为2026-09-30，与三季报头条一致；2024年归母利润为重述后558.05亿元，原年报为586.71亿元，两条序列不拼接。",
            "单季和TTM只在本批快照内差分。资产负债表保持期末值。负基数不计算普通比率。",
            "CFO减现金资本开支是合并简化剩余，不是归母自由现金流，也不能直接与股息比较后宣布覆盖。",
            "H股行情改用 stock_hk_daily，因为 stock_hk_hist 连接中断；汇率沿用已归档的 iFinD 中间价0.856。",
            "估值情景是研究假设，不是公司指引或一致预期。",
            "本快照中的2025年三季报归母利润为重述后427.80亿元，不是当初公布的390.52亿元。据此差分的2025年四季度不是原披露单季。",
        ],
    )

    def encode(value):
        if isinstance(value, D):
            return float(value)
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError(type(value).__name__)

    OUT.mkdir(exist_ok=True)
    (OUT / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=encode))
    report = dict(as_of=payload["as_of"], count=len(checks), passed=sum(item["passed"] for item in checks), checks=checks)
    target = ROOT / "14_质量检查/dashboard_v2_checks.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    failed = [item for item in checks if not item["passed"]]
    if failed:
        raise SystemExit(json.dumps(failed, ensure_ascii=False, indent=2))
    print(f"构建完成：{len(specs)} 项指标，{len(periods)} 个报告期，{len(checks)} 项核验通过")


if __name__ == "__main__":
    main()
