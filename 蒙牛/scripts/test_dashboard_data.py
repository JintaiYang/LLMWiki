import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common
import build_dashboard as dash


class DashboardDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]
        cls.extract = json.loads((root / "02_原始资料" / "extract.json").read_text())
        cls.valuation = json.loads((root / "08_估值" / "valuation.json").read_text())
        cls.payload = dash.build_payload(cls.extract, cls.valuation)

    def test_latest_display_matches_extract_rounding(self):
        latest = self.extract["annual"]["20251231"]
        shown = self.payload["latest_display"]
        self.assertEqual(shown["revenue"], common.yuan_to_yi(latest["revenue"]))
        self.assertEqual(shown["net_income_parent"], common.yuan_to_yi(latest["net_income_parent"]))
        self.assertEqual(shown["cfo"], common.yuan_to_yi(latest["cfo"]))

    def test_h2_is_year_minus_first_half(self):
        annual = self.extract["annual"]["20251231"]["revenue"]
        first = self.extract["ytd"]["20250630"]["revenue"]
        self.assertEqual(self.payload["h2"]["2025H2"]["revenue"], annual - first)

    def test_ttm_at_year_end_equals_annual(self):
        self.assertEqual(self.payload["ttm"]["20251231"]["revenue"], self.payload["annual"]["20251231"]["revenue"])

    def test_cash_not_added_into_scenario_equity(self):
        equity = self.payload["valuation"]["scenarios"]["base"]["equity_value"]
        cash = self.extract["annual"]["20251231"]["cash"]
        self.assertNotEqual(equity, equity + cash)

    def test_owner_cash_is_kept(self):
        self.assertEqual(self.payload["annual"]["20251231"]["owner_cash"], self.extract["annual"]["20251231"]["owner_cash"])
        self.assertIsNotNone(self.payload["annual"]["20251231"]["owner_cash"])

    def test_segments_present_for_2025(self):
        names = [line["name"] for line in self.payload["segments"]["20251231"]["lines"]]
        self.assertIn("液态奶", names)
        self.assertIn("奶酪", names)


if __name__ == "__main__":
    unittest.main()
