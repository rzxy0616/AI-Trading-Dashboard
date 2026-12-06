import unittest
from scripts.auto_paper_trader import new_ledger, run_cycle

class AutoPaperTraderTests(unittest.TestCase):
    def token(self, **overrides):
        row={"chain":"solana","address":"Token111","symbol":"TST","name":"Test Token",
             "price_usd":1.0,"volume_1h_usd":25000,"liquidity_usd":80000,
             "price_change_1h_pct":3.0,"buys_1h":120,"sells_1h":80,
             "risk_flags":["基础流动性阈值通过；未进行合约安全审计"]}
        row.update(overrides)
        return row

    def test_eligible_token_opens_paper_position_only(self):
        ledger=run_cycle({"status":"success","timestamp":"t1","tokens":[self.token()]},new_ledger(),"t1")
        self.assertEqual(len(ledger["positions"]),1)
        self.assertEqual(ledger["trades"][0]["side"],"PAPER_BUY")
        self.assertTrue(ledger["trades"][0]["paper_only"])
        self.assertFalse(ledger.get("live_trading_enabled",False))
        self.assertAlmostEqual(ledger["account"]["cash"],49.8997)

    def test_low_liquidity_and_new_pool_are_rejected(self):
        bad=[self.token(address="low",liquidity_usd=1000),
             self.token(address="new",risk_flags=["新池（不足24小时）"])]
        ledger=run_cycle({"status":"success","tokens":bad},new_ledger(),"t1")
        self.assertEqual(ledger["positions"],[])
        self.assertEqual(ledger["stats"]["buys"],0)

    def test_take_profit_closes_position(self):
        ledger=run_cycle({"status":"success","tokens":[self.token()]},new_ledger(),"t1")
        token=self.token(price_usd=1.01)
        ledger=run_cycle({"status":"success","tokens":[token]},ledger,"t2")
        self.assertEqual(len(ledger["positions"]),0)
        self.assertEqual(ledger["trades"][-1]["side"],"PAPER_SELL")
        self.assertIn("净利润为正",ledger["trades"][-1]["reason"])

    def test_minimum_order_is_ten_cents_and_filters_are_relaxed(self):
        ledger=run_cycle({"status":"success","tokens":[self.token(liquidity_usd=5000,volume_1h_usd=1000,price_change_1h_pct=0.2)]},new_ledger(),"t1")
        self.assertEqual(ledger["trades"][0]["notional"],0.10)
        self.assertEqual(ledger["rules"]["order_usd"],0.10)

    def test_live_execution_is_not_enabled(self):
        ledger=run_cycle({"status":"success","tokens":[self.token()]},new_ledger(),"t1")
        self.assertEqual(ledger["mode"],"AUTO_PAPER_ONLY")
        self.assertNotIn("private_key",ledger)
        self.assertNotIn("wallet",ledger)

if __name__ == "__main__":
    unittest.main()
