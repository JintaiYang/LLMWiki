from decimal import Decimal, ROUND_HALF_UP

FLOW_FIELDS = [
    "revenue", "revenue_total", "cost", "gross_profit", "tax_surcharge", "selling", "admin", "rd",
    "finance", "operating_income", "pretax", "tax", "net_income", "net_income_parent",
    "cfo", "capex", "dividend",
]
STOCK_FIELDS = [
    "cash", "assets", "liabilities", "equity", "equity_parent", "shares",
    "st_debt", "lt_debt", "bonds", "current_noncurrent", "lease",
]
DEBT_FIELDS = ["st_debt", "lt_debt", "bonds", "current_noncurrent", "lease"]
FIELD_COLUMNS = {
    "revenue": ["营业收入", "营业总收入"],
    "revenue_total": ["营业总收入"],
    "cost": ["营业成本"],
    "gross_profit": ["毛利"],
    "tax_surcharge": ["税金及附加", "营业税金及附加"],
    "selling": ["销售费用"],
    "admin": ["管理费用"],
    "rd": ["研发费用"],
    "finance": ["财务费用"],
    "operating_income": ["营业利润"],
    "pretax": ["利润总额"],
    "tax": ["所得税费用"],
    "net_income": ["净利润"],
    "net_income_parent": ["归属于母公司所有者的净利润"],
    "eps_basic": ["基本每股收益"],
    "eps_diluted": ["稀释每股收益"],
    "cfo": ["经营活动产生的现金流量净额"],
    "capex": ["购建固定资产、无形资产和其他长期资产支付的现金", "购建固定资产、无形资产和其他长期资产所支付的现金"],
    "cash": ["货币资金"],
    "assets": ["资产总计", "资产合计"],
    "liabilities": ["负债合计"],
    "equity": ["所有者权益合计", "股东权益合计", "所有者权益(或股东权益)合计"],
    "equity_parent": ["归属于母公司所有者权益合计", "归属于母公司股东权益合计"],
    "shares": ["实收资本(或股本)", "实收资本（或股本）"],
    "minority": ["少数股东权益"],
    "st_debt": ["短期借款"],
    "lt_debt": ["长期借款"],
    "bonds": ["应付债券"],
    "current_noncurrent": ["一年内到期的非流动负债"],
    "lease": ["租赁负债"],
    "dividend": ["分配股利、利润支付的现金"],
}
AS_OF = "20261206"
VALID_MD = {"0331", "0630", "0930", "1231"}


def to_float(value):
    if value is None or value == "" or value == "--":
        return None
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, str):
        value = value.replace(",", "").replace("，", "").strip()
        if value in ("", "--", "None", "nan"):
            return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def norm_period(value):
    if value is None:
        return None
    text = str(value).replace("-", "")[:8]
    if len(text) != 8 or not text.isdigit() or text[4:] not in VALID_MD:
        return None
    if text > AS_OF:
        return None
    return text


def assess_identity(assets, liabilities, equity):
    if assets is None or liabilities is None or equity is None:
        return "fail", None
    gap = abs(assets - liabilities - equity)
    if gap <= 1:
        return "pass", gap
    limit = max(10_000, assets * 0.0001)
    if gap <= limit:
        return "round", gap
    return "fail", gap


def owner_cash(cfo, capex):
    if cfo is None or capex is None:
        return None
    return cfo - abs(capex)


def resolve_gross(reported, revenue, cost):
    if reported is not None and revenue is not None and cost is not None:
        if abs(reported - (revenue - cost)) > 1_000_000:
            return reported, "reported_diff"
        return reported, "reported"
    if reported is not None:
        return reported, "reported"
    if revenue is not None and cost is not None:
        return revenue - cost, "calculated"
    return None, None


def yoy(current, base):
    if current is None or base is None or base <= 0:
        return None
    return current / base - 1


def yuan_to_yi(yuan):
    if yuan is None:
        return None
    quant = (Decimal(str(yuan)) / Decimal("100000000")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return format(quant, "f")


def yuan_per_share(value):
    if value is None:
        return None
    quant = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(quant, "f")


def debt_total(period):
    values = [period.get(field) for field in DEBT_FIELDS]
    if any(value is None for value in values):
        return None
    return sum(values)


def single_quarter(later, earlier):
    out = {}
    for field in FLOW_FIELDS:
        left, right = later.get(field), earlier.get(field)
        out[field] = None if left is None or right is None else left - right
    for field in STOCK_FIELDS:
        out[field] = later.get(field)
    return out


def ttm_flow(ytd, annual, period, field):
    if period.endswith("1231"):
        return annual.get(period, {}).get(field)
    year, md = int(period[:4]), period[4:]
    parts = [
        annual.get(f"{year - 1}1231", {}).get(field),
        ytd.get(period, {}).get(field),
        ytd.get(f"{year - 1}{md}", {}).get(field),
    ]
    if any(part is None for part in parts):
        return None
    return parts[0] + parts[1] - parts[2]
