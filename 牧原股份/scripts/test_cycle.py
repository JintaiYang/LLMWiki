#!/usr/bin/env python3
import unittest

from cycle import add_months, capacity_zone, percentile, quarter_label, supply_window, yoy


class CycleRulesTest(unittest.TestCase):
    def test_green_zone_matches_2026q3_official_level(self):
        zone = capacity_zone(3602)
        self.assertEqual(zone["zone"], "绿色")
        self.assertEqual(zone["side"], "正常波动")
        self.assertAlmostEqual(zone["ratio"], 0.9605, places=4)
        self.assertEqual(zone["green_low_wan"], 3450.0)
        self.assertEqual(zone["yellow_floor_wan"], 3300.0)

    def test_yellow_and_red_boundaries(self):
        self.assertEqual(capacity_zone(3450)["zone"], "绿色")
        self.assertEqual(capacity_zone(3449)["zone"], "黄色")
        self.assertEqual(capacity_zone(3300)["zone"], "黄色")
        self.assertEqual(capacity_zone(3299)["zone"], "红色")
        self.assertEqual(capacity_zone(3862.5)["zone"], "绿色")
        self.assertEqual(capacity_zone(3863)["zone"], "黄色")
        self.assertEqual(capacity_zone(3975)["zone"], "黄色")
        self.assertEqual(capacity_zone(3976)["zone"], "红色")

    def test_supply_lag_from_2026q3(self):
        window = supply_window("2026-09-30", 10)
        self.assertEqual(window["first_supply_month"], "2027-07")
        self.assertEqual(window["first_supply_quarter"], "2027Q3")
        self.assertEqual(add_months("2026-08-01", 10), "2027-06")
        self.assertEqual(quarter_label("2027-06"), "2027Q2")

    def test_percentile_and_yoy(self):
        self.assertEqual(percentile([1, 2, 3, 4], 1), 0.25)
        self.assertAlmostEqual(yoy(3602, 4035), 3602 / 4035 - 1)
        self.assertIsNone(yoy(10, 0))
        self.assertIsNone(yoy(None, 10))


if __name__ == "__main__":
    unittest.main()
