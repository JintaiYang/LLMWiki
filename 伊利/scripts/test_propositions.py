import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import propositions as prop


def annual_row(revenue, owner_cash=None, dividend=None):
    return {"displayed": True, "revenue": revenue, "owner_cash": owner_cash, "dividend": dividend}


class PropositionTest(unittest.TestCase):
    def test_uses_liquid_milk_when_present(self):
        segments = {"20251231": {"lines": [
            {"name": "液体乳", "revenue": 80},
            {"name": "奶粉及奶制品", "revenue": 10},
            {"name": "冷饮产品", "revenue": 5},
        ], "shares_ok": True}, "20241231": {"lines": [
            {"name": "液体乳", "revenue": 70},
            {"name": "奶粉及奶制品", "revenue": 10},
            {"name": "冷饮产品", "revenue": 5},
        ], "shares_ok": True}, "20201231": {"lines": [
            {"name": "液体乳", "revenue": 60},
            {"name": "奶粉及奶制品", "revenue": 20},
            {"name": "冷饮产品", "revenue": 10},
        ], "shares_ok": True}}
        annual = {key: annual_row(100) for key in segments}
        status = prop.proposition_status({"annual": annual, "segments": segments})
        self.assertEqual(status["prop1"]["line"], "液体乳")
        self.assertEqual(status["prop1"]["status"], "部分验证")
        self.assertIn(status["prop1"]["status"], {"待验证", "部分验证", "已证伪"})

    def test_largest_line_when_liquid_milk_missing(self):
        lines = [{"name": "纯牛奶", "revenue": 30}, {"name": "酸奶", "revenue": 70}]
        self.assertEqual(prop.choose_lines(lines), ("酸奶", ["纯牛奶"]))

    def test_secondary_pair_rules(self):
        both = [{"name": "液体乳", "revenue": 50}, {"name": "奶粉及奶制品", "revenue": 20}, {"name": "冷饮产品", "revenue": 10}]
        one = [{"name": "液体乳", "revenue": 50}, {"name": "奶粉及奶制品", "revenue": 20}]
        neither = [{"name": "液体乳", "revenue": 50}, {"name": "酸奶", "revenue": 20}, {"name": "奶酪", "revenue": 10}]
        self.assertEqual(prop.choose_lines(both)[1], ["奶粉及奶制品", "冷饮产品"])
        self.assertEqual(prop.choose_lines(one)[1], ["奶粉及奶制品"])
        self.assertEqual(prop.choose_lines(neither)[1], ["酸奶", "奶酪"])

    def test_prop3_pending_when_dividend_missing(self):
        annual = {"20251231": annual_row(10, owner_cash=5, dividend=None), "20241231": annual_row(10, owner_cash=4, dividend=1)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "待验证")

    def test_prop3_falsified_after_two_negative_years(self):
        annual = {"20251231": annual_row(10, owner_cash=-1, dividend=2), "20241231": annual_row(10, owner_cash=-2, dividend=2), "20231231": annual_row(10, owner_cash=3, dividend=2)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "已证伪")

    def test_prop3_partial_when_cash_and_dividend_positive(self):
        annual = {"20251231": annual_row(10, owner_cash=5, dividend=2), "20241231": annual_row(10, owner_cash=4, dividend=2)}
        status = prop.proposition_status({"annual": annual, "segments": {}})
        self.assertEqual(status["prop3"]["status"], "部分验证")


if __name__ == "__main__":
    unittest.main()
