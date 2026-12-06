import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import valuation as val


class ValuationTest(unittest.TestCase):
    def test_terminal_discounted_once(self):
        result = val.value_equity(100, 0, 0.02, 0.09, 10)
        terminal = 100 * 1.02 / 0.07
        self.assertAlmostEqual(result["terminal_pv"], terminal / (1.09 ** 10))
        explicit = sum(100 / (1.09 ** t) for t in range(1, 11))
        self.assertAlmostEqual(result["explicit_pv"], explicit)
        self.assertAlmostEqual(result["equity_value"], explicit + result["terminal_pv"])
        self.assertNotIn("cash", result)

    def test_rejects_rate_not_above_terminal_growth(self):
        self.assertIsNone(val.value_equity(100, 0.02, 0.09, 0.09, 10)["equity_value"])

    def test_null_when_c0_not_positive(self):
        self.assertIsNone(val.value_equity(0, 0.02, 0.02, 0.09, 10)["per_share"])
        self.assertIsNone(val.value_equity(-1, 0.02, 0.02, 0.09, 10)["per_share"])

    def test_reverse_round_trip(self):
        shares = 1_000_000_000
        target = val.value_equity(1_000_000_000, 0.04, 0.020, 0.09, shares)
        solved = val.solve_growth(1_000_000_000, 0.020, 0.09, shares, target["equity_value"])
        self.assertEqual(solved["status"], "ok")
        back = val.value_equity(1_000_000_000, solved["g"], 0.020, 0.09, shares)
        self.assertLess(abs(back["equity_value"] - target["equity_value"]) / target["equity_value"], 0.001)

    def test_reverse_unknown_without_price_or_fx(self):
        self.assertEqual(val.solve_growth(100, 0.02, 0.09, 10, None)["status"], "未知")
        extract = {
            "annual": {"20251231": {"displayed": True, "owner_cash": 1_000, "shares": 4_000_000_000, "eps_basic": 0.4, "cash": 50}},
            "price": {"close": 20, "date": "2026-12-04"},
            "fx": {},
        }
        built = val.build_valuation(extract)
        self.assertIsNone(built["market_cap"])
        self.assertEqual(built["reverse"]["status"], "未知")
        self.assertEqual(built["scenarios"]["base"]["equity_value"], val.value_equity(1_000, built["scenarios"]["base"]["g"], 0.02, 0.09, 4_000_000_000)["equity_value"] if built["cagr5"] else None)

    def test_issued_shares_used_for_market_cap(self):
        extract = {
            "annual": {"20251231": {"displayed": True, "owner_cash": 1_000, "shares": 4_000_000_000, "eps_basic": 0.4, "cash": 1}},
            "price": {"close": 10, "date": "2026-12-04", "issued_shares": 3_000_000_000},
            "fx": {"cny_per_hkd": 0.9},
        }
        built = val.build_valuation(extract)
        self.assertEqual(built["shares"], 3_000_000_000)
        self.assertEqual(built["shares_basis"], "行情日总股本")
        self.assertEqual(built["market_cap"], 10 * 3_000_000_000 * 0.9)

    def test_cash_is_not_added_to_equity_value(self):
        extract = {
            "annual": {
                "20211231": {"displayed": True, "owner_cash": 800},
                "20251231": {"displayed": True, "owner_cash": 1_000, "shares": 4_000_000_000, "eps_basic": 0.4, "cash": 9_000},
            },
            "price": {"close": 10, "date": "2026-12-04"},
            "fx": {"cny_per_hkd": 0.9},
        }
        built = val.build_valuation(extract)
        expected = val.value_equity(1_000, built["scenarios"]["base"]["g"], 0.02, 0.09, 4_000_000_000)
        self.assertAlmostEqual(built["scenarios"]["base"]["equity_value"], expected["equity_value"])
        self.assertNotEqual(built["scenarios"]["base"]["equity_value"], expected["equity_value"] + 9_000)
        self.assertEqual(built["cash_excluded"], 9_000)

    def test_cagr_does_not_substitute_missing_year(self):
        annual = {
            "20251231": {"displayed": True, "owner_cash": 200},
            "20201231": {"displayed": True, "owner_cash": 100},
        }
        self.assertIsNone(val.cagr5(annual, "20251231"))

    def test_null_scenarios_when_c0_not_positive(self):
        extract = {"annual": {"20251231": {"displayed": True, "owner_cash": -5, "shares": 4_000_000_000, "eps_basic": 0.4}}, "price": None, "fx": None}
        built = val.build_valuation(extract)
        self.assertIsNone(built["scenarios"]["base"]["per_share"])
        self.assertIsNone(built["scenarios"]["pessimistic"]["per_share"])
        self.assertIsNone(built["scenarios"]["optimistic"]["per_share"])


if __name__ == "__main__":
    unittest.main()
