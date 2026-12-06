import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import propositions as prop


def annual(revenue, cost, owner_cash=None, dividend=None):
    return {"displayed": True, "revenue": revenue, "cost": cost, "owner_cash": owner_cash, "dividend": dividend}


class PropositionTest(unittest.TestCase):
    def test_prop1_partial_when_revenue_and_margin_rise(self):
        extract = {"annual": {
            "20251231": annual(110, 80),
            "20241231": annual(100, 80),
        }, "segments": {}}
        self.assertEqual(prop.proposition_status(extract)["prop1"]["status"], "部分验证")

    def test_prop1_falsified_after_two_revenue_declines(self):
        extract = {"annual": {
            "20251231": annual(80, 60),
            "20241231": annual(90, 60),
            "20231231": annual(100, 60),
        }, "segments": {}}
        self.assertEqual(prop.proposition_status(extract)["prop1"]["status"], "已证伪")

    def test_prop2_partial_only_when_same_name_share_does_not_fall(self):
        segments = {
            "20251231": {"lines": [{"name": "中国区", "dimension": "按地区分类", "revenue": 90, "share": 0.86}]},
            "20241231": {"lines": [{"name": "中国区", "dimension": "按地区分类", "revenue": 80, "share": 0.80}]},
        }
        status = prop.proposition_status({"annual": {"20251231": annual(100, 70), "20241231": annual(100, 70)}, "segments": segments})
        self.assertEqual(status["prop2"]["status"], "部分验证")
        self.assertEqual(status["prop2"]["line"], "中国区")

    def test_prop2_does_not_compare_renamed_regions(self):
        segments = {
            "20251231": {"lines": [{"name": "中国区", "dimension": "按地区分类", "revenue": 90, "share": 0.86}]},
            "20241231": {"lines": [{"name": "中国大陆及香港", "dimension": "按地区分类", "revenue": 50, "share": 0.50}]},
        }
        status = prop.proposition_status({"annual": {"20251231": annual(100, 70), "20241231": annual(100, 70)}, "segments": segments})
        self.assertEqual(status["prop2"]["status"], "待验证")

    def test_prop3_falsified_when_residual_cash_negative_twice(self):
        extract = {"annual": {
            "20251231": annual(10, 8, owner_cash=-1),
            "20241231": annual(10, 8, owner_cash=-2),
        }, "segments": {}}
        self.assertEqual(prop.proposition_status(extract)["prop3"]["status"], "已证伪")

    def test_prop3_pending_without_dividend_when_cash_positive(self):
        extract = {"annual": {
            "20251231": annual(10, 8, owner_cash=5, dividend=None),
            "20241231": annual(10, 8, owner_cash=4, dividend=1),
        }, "segments": {}}
        self.assertEqual(prop.proposition_status(extract)["prop3"]["status"], "待验证")


if __name__ == "__main__":
    unittest.main()
