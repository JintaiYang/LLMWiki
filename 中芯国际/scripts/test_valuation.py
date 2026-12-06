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
        result = val.value_equity(100, 0.02, 0.09, 0.09, 10)
        self.assertIsNone(result["equity_value"])

    def test_null_when_c0_not_positive(self):
        self.assertIsNone(val.value_equity(0, 0.02, 0.025, 0.09, 10)["per_share"])
        self.assertIsNone(val.value_equity(-1, 0.02, 0.025, 0.09, 10)["per_share"])

    def test_reverse_round_trip(self):
        shares = 1_000_000_000
        target = val.value_equity(1_000_000_000, 0.04, 0.025, 0.09, shares)
        solved = val.solve_growth(1_000_000_000, 0.025, 0.09, shares, target["equity_value"])
        self.assertAlmostEqual(solved["g"], 0.04, places=3)
        back = val.value_equity(1_000_000_000, solved["g"], 0.025, 0.09, shares)
        self.assertLess(abs(back["equity_value"] - target["equity_value"]) / target["equity_value"], 0.001)

    def test_reverse_unknown_without_price(self):
        solved = val.solve_growth(100, 0.025, 0.09, 10, None)
        self.assertEqual(solved["status"], "未知")
        self.assertIsNone(solved["g"])

    def test_cagr_does_not_substitute_missing_year(self):
        annual = {
            "20251231": {"owner_cash": 200, "displayed": True},
            "20211231": {"owner_cash": None, "displayed": True},
        }
        self.assertIsNone(val.cagr5(annual, "20251231"))


if __name__ == "__main__":
    unittest.main()
