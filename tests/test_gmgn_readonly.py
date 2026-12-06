import unittest

from scripts.gmgn_readonly_scan import extract_rank, normalize_token, parse_cli_json


class GMGNReadOnlyTests(unittest.TestCase):
    def test_extracts_nested_rank(self):
        self.assertEqual(extract_rank({"data": {"rank": [{"symbol": "ABC"}]}})[0]["symbol"], "ABC")

    def test_parses_json_after_cli_notice(self):
        self.assertEqual(parse_cli_json("notice\\n{\\"data\\": {\\"rank\\": []}}"), {"data": {"rank": []}})

    def test_normalizes_token_and_flags_risk(self):
        token = normalize_token({
            "address": "0xabc", "symbol": "TEST", "price": "0.01",
            "liquidity": "500", "volume": "10000", "rug_ratio": "0.4",
            "is_honeypot": "1"
        }, "bsc")
        self.assertEqual(token["chain"], "bsc")
        self.assertIn("流动性低于 $10,000", token["risk_flags"])
        self.assertIn("GMGN rug_ratio 高风险提示", token["risk_flags"])
        self.assertIn("疑似 Honeypot", token["risk_flags"])
        self.assertTrue(token["paper_only"])

    def test_rejects_missing_address(self):
        self.assertIsNone(normalize_token({"symbol": "NOADDR"}, "sol"))

    def test_marks_solana_authority_risk(self):
        token = normalize_token({
            "address": "abc", "symbol": "SOLX", "price": 1,
            "liquidity": 50000, "renounced_mint": 0,
            "renounced_freeze_account": 0
        }, "sol")
        self.assertIn("Mint 权限未放弃", token["risk_flags"])
        self.assertIn("Freeze 权限未放弃", token["risk_flags"])


if __name__ == "__main__":
    unittest.main()
