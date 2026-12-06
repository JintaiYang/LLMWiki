import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common


class RenderConsistencyTest(unittest.TestCase):
    def test_fact_ledger_matches_extract_rounding(self):
        extract = json.loads((ROOT / "02_原始资料" / "extract.json").read_text())
        latest = max(key for key, row in extract["annual"].items() if row.get("displayed") and key.endswith("1231"))
        row = extract["annual"][latest]
        text = (ROOT / "05_财务" / "事实底账.md").read_text()
        summary = (ROOT / "01_投资驾驶舱" / "一页投资摘要.md").read_text()
        history = (ROOT / "05_财务" / "历史财务数据.md").read_text()
        data = json.loads((ROOT / "dashboard" / "data.json").read_text())
        revenue = common.yuan_to_yi(row["revenue"])
        profit = common.yuan_to_yi(row["net_income_parent"])
        cfo = common.yuan_to_yi(row["cfo"])
        for document in (text, summary, history):
            self.assertIn(revenue, document)
            self.assertIn(profit, document)
            self.assertIn(cfo, document)
        self.assertEqual(data["latest"]["revenue"], row["revenue"])
        self.assertEqual(data["latest"]["net_income_parent"], row["net_income_parent"])
        self.assertEqual(data["latest"]["cfo"], row["cfo"])
        self.assertNotIn("买入", summary)
        self.assertNotIn("卖出", summary)


if __name__ == "__main__":
    unittest.main()
