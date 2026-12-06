import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_reports
import fetch_price


class FilingFilterTest(unittest.TestCase):
    def test_drops_abstract_english_and_cancelled(self):
        rows = [
            {"title": "2024年年度报告", "date": "2025-04-20", "url": "a"},
            {"title": "2024年年度报告摘要", "date": "2025-04-20", "url": "b"},
            {"title": "2024年年度报告（英文版）", "date": "2025-04-21", "url": "c"},
            {"title": "关于取消2024年年度报告说明会的公告", "date": "2025-04-22", "url": "d"},
            {"title": "2024年半年度报告", "date": "2024-08-30", "url": "e"},
        ]
        picked = fetch_reports.select_filings(rows)
        self.assertEqual(sorted(row["url"] for row in picked), ["a", "e"])

    def test_keeps_later_revision(self):
        rows = [
            {"title": "2023年年度报告", "date": "2024-04-20", "url": "old"},
            {"title": "2023年年度报告（更正后）", "date": "2024-04-28", "url": "new"},
        ]
        picked = fetch_reports.select_filings(rows)
        self.assertEqual(picked[0]["url"], "new")


class PriceTest(unittest.TestCase):
    def test_last_close_on_or_before_cutoff(self):
        rows = [
            {"日期": "2026-12-03", "收盘": 10},
            {"日期": "2026-12-04", "收盘": 11},
            {"日期": "2026-12-05", "收盘": 12},
        ]
        chosen = fetch_price.select_close(rows, "2026-12-04")
        self.assertEqual(chosen, {"date": "2026-12-04", "close": 11.0})

    def test_missing_price_is_none(self):
        self.assertIsNone(fetch_price.select_close([], "2026-12-04"))


if __name__ == "__main__":
    unittest.main()
