import unittest

from scripts.multichain_public_scan import build_snapshot, normalize_pool, included_index


class MultiChainScannerTests(unittest.TestCase):
    def fixture(self):
        return {
            "data": [{
                "id": "eth_0xpool",
                "attributes": {
                    "base_token_price_usd": "1.25",
                    "reserve_in_usd": "25000",
                    "volume_usd": {"h1": "12000"},
                    "price_change_percentage": {"h1": "4.5"},
                    "transactions": {"h1": {"buys": 30, "sells": 12}},
                    "market_cap_usd": "500000",
                    "pool_created_at": "2024-01-01T00:00:00Z",
                },
                "relationships": {"base_token": {"data": {"type": "token", "id": "eth_0xtoken"}}},
            }],
            "included": [{"type": "token", "id": "eth_0xtoken",
                          "attributes": {"address": "0xtoken", "symbol": "TEST", "name": "Test Token"}}],
        }

    def test_normalizes_public_pool(self):
        payload = self.fixture()
        row = normalize_pool(payload["data"][0], included_index(payload["included"]))
        self.assertEqual(row["chain"], "eth")
        self.assertEqual(row["symbol"], "TEST")
        self.assertEqual(row["price_usd"], 1.25)
        self.assertEqual(row["volume_1h_usd"], 12000)
        self.assertFalse(row["risk_flags"][0].startswith("流动性低"))

    def test_marks_low_liquidity(self):
        payload = self.fixture()
        payload["data"][0]["attributes"]["reserve_in_usd"] = "200"
        row = normalize_pool(payload["data"][0], included_index(payload["included"]))
        self.assertIn("流动性低于 $10,000", row["risk_flags"])

    def test_rejects_missing_token_address(self):
        payload = self.fixture()
        payload["included"][0]["attributes"]["address"] = ""
        payload["data"][0]["relationships"]["base_token"]["data"]["id"] = "eth_"
        self.assertIsNone(normalize_pool(payload["data"][0], included_index(payload["included"])))

    def test_snapshot_is_read_only(self):
        result = build_snapshot(self.fixture(), "2026-12-06T00:00:00+00:00")
        self.assertEqual(result["status"], "success")
        self.assertFalse(result["safety"]["live_trading_enabled"])
        self.assertFalse(result["safety"]["wallet_connected"])
        self.assertEqual(result["tokens"][0]["symbol"], "TEST")


if __name__ == "__main__":
    unittest.main()
