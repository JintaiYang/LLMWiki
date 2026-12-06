"""蒙牛港股三表的数值规则。金额单位是人民币元。"""
from decimal import Decimal, ROUND_HALF_UP

FLOW_FIELDS = [
    "revenue", "cost", "gross_profit", "selling", "admin", "rd",
    "other_income", "other_expense", "impairment", "interest_income", "finance",
    "associate", "joint_venture", "operating_income", "pretax", "tax",
    "net_income", "net_income_parent", "cfo", "capex", "dividend",
]
STOCK_FIELDS = [
    "cash", "assets", "liabilities", "equity", "equity_parent", "share_capital",
    "goodwill", "associates_equity", "inventory", "receivables",
    "st_debt", "lt_debt", "bonds",
]
FIELD_COLUMNS = {
    "revenue": ["营业额", "营运收入"],
    "cost": ["销售成本"],
    "gross_profit": ["毛利"],
    "selling": ["销售及分销费用"],
    "admin": ["行政开支"],
    "rd": ["研发费用", "研究及开发开支"],
    "other_income": ["其他收入"],
    "other_expense": ["其他支出"],
    "impairment": ["减值及拨备"],
    "interest_income": ["利息收入"],
    "finance": ["融资成本"],
    "associate": ["应占联营公司溢利"],
    "joint_venture": ["应占合营公司溢利"],
    "operating_income": ["经营溢利"],
    "pretax": ["除税前溢利"],
    "tax": ["税项"],
    "net_income": ["除税后溢利", "持续经营业务税后利润"],
    "net_income_parent": ["股东应占溢利"],
    "eps_basic": ["每股基本盈利"],
    "eps_diluted": ["每股摊薄盈利"],
    "cfo": ["经营业务现金净额"],
    "capex_ppe": ["购建固定资产"],
    "capex_intangible": ["购建无形资产及其他资产"],
    "dividend_raw": ["已付股息(融资)"],
    "cash": ["现金及等价物"],
    "assets": ["总资产"],
    "liabilities": ["总负债"],
    "equity": ["总权益"],
    "equity_parent": ["股东权益"],
    "share_capital": ["股本"],
    "goodwill": ["商誉"],
    "associates_equity": ["联营公司权益"],
    "inventory": ["存货"],
    "receivables": ["应收帐款"],
    "st_debt": ["短期贷款"],
    "lt_debt": ["长期贷款"],
    "bonds": ["可转换票据及债券"],
}
IGNORED_DIVIDEND_COLUMNS = [
    "拟派股息",
    "分配股利、利润或偿付利息支付的现金",
    "分配股利、利润或偿付利息所支付的现金",
]
AS_OF = "20261206"
VALID_MD = {"0630", "1231"}
COMPANY = "中国蒙牛乳业有限公司"
TICKER = "02319.HK"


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
    text = str(value).replace("-", "").replace("/", "")[:8]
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
    limit = max(10_000, abs(assets) * 0.0001)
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


def pct(value):
    if value is None:
        return None
    quant = (Decimal(str(value)) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return format(quant, "f")


def loan_total(st_debt, lt_debt, bonds):
    if st_debt is None or lt_debt is None:
        return None, None
    if bonds is None:
        return st_debt + lt_debt, "短期贷款+长期贷款"
    return st_debt + lt_debt + bonds, "短期贷款+长期贷款+可转换票据及债券"


def weighted_shares(net_income_parent, eps_basic):
    if net_income_parent is None or eps_basic is None or net_income_parent <= 0 or eps_basic <= 0:
        return None
    shares = net_income_parent / eps_basic
    if shares < 1_000_000_000 or shares > 10_000_000_000:
        return None
    return shares


def single_quarter(later, earlier):
    out = {}
    for field in FLOW_FIELDS:
        left, right = later.get(field), earlier.get(field)
        out[field] = None if left is None or right is None else left - right
    for field in STOCK_FIELDS:
        out[field] = later.get(field)
    out["owner_cash"] = owner_cash(out.get("cfo"), out.get("capex"))
    out["debt_total"] = later.get("debt_total")
    out["debt_scope"] = later.get("debt_scope")
    out["shares"] = None
    out["eps_basic"] = None
    out["gross_profit_source"] = "differenced"
    return out


def ttm_flow(annual, ytd, period, field):
    def value(table, key):
        row = table.get(key) or {}
        if not row.get("displayed"):
            return None
        return row.get(field)

    if period.endswith("1231"):
        return value(annual, period)
    if not period.endswith("0630"):
        return None
    year = int(period[:4])
    parts = [
        value(annual, f"{year - 1}1231"),
        value(ytd, period),
        value(ytd, f"{year - 1}0630"),
    ]
    if any(part is None for part in parts):
        return None
    return parts[0] + parts[1] - parts[2]


def cny_per_hkd(mid_rate):
    """中行中间价是每 100 港币折人民币。落在 50 到 150 时除以 100。"""
    rate = to_float(mid_rate)
    if rate is None or rate <= 0:
        return None
    if 50 <= rate <= 150:
        return rate / 100
    if 0.5 <= rate <= 1.5:
        return rate
    return None


def market_cap_cny(close_hkd, shares, fx):
    if close_hkd is None or shares is None or shares <= 0 or fx is None or fx <= 0:
        return None
    return close_hkd * shares * fx
