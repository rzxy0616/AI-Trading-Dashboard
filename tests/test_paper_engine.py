import copy
import unittest

from scripts.paper_engine import assess_outcome, simulate_buy, validate_paper_buy


class PaperEngineTests(unittest.TestCase):
    def setUp(self):
        self.ledger = {
            "account": {"starting_cash": 50.0, "cash": 50.0, "realized_pnl": 0.0, "unrealized_pnl": 0.0},
            "positions": [],
            "trades": [],
        }
        self.market = {"question": "Test market", "outcome": "Yes", "market_price": 0.5,
                       "volume_24h": 10000, "liquidity": 20000}

    def test_analysis_never_claims_independent_probability(self):
        result = assess_outcome(self.market)
        self.assertIsNone(result["independent_probability"])
        self.assertIsNone(result["estimated_edge"])
        self.assertFalse(result["order_authorized"])
        self.assertEqual(result["decision"], "不自动交易")

    def test_buy_respects_six_percent_cap(self):
        ok, reason = validate_paper_buy(self.ledger, self.market, 3.01)
        self.assertFalse(ok)
        self.assertIn("6%", reason)

    def test_buy_includes_fee_and_records_paper_fill(self):
        ledger, reason = simulate_buy(copy.deepcopy(self.ledger), self.market, 3.0)
        self.assertIn("模拟成交", reason)
        self.assertEqual(len(ledger["positions"]), 1)
        self.assertEqual(len(ledger["trades"]), 1)
        self.assertAlmostEqual(ledger["account"]["cash"], 46.94)
        self.assertTrue(ledger["trades"][0]["paper_only"])

    def test_rejects_insufficient_cash(self):
        ledger = copy.deepcopy(self.ledger)
        ledger["account"]["cash"] = 1
        ok, _ = validate_paper_buy(ledger, self.market, 3)
        self.assertFalse(ok)

    def test_rejects_invalid_price(self):
        market = dict(self.market, market_price=1.0)
        ok, _ = validate_paper_buy(self.ledger, market, 1)
        self.assertFalse(ok)

    def test_rejects_sixth_open_position(self):
        ledger = copy.deepcopy(self.ledger)
        ledger["positions"] = [{} for _ in range(5)]
        ok, _ = validate_paper_buy(ledger, self.market, 1)
        self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
