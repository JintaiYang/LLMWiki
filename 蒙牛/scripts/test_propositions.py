import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import propositions as prop


def annual(cash=10, dividend=1, revenue=100):
    return {"displayed": True, "revenue": revenue, "owner_cash": cash, "dividend": dividend}


def seg(lines):
    return {"parsed": True, "lines": lines}


class PropositionTest(unittest.TestCase):
    def base(self):
        return {
            "annual": {f"{year}1231": annual(revenue=100 + (year - 2020)) for year in range(2020, 2026)},
            "segments": {},
        }

    def test_missing_cheese_line_does_not_count_as_zero(self):
        extract = self.base()
        extract["segments"] = {
            "20201231": seg([
                {"name": "液态奶", "revenue": 70},
                {"name": "冰淇淋", "revenue": 10},
                {"name": "奶粉", "revenue": 5},
                {"name": "其他", "revenue": 15},
            ]),
            "20251231": seg([
                {"name": "液态奶", "revenue": 80},
                {"name": "冰淇淋", "revenue": 12},
                {"name": "奶粉", "revenue": 6},
                {"name": "奶酪", "revenue": 4},
                {"name": "其他", "revenue": 3},
            ]),
        }
        status = prop.proposition_status(extract)
        self.assertEqual(status["prop1"]["status"], "待验证")
        self.assertEqual(status["prop2"]["status"], "待验证")

    def test_liquid_milk_partial_when_history_is_complete(self):
        extract = self.base()
        extract["segments"] = {
            "20201231": seg([
                {"name": "液态奶", "revenue": 70},
                {"name": "冰淇淋", "revenue": 10},
                {"name": "奶粉", "revenue": 5},
                {"name": "奶酪", "revenue": 1},
                {"name": "其他", "revenue": 14},
            ]),
            "20231231": seg([
                {"name": "液态奶", "revenue": 72},
                {"name": "冰淇淋", "revenue": 12},
                {"name": "奶粉", "revenue": 6},
                {"name": "其他", "revenue": 13},
            ]),
            "20241231": seg([
                {"name": "液态奶", "revenue": 74},
                {"name": "冰淇淋", "revenue": 12},
                {"name": "奶粉", "revenue": 6},
                {"name": "奶酪", "revenue": 2},
                {"name": "其他", "revenue": 10},
            ]),
            "20251231": seg([
                {"name": "液态奶", "revenue": 80},
                {"name": "冰淇淋", "revenue": 12},
                {"name": "奶粉", "revenue": 6},
                {"name": "奶酪", "revenue": 4},
                {"name": "其他", "revenue": 3},
            ]),
        }
        status = prop.proposition_status(extract)
        self.assertEqual(status["prop1"]["status"], "部分验证")
        self.assertEqual(status["prop1"]["line"], "液态奶")
        self.assertEqual(status["prop2"]["line"], ["冰淇淋", "奶粉", "奶酪"])
        self.assertEqual(status["prop2"]["status"], "部分验证")
        self.assertEqual(status["prop3"]["status"], "部分验证")

    def test_one_down_year_does_not_falsify_mix(self):
        extract = self.base()
        extract["annual"]["20251231"] = annual(revenue=105)
        extract["segments"] = {
            "20201231": seg([{"name": "液态奶", "revenue": 80}, {"name": "冰淇淋", "revenue": 10}, {"name": "其他", "revenue": 11}]),
            "20231231": seg([{"name": "液态奶", "revenue": 70}, {"name": "冰淇淋", "revenue": 20}, {"name": "其他", "revenue": 13}]),
            "20241231": seg([{"name": "液态奶", "revenue": 68}, {"name": "冰淇淋", "revenue": 22}, {"name": "其他", "revenue": 14}]),
            "20251231": seg([{"name": "液态奶", "revenue": 75}, {"name": "冰淇淋", "revenue": 18}, {"name": "其他", "revenue": 12}]),
        }
        status = prop.proposition_status(extract)
        self.assertNotEqual(status["prop2"]["status"], "已证伪")

    def test_two_down_years_falsify_liquid_milk(self):
        extract = self.base()
        extract["segments"] = {
            "20231231": seg([{"name": "液态奶", "revenue": 80}, {"name": "其他", "revenue": 23}]),
            "20241231": seg([{"name": "液态奶", "revenue": 70}, {"name": "其他", "revenue": 34}]),
            "20251231": seg([{"name": "液态奶", "revenue": 60}, {"name": "其他", "revenue": 45}]),
        }
        self.assertEqual(prop.proposition_status(extract)["prop1"]["status"], "已证伪")

    def test_two_negative_cash_years_falsify(self):
        extract = self.base()
        extract["annual"]["20241231"] = annual(cash=-1, dividend=1)
        extract["annual"]["20251231"] = annual(cash=-2, dividend=1)
        self.assertEqual(prop.proposition_status(extract)["prop3"]["status"], "已证伪")

    def test_missing_segment_stays_pending(self):
        extract = self.base()
        self.assertEqual(prop.proposition_status(extract)["prop1"]["status"], "待验证")
        self.assertEqual(prop.proposition_status(extract)["prop2"]["status"], "待验证")


if __name__ == "__main__":
    unittest.main()
