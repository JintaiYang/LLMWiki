import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import extract_financials as ex


def row(period, code, name, amount):
    return {"REPORT_DATE": period, "DATE_TYPE_CODE": code, "STD_ITEM_NAME": name, "AMOUNT": amount}


def statements(year, revenue=10_000_000_000, h1=False):
    period = f"{year}0630" if h1 else f"{year}1231"
    code = "002" if h1 else "001"
    profit = 2_000_000_000 if not h1 else 1_000_000_000
    eps = 0.5 if not h1 else 0.25
    income = [
        row(period, code, "营业额", revenue),
        row(period, code, "销售成本", revenue * 0.6),
        row(period, code, "毛利", revenue * 0.4),
        row(period, code, "股东应占溢利", profit),
        row(period, code, "每股基本盈利", eps),
        row(period, code, "销售及分销费用", revenue * 0.25),
        row(period, code, "应占联营公司溢利", -100_000_000),
    ]
    balance = [
        row(period, code, "总资产", 100_000_000_000),
        row(period, code, "总负债", 40_000_000_000),
        row(period, code, "总权益", 60_000_000_000),
        row(period, code, "现金及等价物", 8_000_000_000),
        row(period, code, "短期贷款", 3_000_000_000),
        row(period, code, "长期贷款", 4_000_000_000),
        row(period, code, "股本", 353_000_000),
        row(period, code, "商誉", 7_000_000_000),
    ]
    cash = [
        row(period, code, "经营业务现金净额", 5_000_000_000 if not h1 else 2_000_000_000),
        row(period, code, "购建固定资产", -2_000_000_000 if not h1 else -800_000_000),
        row(period, code, "购建无形资产及其他资产", -100_000_000 if not h1 else -40_000_000),
        row(period, code, "已付股息(融资)", -1_000_000_000 if not h1 else -400_000_000),
        row(period, code, "拟派股息", 9_999),
        row(period, code, "分配股利、利润或偿付利息支付的现金", 8_888),
    ]
    return income, balance, cash


class IdentityTest(unittest.TestCase):
    def test_pass_within_one_yuan(self):
        self.assertEqual(common.assess_identity(100, 40, 60)[0], "pass")

    def test_round_within_limit(self):
        status, gap = common.assess_identity(100_000_000, 40_000_000, 59_995_000)
        self.assertEqual(status, "round")
        self.assertAlmostEqual(gap, 5_000)

    def test_fail_above_limit(self):
        status, _ = common.assess_identity(100_000_000, 10_000_000, 10_000_000)
        self.assertEqual(status, "fail")


class TransformTest(unittest.TestCase):
    def test_missing_is_not_zero(self):
        self.assertIsNone(common.to_float(None))
        self.assertIsNone(common.to_float("--"))
        self.assertIsNone(common.to_float(""))
        self.assertEqual(common.to_float(0), 0.0)

    def test_owner_cash_null_when_capex_missing(self):
        self.assertIsNone(common.owner_cash(10, None))
        self.assertEqual(common.owner_cash(10, -3), 7)

    def test_gross_keeps_reported_when_diff_exceeds_one_million(self):
        value, source = common.resolve_gross(5_000_000, 10_000_000, 3_000_000)
        self.assertEqual(value, 5_000_000)
        self.assertEqual(source, "reported_diff")

    def test_gross_calculated_when_reported_missing(self):
        value, source = common.resolve_gross(None, 10, 4)
        self.assertEqual(value, 6)
        self.assertEqual(source, "calculated")

    def test_yoy_blank_when_base_not_positive(self):
        self.assertIsNone(common.yoy(10, 0))
        self.assertIsNone(common.yoy(10, -1))
        self.assertAlmostEqual(common.yoy(110, 100), 0.1)

    def test_yi_half_up(self):
        self.assertEqual(common.yuan_to_yi(123_455_000_000), "1234.6")
        self.assertIsNone(common.yuan_to_yi(None))

    def test_half_year_diff_and_balance_not_differenced(self):
        later = {"revenue": 10, "assets": 100, "cfo": 5, "capex": 2, "st_debt": 1, "lt_debt": 1, "bonds": None, "debt_total": 2, "debt_scope": "短期贷款+长期贷款"}
        earlier = {"revenue": 4, "assets": 80, "cfo": 2, "capex": 1}
        half = common.single_quarter(later, earlier)
        self.assertEqual(half["revenue"], 6)
        self.assertEqual(half["assets"], 100)
        self.assertEqual(half["owner_cash"], 2)
        self.assertIsNone(half["shares"])

    def test_fx_quoted_per_hundred(self):
        self.assertAlmostEqual(common.cny_per_hkd(91.2), 0.912)
        self.assertIsNone(common.cny_per_hkd(None))

    def test_market_cap_needs_fx(self):
        self.assertIsNone(common.market_cap_cny(10, 100, None))
        self.assertEqual(common.market_cap_cny(10, 100, 0.9), 900)


class BuildTest(unittest.TestCase):
    def test_share_capital_is_not_share_count_and_dividend_is_cash(self):
        income, balance, cash = statements(2025)
        extract = ex.build_extract(income, balance, cash)
        row = extract["annual"]["20251231"]
        self.assertEqual(row["shares"], 4_000_000_000)
        self.assertNotEqual(row["shares"], row["share_capital"])
        self.assertEqual(row["dividend"], 1_000_000_000)
        self.assertEqual(row["capex"], 2_100_000_000)
        self.assertEqual(row["owner_cash"], 2_900_000_000)
        self.assertEqual(row["debt_total"], 7_000_000_000)
        self.assertEqual(row["debt_scope"], "短期贷款+长期贷款")
        self.assertIsNone(row["bonds"])
        self.assertIsNone(row["rd"])
        self.assertEqual(row["identity"], "pass")

    def test_h2_equals_year_minus_h1(self):
        fy = statements(2025, revenue=10_000_000_000)
        h1 = statements(2025, revenue=4_000_000_000, h1=True)
        extract = ex.build_extract(fy[0] + h1[0], fy[1] + h1[1], fy[2] + h1[2])
        h2 = extract["halves"]["2025H2"]
        self.assertEqual(h2["revenue"], 6_000_000_000)
        self.assertEqual(h2["assets"], 100_000_000_000)
        self.assertNotEqual(h2["assets"], 0)

    def test_debt_blank_when_a_loan_line_missing(self):
        income, balance, cash = statements(2025)
        balance = [item for item in balance if item["STD_ITEM_NAME"] != "长期贷款"]
        extract = ex.build_extract(income, balance, cash)
        self.assertIsNone(extract["annual"]["20251231"]["debt_total"])

    def test_capex_blank_when_both_lines_missing(self):
        income, balance, cash = statements(2025)
        cash = [item for item in cash if "购建" not in item["STD_ITEM_NAME"]]
        extract = ex.build_extract(income, balance, cash)
        row = extract["annual"]["20251231"]
        self.assertIsNone(row["capex"])
        self.assertIsNone(row["owner_cash"])

    def test_failed_identity_is_not_displayed(self):
        income, balance, cash = statements(2025)
        balance = [dict(item, AMOUNT=1) if item["STD_ITEM_NAME"] == "总资产" else item for item in balance]
        extract = ex.build_extract(income, balance, cash)
        self.assertNotIn("20251231", extract["annual"])
        self.assertEqual(extract["rejected"][0]["period"], "20251231")


if __name__ == "__main__":
    unittest.main()
