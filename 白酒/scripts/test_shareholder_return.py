import unittest

from backtest_shareholder_return import simulate, average_dividend_yield, eps_pe_decomposition


class ReinvestmentTest(unittest.TestCase):
    def test_dividend_yield_uses_paid_cash_and_year_end_share_units(self):
        prices = {'2020-12-31': 100, '2021-06-01': 45, '2021-12-31': 50}
        held = simulate(prices, [{'date': '2021-06-01', 'dps': 10, 'bonus': 1}], '2020-12-31', '2021-12-31', False)
        value, ledger = average_dividend_yield(prices, held)
        self.assertAlmostEqual(value, .1 / held['years'])
        self.assertEqual(ledger[0]['yield'], 0)
        self.assertEqual(ledger[1]['cash_per_initial_share'], 10)

    def test_eps_pe_normalize_stock_split(self):
        eps, pe, approx = eps_pe_decomposition(100, 50, 10, 5, 2, 1, .05)
        self.assertAlmostEqual(eps, 0)
        self.assertAlmostEqual(pe, 0)
        self.assertAlmostEqual(approx, .05)

    def test_cash_is_reinvested_and_later_dividends_use_added_shares(self):
        prices = {'2020-12-31': 100, '2021-06-01': 50, '2021-09-01': 100, '2021-12-31': 120}
        events = [{'date': '2021-06-01', 'dps': 10, 'bonus': 0}, {'date': '2021-09-01', 'dps': 10, 'bonus': 0}]
        result = simulate(prices, events, '2020-12-31', '2021-12-31')
        self.assertAlmostEqual(result['ending_shares'], 1.32)
        self.assertAlmostEqual(result['wealth_multiple'], 1.584)
        held = simulate(prices, events, '2020-12-31', '2021-12-31', False)
        self.assertAlmostEqual(held['cash'], 20)
        self.assertAlmostEqual(held['wealth_multiple'], 1.4)

    def test_split_does_not_create_return_and_dividend_uses_pre_split_shares(self):
        prices = {'2020-12-31': 100, '2021-06-01': 45, '2021-12-31': 45}
        result = simulate(prices, [{'date': '2021-06-01', 'dps': 10, 'bonus': 1}], '2020-12-31', '2021-12-31')
        self.assertAlmostEqual(result['wealth_multiple'], 1)
        self.assertAlmostEqual(result['ending_shares'], 2 + 10/45)

    def test_suspended_dividends_stay_cash_until_resumption(self):
        prices = {'2020-12-31': 100, '2021-06-10': 40, '2021-12-31': 50}
        events = [{'date': '2021-06-01', 'dps': 10, 'bonus': 1}, {'date': '2021-06-05', 'dps': 5, 'bonus': 0}]
        result = simulate(prices, events, '2020-12-31', '2021-12-31')
        self.assertAlmostEqual(result['ending_shares'], 2.5)
        self.assertEqual(result['ledger'][1]['dividend_cash'], 10)
        self.assertEqual(result['ledger'][0]['reinvest_date'], '2021-06-10')

    def test_boundary_events_and_pending_cash_are_preserved(self):
        prices = {'2020-12-31': 100, '2021-12-30': 110}
        actions = [{'date': '2020-12-31', 'dps': 100, 'bonus': 0}, {'date': '2021-12-29', 'dps': 10, 'bonus': 0}, {'date': '2021-12-31', 'dps': 100, 'bonus': 0}]
        result = simulate(prices, actions, '2020-12-31', '2021-12-30')
        self.assertEqual(len(result['ledger']), 1)
        self.assertAlmostEqual(result['wealth_multiple'], 1.2)


if __name__ == '__main__':
    unittest.main()
