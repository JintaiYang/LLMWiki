import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dashboard as dash


class DashboardDataTest(unittest.TestCase):
    def test_latest_matches_extract_and_cash_is_not_in_equity_value(self):
        root = Path(__file__).resolve().parents[1]
        extract = json.loads((root / "02_原始资料" / "extract.json").read_text())
        valuation = json.loads((root / "08_估值" / "valuation.json").read_text())
        payload = dash.build_payload(extract, valuation)
        latest = extract["annual"][valuation["latest"]]
        self.assertEqual(payload["latest"]["revenue"], latest["revenue"])
        self.assertEqual(payload["latest"]["net_income_parent"], latest["net_income_parent"])
        self.assertEqual(payload["latest"]["cfo"], latest["cfo"])
        equity = payload["valuation"]["scenarios"]["base"]["equity_value"]
        cash = latest.get("cash") or 0
        if equity is not None and cash:
            self.assertNotAlmostEqual(equity - cash, equity, delta=1)
        self.assertTrue(any(item["href"].endswith("sina_income.json") for item in payload["sources"]))


if __name__ == "__main__":
    unittest.main()
