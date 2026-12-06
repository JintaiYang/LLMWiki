import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import extract_financials as ex


def bal(period, assets, liabilities, equity, **kw):
    row = {"报告日": period, "资产总计": assets, "负债合计": liabilities, "所有者权益合计": equity}
    row.update(kw)
    return row


class AliasTest(unittest.TestCase):
    def test_empty_first_alias_does_not_block_later_value(self):
        indexed = ex.index_rows([
            {"报告日": "20251231", "所有者权益合计": None, "所有者权益(或股东权益)合计": 15,
             "购建固定资产、无形资产和其他长期资产支付的现金": None,
             "购建固定资产、无形资产和其他长期资产所支付的现金": 4},
        ], 1)
        self.assertEqual(indexed["20251231"]["equity"], 15)
        self.assertEqual(indexed["20251231"]["capex"], 4)


class IdentityTest(unittest.TestCase):
    def test_pass_within_one_yuan(self):
        self.assertEqual(common.assess_identity(100, 40, 60)[0], "pass")

    def test_round_within_limit(self):
        assets, liabilities, equity = 100_000_000, 40_000_000, 59_995_000
        status, gap = common.assess_identity(assets, liabilities, equity)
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
        self.assertEqual(common.yuan_to_yi(123455000000), "1234.6")
        self.assertIsNone(common.yuan_to_yi(None))

    def test_quarter_diff_and_balance_not_differenced(self):
        later = {"revenue": 10, "assets": 100}
        earlier = {"revenue": 4, "assets": 80}
        quarter = common.single_quarter(later, earlier)
        self.assertEqual(quarter["revenue"], 6)
        self.assertEqual(quarter["assets"], 100)

    def test_quarter_null_when_either_side_missing(self):
        self.assertIsNone(common.single_quarter({"revenue": 10}, {"revenue": None})["revenue"])

    def test_ttm_uses_prior_annual_plus_ytd_minus_prior_ytd(self):
        ytd = {"20250930": {"revenue": 80}, "20240930": {"revenue": 70}}
        annual = {"20241231": {"revenue": 100}}
        self.assertEqual(common.ttm_flow(ytd, annual, "20250930", "revenue"), 110)
        self.assertEqual(common.ttm_flow(ytd, annual, "20241231", "revenue"), 100)

    def test_debt_total_null_when_any_component_missing(self):
        period = {"st_debt": 1, "lt_debt": 2, "bonds": None, "current_noncurrent": 0, "lease": 0}
        self.assertIsNone(common.debt_total(period))
        period["bonds"] = 0
        self.assertEqual(common.debt_total(period), 3)


class BuildTest(unittest.TestCase):
    def test_q4_sums_to_annual_and_failed_period_is_rejected(self):
        income = [
            {"报告日": "20250331", "营业收入": 10, "营业成本": 6},
            {"报告日": "20250630", "营业收入": 30, "营业成本": 16},
            {"报告日": "20250930", "营业收入": 60, "营业成本": 31},
            {"报告日": "20251231", "营业收入": 100, "营业成本": 50},
            {"报告日": "20241231", "营业收入": 90, "营业成本": 40},
        ]
        balance = [
            bal("20250331", 200, 80, 120),
            bal("20250630", 210, 80, 130),
            bal("20250930", 220, 90, 130),
            bal("20251231", 230, 90, 140, **{"实收资本(或股本)": 1000}),
            bal("20241231", 200, 80, 120, **{"实收资本(或股本)": 1000}),
            bal("20101231", 100_000_000, 10_000_000, 10_000_000),
        ]
        cash = [
            {"报告日": "20251231", "经营活动产生的现金流量净额": 40, "购建固定资产、无形资产和其他长期资产支付的现金": -15},
            {"报告日": "20241231", "经营活动产生的现金流量净额": 30, "购建固定资产、无形资产和其他长期资产支付的现金": 10},
        ]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par={"value": 1.0, "page": 1, "source": "note"},
            dividends={"20251231": {"value": 5, "source": "分配股利、利润支付的现金"}},
            segments={},
            price=None,
        )
        annual = extract["annual"]["20251231"]
        self.assertTrue(annual["displayed"])
        self.assertEqual(annual["revenue"], 100)
        self.assertEqual(annual["owner_cash"], 25)
        self.assertEqual(annual["shares"], 1000)
        self.assertEqual(annual["dividend"], 5)
        q4 = extract["quarters"]["20251231"]["revenue"]
        q1 = extract["quarters"]["20250331"]["revenue"]
        q2 = extract["quarters"]["20250630"]["revenue"]
        q3 = extract["quarters"]["20250930"]["revenue"]
        self.assertEqual(q1 + q2 + q3 + q4, 100)
        self.assertEqual(extract["quarters"]["20251231"]["assets"], 230)
        self.assertEqual(extract["rejected"][0]["period"], "20101231")
        self.assertNotIn("20101231", extract["annual"])

    def test_mixed_dividend_line_is_ignored(self):
        income = [{"报告日": "20251231", "营业收入": 10, "营业成本": 4}]
        balance = [bal("20251231", 20, 5, 15)]
        cash = [{"报告日": "20251231", "经营活动产生的现金流量净额": 8,
                 "购建固定资产、无形资产和其他长期资产支付的现金": 1,
                 "分配股利、利润或偿付利息所支付的现金": 99}]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par={"value": 1.0, "page": 1, "source": "note"},
            dividends={},
            segments={},
            price=None,
        )
        self.assertIsNone(extract["annual"]["20251231"]["dividend"])

    def test_capex_missing_makes_owner_cash_null(self):
        income = [{"报告日": "20251231", "营业收入": 10}]
        balance = [bal("20251231", 20, 5, 15)]
        cash = [{"报告日": "20251231", "经营活动产生的现金流量净额": 8}]
        extract = ex.build_extract(
            {"income": income, "balance": balance, "cashflow": cash, "unit": "元"},
            par=None, dividends={}, segments={}, price=None,
        )
        self.assertIsNone(extract["annual"]["20251231"]["owner_cash"])
        self.assertIsNone(extract["annual"]["20251231"]["shares"])


class TextExtractTest(unittest.TestCase):
    def test_interest_line_is_not_dividend(self):
        import extract_text
        self.assertIsNone(extract_text.find_dividend(["分配股利、利润或偿付利息所支付的现金 99"]))

    def test_cash_dividend_total(self):
        import extract_text
        found = extract_text.find_dividend(["现金分红总额 123,456,789元"])
        self.assertEqual(found["value"], 123456789)
        self.assertEqual(found["page"], 1)

    def test_par_value(self):
        import extract_text
        found = extract_text.find_par(["每股面值1元"])
        self.assertEqual(found["value"], 1.0)
        self.assertEqual(found["page"], 1)


if __name__ == "__main__":
    unittest.main()
