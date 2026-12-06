import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract_text
import propositions as prop


def annual_row(revenue, owner_cash=None, dividend=None, rd=None):
    return {"displayed": True, "revenue": revenue, "owner_cash": owner_cash, "dividend": dividend, "rd": rd}


class InnovativeParseTest(unittest.TestCase):
    def test_sales_sentence_becomes_yuan(self):
        found = extract_text.find_innovative(["报告期内，公司创新药销售收入138.92亿元，同比增长。"])
        self.assertAlmostEqual(found["value"], 138.92 * 100_000_000)
        self.assertEqual(found["page"], 1)

    def test_shorter_phrase_does_not_steal_longer_match(self):
        found = extract_text.find_innovative(["创新药销售收入20.5亿元"])
        self.assertAlmostEqual(found["value"], 20.5 * 100_000_000)

    def test_da_and_tax_flag(self):
        found = extract_text.find_innovative(["2024年公司创新药销售收入达138.92亿元（含税，不含对外许可收入）。"], "2024")
        self.assertAlmostEqual(found["value"], 138.92 * 100_000_000)
        self.assertTrue(found["includes_tax"])
        self.assertTrue(found["ex_license"])
        other = extract_text.find_innovative(["2022年创新药销售收入81.16亿元（含税86.13亿元）。"], "2022")
        self.assertAlmostEqual(other["value"], 81.16 * 100_000_000)
        self.assertFalse(other["includes_tax"])


class PropositionTest(unittest.TestCase):
    def test_innovative_partial_when_growing_above_five_years(self):
        innovative = {
            "20251231": {"value": 80},
            "20241231": {"value": 70},
            "20201231": {"value": 60},
        }
        annual = {key: annual_row(100) for key in innovative}
        status = prop.proposition_status({"annual": annual, "innovative": innovative, "segments": {}})
        self.assertEqual(status["prop1"]["line"], "创新药销售收入")
        self.assertEqual(status["prop1"]["status"], "部分验证")

    def test_innovative_falsified_after_two_declines(self):
        innovative = {"20251231": {"value": 50}, "20241231": {"value": 60}, "20231231": {"value": 70}}
        annual = {key: annual_row(100) for key in innovative}
        status = prop.proposition_status({"annual": annual, "innovative": innovative})
        self.assertEqual(status["prop1"]["status"], "已证伪")

    def test_prop1_pending_without_innovative_series(self):
        annual = {"20251231": annual_row(100, rd=10), "20241231": annual_row(90, rd=9)}
        status = prop.proposition_status({"annual": annual, "segments": {"20251231": {"lines": [{"name": "抗肿瘤", "revenue": 40}]}}})
        self.assertEqual(status["prop1"]["status"], "待验证")
        self.assertIsNone(status["prop1"]["line"])

    def test_segment_name_counts_when_sentence_missing(self):
        segments = {
            "20251231": {"lines": [{"name": "创新药", "revenue": 80}]},
            "20241231": {"lines": [{"name": "创新药", "revenue": 70}]},
            "20201231": {"lines": [{"name": "创新药", "revenue": 50}]},
        }
        annual = {key: annual_row(100) for key in segments}
        status = prop.proposition_status({"annual": annual, "segments": segments})
        self.assertEqual(status["prop1"]["status"], "部分验证")

    def test_rd_partial_and_falsified(self):
        growing = {
            "20251231": annual_row(100, rd=30),
            "20241231": annual_row(90, rd=20),
            "20201231": annual_row(80, rd=10),
        }
        self.assertEqual(prop.proposition_status({"annual": growing})["prop2"]["status"], "部分验证")
        falling = {
            "20251231": annual_row(100, rd=10),
            "20241231": annual_row(100, rd=12),
            "20231231": annual_row(100, rd=14),
        }
        self.assertEqual(prop.proposition_status({"annual": falling})["prop2"]["status"], "已证伪")

    def test_prop3_rules(self):
        pending = {"20251231": annual_row(10, owner_cash=5, dividend=None), "20241231": annual_row(10, owner_cash=4, dividend=1)}
        self.assertEqual(prop.proposition_status({"annual": pending})["prop3"]["status"], "待验证")
        falsified = {
            "20251231": annual_row(10, owner_cash=-1, dividend=2),
            "20241231": annual_row(10, owner_cash=-2, dividend=2),
        }
        self.assertEqual(prop.proposition_status({"annual": falsified})["prop3"]["status"], "已证伪")
        partial = {"20251231": annual_row(10, owner_cash=5, dividend=2), "20241231": annual_row(10, owner_cash=4, dividend=2)}
        self.assertEqual(prop.proposition_status({"annual": partial})["prop3"]["status"], "部分验证")


if __name__ == "__main__":
    unittest.main()
